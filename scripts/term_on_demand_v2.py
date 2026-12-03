"""EXPERIMENT (outside the product), iteration 2 (last) of "terms on demand". Config: experiments/term_on_demand_v2.yaml
(criteria: experiments/term_on_demand.yaml, unchanged). Quality is NOT assessed here.
  python scripts/term_on_demand_v2.py --dry-run | --games Catan | (all) | --baseline | --report-only"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import re
import sys
import time
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "app" / "backend", ROOT / "scripts"):
    sys.path.insert(0, str(p))

import yaml  # noqa: E402

import glossary_v3 as v3  # noqa: E402
import term_on_demand as v1  # noqa: E402

CFG = yaml.safe_load((ROOT / "experiments" / "term_on_demand_v2.yaml").read_text(encoding="utf-8"))
GAMES = CFG["games"]
GEN, CHK = CFG["generator_model"], CFG["checker_model"]
SEED, N_SAMPLE = CFG["sample_seed"], CFG["sample_per_game"]
CAP_GAME, CAP_TOTAL = CFG["token_cap_per_game"], CFG["token_cap_total"]
STOP = {v3.norm_key(t) for t in CFG["generic_terms"]}
ANSWER_BUDGET, EXPLAIN_BUDGET = 500, 600
ANSWER_COMPLETION, EXPLAIN_COMPLETION, SMALL_COMPLETION = 600, 300, 400
MAX_REQ = 6000
EXPL_EST, ANS_EST = 1300, 1800
GLOSSARY = v3.UKDICT
OWN = dict(v1.OWN_QUESTIONS)
OWN["Game of Thrones HBO"] = [
    "Яка мета гри і як визначають переможця?", "Як проходить раунд гри?", "Що таке дім і чим відрізняються дому гравців?",
    "Що таке вплив і для чого його використовують?", "Як відбувається бій?", "Що таке наказ і як їх роздають?",
    "Як працюють міцні позиції і постачання?", "Що таке жетон влади?", "Як готуватися до гри?",
    "Що таке карта дому і коли її використовують?"]
UK_LETTERS = set("абвгґдеєжзиіїйклмнопрстуфхцчшщьюя'’ʼ-")


# ------------------------------------------------------------------------------------------------ meters
class Meter(v1.Meter):
    def __init__(self):
        super().__init__()
        self.by_op: dict[str, int] = {}

    def add(self, r, op=""):
        super().add(r)
        self.by_op[op] = self.by_op.get(op, 0) + r.prompt_tokens + r.completion_tokens

    @property
    def total(self):
        return self.p + self.c


def llm_json(router, model, msgs, completion, op, meter):
    """Retries transient errors; invalid JSON -> one retry. Returns (parsed, last response, summed latency)."""
    from ragrules.llm.router import TransportError, estimate_tokens
    from rulesapp.content.common import JSON_MODE, _extract_json
    assert estimate_tokens(msgs) + completion <= MAX_REQ, "request over cap"
    lat, err = 0.0, ""
    for attempt in (0, 1):
        m = msgs if attempt == 0 else msgs + [{"role": "user", "content": "Reply again with ONLY the valid JSON object."}]
        r = None
        for k in range(3):
            try:
                r = router.complete(model, m, completion, op, temperature=0, reasoning_effort="low",
                                    response_format=JSON_MODE, use_cache=False, allow_fallback=False, use_model_params=False)
                break
            except TransportError as e:
                if e.status == 400:
                    err = str(e)[:200]
                    break
                if k == 2:
                    raise
                time.sleep(3 * (k + 1))
        if r is None:
            continue
        meter.add(r, op)
        lat += r.latency_s
        try:
            return _extract_json(r.text), r, lat
        except Exception as e:  # noqa: BLE001
            err = str(e)[:200]
    raise RuntimeError(f"invalid JSON twice: {err}")


# ------------------------------------------------------------------------------------------------ language checks
def lang_issues(text: str, allowed_latin: set[str]) -> list[str]:
    """Algorithmic: mixed-script words, non-Ukrainian Cyrillic letters, Latin words outside parentheses/guillemets that are
    not in `allowed_latin` (lowercase words)."""
    t = re.sub(r"\([^)]*\)", " ", text or "")
    t = re.sub(r"«[^»]*»", " ", t)
    out = []
    for w in re.findall(r"[^\W\d_][\w'’ʼ-]*", t):
        letters = [ch for ch in w.lower() if ch.isalpha()]
        lat = [ch for ch in letters if "a" <= ch <= "z"]
        cyr = [ch for ch in letters if not ("a" <= ch <= "z")]
        if lat and cyr:
            out.append(f"mixed:{w}")
        elif cyr and any(ch not in UK_LETTERS for ch in w.lower() if ch.isalpha()):
            out.append(f"nonuk:{w}")
        elif lat and w.lower().strip("'’-") not in allowed_latin:
            out.append(f"latin:{w}")
    return out


def words_set(text: str) -> set[str]:
    ws = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z'’-]*", text or "")]
    return set(ws) | {w.rstrip("s") for w in ws}


def lang_is_uk(text: str) -> bool:
    from ragrules.corpus.inspect import detect_language
    return detect_language(text) in ("uk", "unknown")


CORRECT_SYS = ("You are a Ukrainian proofreader. Fix ONLY: spelling mistakes, non-existent words, Latin letters inside Ukrainian words, "
               "non-Ukrainian letters, wrong word forms and grammar slips. Do NOT change the meaning, do NOT add or remove facts, "
               "keep names in parentheses as they are. If a word is not Ukrainian, replace it with the correct Ukrainian word. "
               'Reply with ONE JSON object: {"text": string}')


def correct_text(router, text: str, meter) -> tuple[str, float]:
    msgs = [{"role": "system", "content": CORRECT_SYS}, {"role": "user", "content": f"Text:\n{text}"}]
    parsed, r, lat = llm_json(router, CHK, msgs, 600 if len(text) < 600 else 900, "tod2_langfix", meter)
    return str(parsed.get("text") or text).strip(), lat


# ------------------------------------------------------------------------------------------------ prompts
def mem_lines(memory: dict, chunks_text: str) -> str:
    """Established translations: glossary first, then per-game memory (lemma-keyed; first verified form is canonical)."""
    low = chunks_text.lower()
    items = {k: v for k, v in GLOSSARY.items() if re.search(r"\b" + re.escape(k) + r"s?\b", low)}
    for e in memory.values():
        if re.search(r"\b" + re.escape(e["original"]) + r"s?\b", low) and e["original"] not in items:
            items[e["original"]] = e["uk"]
    return "; ".join(f"{k} = {v}" for k, v in list(items.items())[:20])


def answer_system(lang_name: str, lines: str) -> str:
    s = v1.answer_system(lang_name, lines)
    s += ("\n13. Do NOT list as terms: " + ", ".join(CFG["generic_terms"]) + ". Write ONLY correct Ukrainian words and letters; "
          "put the original English term in parentheses only the first time.")
    return s


EXPLAIN_SYS = (
    "You explain ONE board game term to a beginner, using ONLY the rule excerpts from the user.\n"
    "Reply with ONE JSON object and nothing else: "
    '{{"definition_uk": string|null, "document_id": string|null, "page": integer|null, "quote": string|null}}\n'
    "Rules:\n"
    '1. "definition_uk": 1-2 simple sentences in Ukrainian. Define the term ONLY with what the excerpts say about it LITERALLY. '
    "You may rephrase in your own words, but do NOT add classifications, types, categories or roles that are not in the quote. "
    'Do NOT call the term a "card", "resource", "token", "tile" or any other type unless that very word is in your quote. '
    "If the excerpts do not explain what this term is or does, set definition_uk, document_id, page and quote to null.\n"
    "2. {quote_rule} The quote must be the sentence that explains the term, and every statement of definition_uk must be in it.\n"
    "3. Write correct Ukrainian only (Ukrainian letters; the English original may appear only in parentheses).\n"
    "{mem}")


def explain_system(lines: str) -> str:
    from rulesapp.content.common import QUOTE_RULE
    mem = f"4. ESTABLISHED TRANSLATIONS (original = Ukrainian): {lines}. Use EXACTLY these renderings.\n" if lines else ""
    return EXPLAIN_SYS.format(quote_rule=QUOTE_RULE, mem=mem)


SUPPORT_SYS = ("You check a claim against evidence. Decide whether EVERY statement of the Ukrainian definition is supported by the "
               "English evidence text (nothing added: no extra type, category, role or number). "
               'Reply with ONE JSON object: {"supported": true|false, "unsupported": string}. "unsupported" = what exactly is not '
               "supported (empty string if all supported).")


def support_check(router, term: str, definition: str, evidence: str, meter):
    msgs = [{"role": "system", "content": SUPPORT_SYS},
            {"role": "user", "content": f"Term: {term}\nDefinition (Ukrainian): {definition}\nEvidence:\n{evidence}"}]
    parsed, r, lat = llm_json(router, CHK, msgs, 500, "tod2_support", meter)
    return bool(parsed.get("supported")), str(parsed.get("unsupported") or "")[:200], lat


def evidence_window(chunks, quote: str, width=450) -> str:
    """The quote with some context around it, from the chunk where the quote sits best."""
    from ragrules.eval.evidence_check import quote_coverage
    best, bt = -1.0, ""
    for c in chunks:
        cov = quote_coverage(quote, c.text)
        if cov > best:
            best, bt = cov, c.text
    i = bt.find(quote[:30]) if quote else -1
    if i < 0:
        i = bt.lower().find(quote.split()[0].lower()) if quote.split() else 0
    i = max(0, i)
    return bt[max(0, i - width): i + len(quote) + width].strip()


# ------------------------------------------------------------------------------------------------ steps
def answer_question(db, router, game, question, memory, use_memory, meter, dry=False):
    from rulesapp.qa import generation, retrieval
    from ragrules.eval.citation_parse import parse_answer
    from ragrules.llm.router import estimate_tokens
    from ragrules.corpus.inspect import detect_language
    t0 = time.perf_counter()
    res = retrieval.retrieve(db, game.id, [], question, mode="dense", budget_tokens=ANSWER_BUDGET)
    retr_s = time.perf_counter() - t0
    chunks = list(res.chunks)
    lang = detect_language(question)
    while True:
        ctext = " ".join(c.text for c in chunks)
        lines = mem_lines(memory, ctext) if use_memory else ""
        system = answer_system(generation.lang_name(lang), lines)
        body = "Rule excerpts:\n\n" + "\n\n".join(generation.format_fragment(c) for c in chunks)
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": f"{body}\n\nQuestion: {question}"}]
        if estimate_tokens(msgs) + ANSWER_COMPLETION <= MAX_REQ or not chunks:
            break
        chunks.pop()
    rec = {"question": question, "lang": lang, "memory_in_prompt": lines, "n_chunks": len(chunks),
           "request_tokens_est": estimate_tokens(msgs), "retrieval_s": round(retr_s, 2)}
    if dry:
        return rec
    t1 = time.perf_counter()
    p0 = meter.total
    parsed, r, lat = llm_json(router, GEN, msgs, ANSWER_COMPLETION, "tod2_answer", meter)
    retried = 0
    if lang == "uk" and not lang_is_uk(str(parsed.get("answer", ""))):
        retried = 1
        msgs2 = msgs + [{"role": "user", "content": "The answer MUST be in Ukrainian (Ukrainian letters only). Answer again."}]
        parsed, r, lat2 = llm_json(router, GEN, msgs2, ANSWER_COMPLETION, "tod2_answer", meter)
        lat += lat2
    answer = str(parsed.get("answer", ""))
    allowed = words_set(ctext) | words_set(question) | words_set(game.title) | words_set(" ".join(str(t.get("original", "")) for t in parsed.get("terms") or []
                                                                           if isinstance(t, dict)))
    issues = lang_issues(answer, allowed) if lang == "uk" else []
    fixed = False
    if use_memory and (issues or (lang == "uk" and not lang_is_uk(answer))):
        rec["answer_before_fix"], rec["issues_before_fix"] = answer, issues
        answer, l2 = correct_text(router, answer, meter)
        lat += l2
        issues = lang_issues(answer, allowed)
        fixed = True
    pa = parse_answer(r.text)
    cits = generation.check_citations(pa.citations, chunks) if not pa.parse_error else []
    low = ctext.lower()
    terms = []
    for t in (parsed.get("terms") or [])[:4]:
        if not isinstance(t, dict) or not t.get("original"):
            continue
        orig = str(t["original"]).strip()
        key = v3.norm_key(orig)
        tr = str(t.get("translation_uk") or "").strip()
        tr_raw = None
        if tr and lang_issues(tr, words_set(orig)):
            tr_raw, tr = tr, GLOSSARY.get(orig.lower(), "")
        terms.append({"original": orig, "original_norm": key, "translation_uk": tr, "translation_raw_if_fixed": tr_raw,
                      "generic_dropped": key in STOP,
                      "in_fragments": bool(re.search(r"\b" + re.escape(orig.lower()) + r"s?\b", low)),
                      "translation_in_answer": bool(tr) and tr.lower()[:max(4, len(tr) - 2)] in answer.lower()})
    rec.update(answer=answer, refusal=bool(parsed.get("refusal")), terms=terms, latency_s=round(lat, 2),
               wall_s=round(time.perf_counter() - t1, 2), model=r.model, tokens=meter.total - p0, lang_retry=retried,
               lang_fixed=fixed, answer_issues_left=issues,
               citations=[{"document_id": c.document_id, "page": c.page, "quote": c.quote, "verified": c.verified} for c in cits])
    return rec


def explain_term(db, router, game, original, memory, meter):
    from rulesapp.qa import retrieval
    from rulesapp.qa.generation import format_fragment
    from rulesapp.content.common import verify_quote
    from ragrules.llm.router import estimate_tokens
    t0 = time.perf_counter()
    res = retrieval.retrieve(db, game.id, [], f"{original} definition meaning rules", mode="dense", budget_tokens=EXPLAIN_BUDGET)
    retr_s = time.perf_counter() - t0
    chunks = list(res.chunks)
    while True:
        ctext = " ".join(c.text for c in chunks)
        system = explain_system(mem_lines(memory, ctext + " " + original))
        body = "Rule excerpts:\n\n" + "\n\n".join(format_fragment(c) for c in chunks) + f"\n\nTerm to explain: {original}"
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": body}]
        if estimate_tokens(msgs) + EXPLAIN_COMPLETION <= MAX_REQ or not chunks:
            break
        chunks.pop()
    rec = {"original": original, "retrieval_s": round(retr_s, 2), "n_chunks": len(chunks)}
    p0 = meter.total
    lat = 0.0
    if not chunks:
        rec.update(status="not_defined", definition_uk=None, note="у правилах не визначено")
    else:
        try:
            parsed, r, l1 = llm_json(router, GEN, msgs, EXPLAIN_COMPLETION, "tod2_explain", meter)
            lat += l1
            definition = (parsed.get("definition_uk") or "").strip() or None
            quote, doc, page = parsed.get("quote"), parsed.get("document_id"), parsed.get("page")
            rec.update(model=r.model, raw_definition_uk=definition, raw_quote=quote)
            if definition is None:
                rec.update(status="not_defined", definition_uk=None, note="у правилах не визначено")
            else:
                v = verify_quote(quote, doc, page if isinstance(page, int) else None, chunks)
                real = v3.locate_page(v[0], v[1], {}, v[2]) if v else None
                if not (v and real is not None):
                    rec.update(status="not_confirmed", definition_uk=None, note="не підтверджено", document_id=doc, page=page, quote=quote)
                else:
                    rec.update(document_id=v[1], quote=v[0], page=real)
                    allowed = words_set(original)
                    iss = lang_issues(definition, allowed)
                    if iss or not lang_is_uk(definition):
                        rec["lang_issues_before_fix"], rec["definition_before_fix"] = iss, definition
                        definition, l2 = correct_text(router, definition, meter)
                        lat += l2
                        iss = lang_issues(definition, allowed)
                        rec["lang_fixed"] = True
                    if iss:
                        rec.update(status="lang_failed", definition_uk=None, note="мова не пройшла перевірку",
                                   lang_issues_left=iss, raw_after_fix=definition)
                    else:
                        ev = evidence_window(chunks, v[0])
                        ok, why, l3 = support_check(router, original, definition, ev, meter)
                        lat += l3
                        rec["support"] = {"supported": ok, "unsupported": why}
                        if ok:
                            rec.update(status="confirmed", definition_uk=definition)
                        else:
                            rec.update(status="unsupported", definition_uk=None, note="не підтверджено цитатою", raw_after_fix=definition)
        except Exception as e:  # noqa: BLE001
            rec.update(status="error", definition_uk=None, error=f"{type(e).__name__}: {str(e)[:160]}")
    wall = time.perf_counter() - t0
    clean = retr_s + lat
    rec.update(llm_s=round(lat, 2), clean_s=round(clean, 2), total_s=round(wall, 2), wait_s=round(max(0.0, wall - clean), 2),
               tokens=meter.total - p0)
    return rec


# ------------------------------------------------------------------------------------------------ analysis
def stem(s: str) -> str:
    return " ".join(w[:5] for w in v1.variant_key(s).split())


def variants(answers_by_game: dict) -> dict:
    conc: dict[tuple, dict[str, int]] = {}
    for g, ans in answers_by_game.items():
        for a in ans:
            seen = set()
            for t in a.get("terms", []):
                if not t["translation_uk"] or t.get("generic_dropped"):
                    continue
                k = (g, t["original_norm"], stem(t["translation_uk"]))
                if k in seen:
                    continue
                seen.add(k)
                d = conc.setdefault((g, t["original_norm"]), {})
                d[stem(t["translation_uk"])] = d.get(stem(t["translation_uk"]), 0) + 1
    multi = {k: v for k, v in conc.items() if sum(v.values()) >= 2}
    occ = sum(sum(v.values()) for v in multi.values())
    modal = sum(max(v.values()) for v in multi.values())
    diff = {k: v for k, v in multi.items() if len(v) > 1}
    return {"concepts": len(conc), "repeated_concepts": len(multi), "occurrences": occ,
            "modal_share": round(modal / occ, 3) if occ else None, "with_different_variants": len(diff),
            "share_concepts_one_variant": round(1 - len(diff) / len(multi), 3) if multi else None,
            "list": [{"game": k[0], "original": k[1], "variants": v} for k, v in sorted(diff.items())]}


cell, pct = v1.cell, v1.pct


def sample_ids(game: str, keys: list[str]) -> list[str]:
    rng = random.Random(f"{SEED}-{game}")
    ks = sorted(keys)
    return ks if len(ks) <= N_SAMPLE else sorted(rng.sample(ks, N_SAMPLE))


def render(res, base, run_dir, stats, deviations):
    L = ["# Terms on demand, iteration 2 (last) (experiment outside the product)", "",
         f"Run: `{run_dir}`. Criteria: `experiments/term_on_demand.yaml` (unchanged); procedure: `experiments/term_on_demand_v2.yaml`. "
         f"Generator {GEN}; checker (other model) {CHK}; router mode experiment. Quality is NOT assessed here.", "",
         "## Numbers (computed by the script)", ""]
    for k, v in stats.items():
        if not k.startswith("_"):
            L.append(f"- {k}: {v}")
    L += ["", "## DEVIATIONS", ""] + [f"- {d}" for d in deviations]
    n = sum(len(r["sample"]) for r in res.values())
    L += ["", f"## Verifier sample: {n} pairs (<= {N_SAMPLE} per game, seed {SEED}, rng per game = Random('{SEED}-<game>'))", "",
          "| # | game | term | translation_uk | explanation (null = rejected/not defined) | status | quote | page | raw definition if rejected | correct+useful? |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    i = 0
    for g in GAMES:
        r = res.get(g)
        for k in (r["sample"] if r else []):
            e = r["explanations"][k]
            i += 1
            raw = (e.get("raw_after_fix") or e.get("raw_definition_uk")) if e["status"] != "confirmed" else ""
            L.append(f"| {i} | {g} | {cell(e['original'])} | {cell(e.get('translation_uk'))} | "
                     f"{cell(e.get('definition_uk') or e.get('note') or e.get('error'))} | {e['status']} | {cell(e.get('quote'))} | "
                     f"{cell(e.get('page'))} | {cell(raw)} | |")
    L += ["", "## Concept -> different Ukrainian variants (with memory; by 5-letter stems)", "",
          "| game | original | variants (occurrences) |", "|---|---|---|"]
    for x in stats["_var_mem"]["list"]:
        L.append(f"| {x['game']} | {x['original']} | {cell(x['variants'])} |")
    if base:
        L += ["", "## Control without memory: concept -> different variants", "", "| game | original | variants (occurrences) |", "|---|---|---|"]
        for x in stats["_var_base"]["list"]:
            L.append(f"| {x['game']} | {x['original']} | {cell(x['variants'])} |")
    L += ["", "## All flagged terms (criterion b; 'dropped' = removed by the generic-word list)", "",
          "| game | original | translation_uk | in fragments | dropped (generic) | real game term? |", "|---|---|---|---|---|---|"]
    for g in GAMES:
        r = res.get(g)
        seen = set()
        for a in (r["answers"] if r else []):
            for t in a.get("terms", []):
                k = (t["original_norm"], stem(t["translation_uk"]))
                if k in seen:
                    continue
                seen.add(k)
                L.append(f"| {g} | {cell(t['original'])} | {cell(t['translation_uk'])} | {t['in_fragments']} | {t['generic_dropped']} | |")
    L += ["", "## Answers and explanations (full)"]
    for g in GAMES:
        r = res.get(g)
        if not r:
            continue
        L += ["", f"### {g}", ""]
        for i, a in enumerate(r["answers"], 1):
            L += [f"**Q{i}.** {a['question']}", "", cell(a.get("answer")), "",
                  "Terms: " + "; ".join(f"{t['original']} -> {t['translation_uk']}" for t in a.get("terms", [])), ""]
        L += ["| term | status | explanation | page | quote | clean s | wait s |", "|---|---|---|---|---|---|---|"]
        for e in r["explanations"].values():
            L.append(f"| {cell(e['original'])} | {e['status']} | {cell(e.get('definition_uk') or e.get('note') or e.get('error'))} | "
                     f"{cell(e.get('page'))} | {cell(e.get('quote'))} | {e.get('clean_s')} | {e.get('wait_s')} |")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------------------------------ main
def questions_for(game: str) -> list[str]:
    if game in OWN:
        return OWN[game]
    out = []
    for line in (ROOT / "annotations" / "questions" / "dev_uk.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            if d["game"] == game and d.get("language") == "uk":
                out.append(d["text"])
    return out


def update_memory(memory: dict, rec: dict):
    for t in rec["terms"]:
        if not t["translation_uk"] or t["generic_dropped"]:
            continue
        verified = t["translation_in_answer"] and t["in_fragments"]
        cur = memory.get(t["original_norm"])
        if cur is None or (not cur["verified"] and verified):
            memory[t["original_norm"]] = {"original": t["original"].lower(), "uk": t["translation_uk"], "verified": verified}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--games", nargs="*", default=GAMES)
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--total-cap", type=int, default=CAP_TOTAL)
    a = ap.parse_args()
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.deps import LIMITS_SYSTEM
    from rulesapp.config import get_settings
    from ragrules import runmeta
    from ragrules.llm.router import Router

    run_dir = ROOT / "runs" / f"{a.date}_term_on_demand_v2"
    run_dir.mkdir(parents=True, exist_ok=True)
    res_path, base_path = run_dir / "results.json", run_dir / "results_baseline.json"
    mem_path, cache_path = run_dir / "term_memory.json", run_dir / "explain_cache.json"
    load = lambda p, d: json.loads(p.read_text(encoding="utf-8")) if p.exists() else d  # noqa: E731
    res, base = load(res_path, {}), load(base_path, {})
    memory_all, cache = load(mem_path, {}), load(cache_path, {})
    state = load(run_dir / "tokens_state.json", {"main": 0, "control": 0})
    router = None
    if not (a.dry_run or a.report_only):
        s = get_settings()
        router = Router(limits_path=LIMITS_SYSTEM, cache_dir=s.CACHE_DIR, ledger_path=Path(s.CACHE_DIR) / "ledger.jsonl", mode="experiment")
    meter = Meter()
    stopped = None
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        for title in ([] if a.report_only else a.games):
            target = base if a.baseline else res
            if title in target and not a.dry_run:
                print(f"{title}: already done", flush=True)
                continue
            if not a.dry_run and state["main"] + state["control"] + state.get("discarded", 0) + (3000 if a.baseline else 20000) > a.total_cap:
                stopped = f"total cap {a.total_cap} approached ({state['main'] + state['control']}); stopped before {title}"
                print(stopped, flush=True)
                break
            game = db.scalar(select(m.Game).where(m.Game.title == title))
            qs = questions_for(title)
            memory = memory_all.setdefault(title, {})
            g0 = meter.total
            answers, cand = [], OrderedDict()
            if a.dry_run:
                from rulesapp.qa import retrieval
                from rulesapp.qa.generation import format_fragment
                from ragrules.llm.router import estimate_tokens
                for q in qs[:2]:
                    r_ = answer_question(db, None, game, q, memory, True, meter, dry=True)
                    print(f"{title}: answer est={r_['request_tokens_est']} (+{ANSWER_COMPLETION}) chunks={r_['n_chunks']}", flush=True)
                rs = retrieval.retrieve(db, game.id, [], f"{qs[0][:20]} definition meaning rules", mode="dense", budget_tokens=EXPLAIN_BUDGET)
                body = "\n\n".join(format_fragment(c) for c in rs.chunks)
                est = estimate_tokens([{"role": "system", "content": explain_system("")}, {"role": "user", "content": body}])
                print(f"{title}: explain est={est} (+{EXPLAIN_COMPLETION}) chunks={len(rs.chunks)}", flush=True)
                continue
            if a.baseline:
                use_qs = [x["question"] for x in res[title]["answers"]][:5] if title in res else qs[:5]
            else:
                use_qs = qs
            for q in use_qs:
                if not a.baseline:
                    need = min(N_SAMPLE, len(cand) + 2)
                    if len(cand) >= N_SAMPLE:
                        break
                    if len(answers) >= 2 and (meter.total - g0) + EXPL_EST * need + ANS_EST > CAP_GAME:
                        break
                rec = answer_question(db, router, game, q, memory, not a.baseline, meter)
                answers.append(rec)
                if not a.baseline:
                    update_memory(memory, rec)
                    for t in rec["terms"]:
                        if not t["generic_dropped"] and t["original_norm"] not in cand:
                            cand[t["original_norm"]] = t["original"]
                    mem_path.write_text(json.dumps(memory_all, ensure_ascii=False, indent=1), encoding="utf-8")
            a_tok = meter.total - g0
            explanations, sample, skipped = {}, [], []
            if not a.baseline:
                sample = sample_ids(title, list(cand))
                for key in sample:
                    ck = f"{title}|{key}|uk"
                    if ck in cache:
                        explanations[key] = dict(cache[ck], cached=True)
                        continue
                    if meter.total - g0 + EXPL_EST > CAP_GAME:
                        skipped.append(key)
                        continue
                    e = explain_term(db, router, game, cand[key], memory, meter)
                    e["translation_uk"] = (memory.get(key) or {}).get("uk")
                    explanations[key] = e
                    cache[ck] = e
                cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
                sample = [k for k in sample if k in explanations]
            tot = meter.total - g0
            entry = {"answers": answers, "candidates": dict(cand), "sample": sample, "skipped_for_budget": skipped,
                     "explanations": explanations, "tokens_answers": a_tok, "tokens_total": tot, "tokens_by_op_cumulative": dict(meter.by_op)}
            target[title] = entry
            state["control" if a.baseline else "main"] += tot
            (base_path if a.baseline else res_path).write_text(json.dumps(target, ensure_ascii=False, indent=1), encoding="utf-8")
            (run_dir / "tokens_state.json").write_text(json.dumps(state), encoding="utf-8")
            ex = list(explanations.values())
            print(f"{title}: answers={len(answers)} cand={len(cand)} explained={len(ex)} "
                  f"confirmed={sum(e['status'] == 'confirmed' for e in ex)} tokens={tot} (answers {a_tok}) "
                  f"total main/control={state['main']}/{state['control']}", flush=True)
    if a.dry_run:
        return 0
    return finish(a, res, base, run_dir, state, stopped, runmeta)


def finish(a, res, base, run_dir, state, stopped, runmeta):
    ex_all = [e for r in res.values() for e in r["explanations"].values()]
    allans = [x for r in res.values() for x in r["answers"]]
    st = {s: sum(e["status"] == s for e in ex_all) for s in ("confirmed", "not_defined", "not_confirmed", "unsupported", "lang_failed", "error")}
    clean = [e["clean_s"] for e in ex_all if e["status"] != "error" and not e.get("cached")]
    wait = [e["wait_s"] for e in ex_all if not e.get("cached")]
    terms_all = [t for x in allans for t in x["terms"]]
    stats = {"games done": list(res), "answers": len(allans), "refusals": sum(x["refusal"] for x in allans),
             "flagged terms (with repeats)": len(terms_all),
             "dropped as generic": sum(t["generic_dropped"] for t in terms_all),
             "unique candidate terms": sum(len(r["candidates"]) for r in res.values()),
             "pairs in sample": len(ex_all), "explanations by status": st,
             "confirmed share of sample": f"{100 * st['confirmed'] / len(ex_all):.1f}%" if ex_all else None,
             "skipped for budget": sum(len(r["skipped_for_budget"]) for r in res.values()),
             "explain CLEAN s p50/p95 (retrieval + all LLM latencies of the explanation, waits excluded)": f"{pct(clean, .5)}/{pct(clean, .95)}",
             "explain WAIT s (429 retries / rate-limit sleeps; outside p50/p95): max / sum / n>2s":
                 f"{max(wait, default=0)} / {round(sum(wait), 1)} / {sum(w > 2 for w in wait)}",
             "explain total wall s p50/p95 (incl. waits)": f"{pct([e['total_s'] for e in ex_all], .5)}/{pct([e['total_s'] for e in ex_all], .95)}",
             "answer lang retries / fixed by checker / issues left": f"{sum(x.get('lang_retry', 0) for x in allans)} / "
                 f"{sum(x.get('lang_fixed', False) for x in allans)} / {sum(bool(x.get('answer_issues_left')) for x in allans)}",
             "definitions corrected by checker": sum(bool(e.get('lang_fixed')) for e in ex_all),
             "terms with translation replaced (language check)": sum(bool(t.get('translation_raw_if_fixed')) for t in terms_all),
             "tokens per game (main)": {g: r["tokens_total"] for g, r in res.items()},
             "tokens main run": state["main"], "tokens control run (separate)": state["control"],
             "tokens discarded pilot (Catan test run, support-check truncation bug)": state.get("discarded", 0),
             "tokens main + control + discarded": state["main"] + state["control"] + state.get("discarded", 0)}
    stats["_var_mem"] = variants({g: r["answers"] for g, r in res.items()})
    vm = stats["_var_mem"]
    stats["consistency WITH memory (stems), all main answers"] = (
        f"repeated concepts {vm['repeated_concepts']}, occurrences {vm['occurrences']}, modal share {vm['modal_share']}, "
        f"concepts with >1 variant {vm['with_different_variants']}, share of concepts with ONE variant {vm['share_concepts_one_variant']}")
    if base:
        stats["_var_base"] = variants({g: r["answers"] for g, r in base.items()})
        vb = stats["_var_base"]
        stats[f"consistency WITHOUT memory (control; games {list(base)})"] = (
            f"repeated concepts {vb['repeated_concepts']}, occurrences {vb['occurrences']}, modal share {vb['modal_share']}, "
            f"concepts with >1 variant {vb['with_different_variants']}, share with ONE variant {vb['share_concepts_one_variant']}")
        vm5 = variants({g: r["answers"][:5] for g, r in res.items() if g in base})
        stats["consistency WITH memory on the SAME first <=5 questions (games in control)"] = (
            f"repeated concepts {vm5['repeated_concepts']}, occurrences {vm5['occurrences']}, modal share {vm5['modal_share']}, "
            f"concepts with >1 variant {vm5['with_different_variants']}, share with ONE variant {vm5['share_concepts_one_variant']}")
    if stopped:
        stats["STOPPED"] = stopped
    dev = ["Seed = 20261011 from the yaml (iteration 1 used 20261013); sample = up to 10 per game, 6 games; iteration 1 had 28 pairs (Dominion 8), not recorded then.",
           "Game of Thrones HBO replaces The Witcher: Old World in the game list (evaluator's task); its 10 questions are my own simple general ones.",
           f"Router mode = experiment (iteration 1 wrongly used system); generator {GEN}, checker {CHK}.",
           f"Context budgets reduced to fit 20k tokens/game: answers 1200 -> {ANSWER_BUDGET}, explanations 1500 -> {EXPLAIN_BUDGET} (rules in the parent yaml).",
           "Questions per game are ADAPTIVE: asked in order until 10 unique non-generic terms or until the 20k/game cap leaves no room for explanations (min 2); "
           "only the sampled terms are explained. Criterion c is therefore measured on fewer answers than the 20 in the yaml.",
           "SAMPLE SHORTFALL: %d pairs instead of 60 (per game: %s). Reason: the 20k tokens/game cap (an answer costs ~1.5-2k, an explanation with support check ~1.3-1.6k) allowed 4-7 answers per game, which gave only 5-10 unique non-generic terms; Pandemic, Dominion, Wingspan, GoT had 5-6 terms. Reaching 60 needs ~35k tokens/game." % (sum(len(r["sample"]) for r in res.values()), {g: len(r["sample"]) for g, r in res.items()}),
           "Control run covers only Dominion and Pandemic (5 questions each, 14 596 tokens) because of the 150k total cap; the Catan test run (19 284 tokens, discarded) is counted.",
           "Latin words in uk definitions/translations are allowed in parentheses or when they are words of the original term (card names).",
           "The support check sees the quote with ~450 chars of context from the chunk, not all fragments.",
           "Control (no memory, no glossary, no language correction): first <= 5 questions the main run used; only games where the 150k total cap allowed; tokens reported separately and counted in the 150k.",
           "First Catan run (19 284 tokens) was DISCARDED: the support check (completion 150) was truncated by the checker's reasoning tokens (3 errors), and the language check flagged the word 'Catan'; fixed, Catan rerun; discarded tokens are counted in the 150k total.",
           "Tokens = provider usage in responses (prompt+completion); reasoning tokens, if any, are not in this number."]
    if stopped:
        dev.append(stopped)
    runmeta.write_config(run_dir, {"experiment": "term_on_demand_v2", "generator": GEN, "checker": CHK, "seed": SEED,
                                   "config_file": "experiments/term_on_demand_v2.yaml", "criteria_file": "experiments/term_on_demand.yaml"})
    md = render(res, base, f"runs/{a.date}_term_on_demand_v2/", stats, dev)
    (run_dir / "summary.md").write_text(md, encoding="utf-8")
    (ROOT / "reports" / "system" / "term_on_demand_v2.md").write_text(md, encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if not k.startswith("_")}, ensure_ascii=False, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

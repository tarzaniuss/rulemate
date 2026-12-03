"""EXPERIMENT (outside the product): "terms on demand". Criteria: experiments/term_on_demand.yaml (fixed before the run).

For each game: 10 questions -> answers with an extra `terms` field -> per-game term memory (translations reused in the next
prompts) -> explain_term(game, original) for every flagged term (retrieval + one Gemini call, quote verified in the PDF text).
  python scripts/term_on_demand.py --dry-run | --games Catan | (all) | --baseline (no memory, answers only, control)
Nothing is written to the product DB; output goes to runs/<date>_term_on_demand/ and reports/system/term_on_demand.md.
Quality is NOT assessed here (verifier does that)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "app" / "backend", ROOT / "scripts"):
    sys.path.insert(0, str(p))

import yaml  # noqa: E402

import glossary_v3 as v3  # noqa: E402  (locate_page, norm_key helpers)

GAMES = ["Catan", "Dominion", "Scythe", "Pandemic", "Wingspan", "The Witcher: Old World"]
MODEL = "gemini-3.5-flash-lite"
ANSWER_BUDGET = 1200
EXPLAIN_BUDGET = 1500
ANSWER_COMPLETION = 700
EXPLAIN_COMPLETION = 400
MAX_REQ = 6000
SEED = 20261011
N_SAMPLE = 10
MAX_MEMORY_IN_PROMPT = 20
DEVIATIONS = ("бюджет токенів у yaml (120 тис.) перевищено: 154 050 токенів на 3 гри - мою помилку оцінки зафіксовано; "
              "критерій д не вважається провалом ідеї, лише експерименту; 3 решта ігор не дораховано.")
OP_ANSWER, OP_EXPLAIN = "tod_answer", "tod_explain"

OWN_QUESTIONS = {
    "Scythe": ["Що таке мех і що він робить у грі?", "Чим відрізняються робітники від мехів?",
               "Як працює бойова потужність у бою?", "Що таке популярність і на що вона впливає?",
               "Для чого потрібні зірки і як їх отримують?", "Що таке територія і чим особливі території з фабрикою?",
               "Як отримати покращення і що воно дає?", "Що таке зустріч і коли її можна взяти?",
               "Яка мета гри і коли вона закінчується?", "Що таке фракція і чим вона відрізняється від планшета гравця?"],
    "The Witcher: Old World": ["Яка мета гри і як визначають переможця?", "Що таке чудовисько і як з ним б'ються?",
                               "Що таке трофей і як його отримати?", "Що таке зілля і коли його можна використати?",
                               "Як проходить хід гравця?", "Що таке колода і що робити, коли вона закінчується?",
                               "Які компоненти є в коробці?", "Як готуватися до гри?",
                               "Що таке герой і чим відрізняються герої?", "Як відбувається бій з чудовиськом?"],
}


def load_questions(game: str) -> list[str]:
    if game in OWN_QUESTIONS:
        return OWN_QUESTIONS[game]
    out = []
    for line in (ROOT / "annotations" / "questions" / "dev_uk.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            if d["game"] == game and d.get("language") == "uk":
                out.append(d["text"])
    return out[:10]


# ------------------------------------------------------------------------------------------------ prompts
def answer_system(lang_name: str, memory_lines: str) -> str:
    from rulesapp.qa.generation import SYSTEM_TEMPLATE
    s = SYSTEM_TEMPLATE.format(lang=lang_name)
    old = '{"answer": string, "refusal": boolean, "citations": [{"doc": string, "page": integer, "quote": string}]}'
    new = ('{"answer": string, "refusal": boolean, "citations": [{"doc": string, "page": integer, "quote": string}], '
           '"terms": [{"original": string, "translation_uk": string, "is_game_term": true}]}')
    assert old in s
    s = s.replace(old, new)
    s += ('\n11. TERMS: in "terms" list 1-4 of the most important GAME TERMS used in your answer: components, actions, phases, '
          'states, rules concepts that a beginner should have explained. NOT general words (player, turn, card, number, '
          'game), NOT names of individual cards or their effects. "original" = the term exactly as in the excerpts (English, '
          'singular, lowercase unless a proper noun); "translation_uk" = the Ukrainian word(s) exactly as you used them in the '
          'answer (nominative singular); "is_game_term" is always true. If the answer is a refusal or has no such terms: [].')
    if memory_lines:
        s += ('\n12. ESTABLISHED TRANSLATIONS for this game (original = Ukrainian): ' + memory_lines +
              '. Use EXACTLY these Ukrainian renderings whenever the term occurs; do not invent other variants.')
    return s


def explain_system(memory_lines: str) -> str:
    from rulesapp.content.common import QUOTE_RULE, STYLE_RULE
    s = ("You explain ONE board game term to a beginner, using ONLY the rule excerpts from the user.\n"
         "Reply with ONE JSON object and nothing else: "
         '{"definition_uk": string|null, "document_id": string|null, "page": integer|null, "quote": string|null}\n'
         "Rules:\n"
         '1. "definition_uk": 1-2 simple sentences in Ukrainian saying what the term is or does in this game. Only facts '
         "from the excerpts. If the excerpts do NOT explain the term, set definition_uk, document_id, page and quote to null.\n"
         "2. " + QUOTE_RULE + " The quote must be the sentence that explains the term.\n"
         "3. " + STYLE_RULE.format(lang="Ukrainian"))
    if memory_lines:
        s += ("\n4. ESTABLISHED TRANSLATIONS for this game (original = Ukrainian): " + memory_lines +
              ". Use EXACTLY these renderings.")
    return s


def relevant_memory(memory: dict, chunks) -> str:
    low = " ".join(c.text.lower() for c in chunks)
    items = [f"{o} = {t}" for o, t in memory.items() if re.search(r"\b" + re.escape(o) + r"s?\b", low)]
    return "; ".join(items[:MAX_MEMORY_IN_PROMPT])


# ------------------------------------------------------------------------------------------------ LLM
class Meter:
    def __init__(self):
        self.p = self.c = self.n = 0

    def add(self, r):
        self.p += r.prompt_tokens
        self.c += r.completion_tokens
        self.n += 1


def llm_json(router, msgs, completion, op, meter, parse):
    """Gemini only, no fallback; transient errors retried; invalid JSON -> one retry. Returns (parsed, last response, latency)."""
    from ragrules.llm.router import TransportError, estimate_tokens
    from rulesapp.content.common import JSON_MODE
    assert estimate_tokens(msgs) + completion <= MAX_REQ
    lat = 0.0
    err = ""
    for attempt in (0, 1):
        m = msgs if attempt == 0 else msgs + [{"role": "user", "content": "Reply again with ONLY the valid JSON object."}]
        r = None
        for k in range(4):
            try:
                r = router.complete(MODEL, m, completion, op, temperature=0, reasoning_effort="low",
                                    response_format=JSON_MODE, use_cache=False, allow_fallback=False, use_model_params=False)
                break
            except TransportError as e:
                if e.status == 400:
                    err = str(e)[:200]
                    break
                if k == 3:
                    raise
                time.sleep(3 * (k + 1))
        if r is None:
            continue
        meter.add(r)
        lat += r.latency_s
        try:
            return parse(r.text), r, lat
        except Exception as e:  # noqa: BLE001
            err = str(e)[:200]
    raise RuntimeError(f"invalid JSON twice: {err}")


# ------------------------------------------------------------------------------------------------ steps
def answer_question(db, router, game, question, memory, use_memory, meter, retr, dry=False):
    from rulesapp.qa import generation, retrieval
    from rulesapp.content.common import _extract_json
    from ragrules.eval.citation_parse import parse_answer
    from ragrules.llm.router import estimate_tokens
    from ragrules.corpus.inspect import detect_language
    t0 = time.perf_counter()
    res = retrieval.retrieve(db, game.id, [], question, mode="dense", budget_tokens=ANSWER_BUDGET)
    retr_s = time.perf_counter() - t0
    chunks = list(res.chunks)
    lang = detect_language(question)
    while True:
        mem = relevant_memory(memory, chunks) if use_memory else ""
        system = answer_system(generation.lang_name(lang), mem)
        body = "Rule excerpts:\n\n" + "\n\n".join(generation.format_fragment(c) for c in chunks)
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": f"{body}\n\nQuestion: {question}"}]
        if estimate_tokens(msgs) + ANSWER_COMPLETION <= MAX_REQ or not chunks:
            break
        chunks.pop()
    rec = {"question": question, "lang": lang, "memory_in_prompt": mem, "n_chunks": len(chunks),
           "request_tokens_est": estimate_tokens(msgs), "retrieval_s": round(retr_s, 2)}
    if dry:
        return rec
    parsed, r, lat = llm_json(router, msgs, ANSWER_COMPLETION, OP_ANSWER, meter, lambda t: _extract_json(t))
    pa = parse_answer(r.text)
    cits = generation.check_citations(pa.citations, chunks) if not pa.parse_error else []
    low = " ".join(c.text.lower() for c in chunks)
    terms = []
    for t in (parsed.get("terms") or [])[:4]:
        if not isinstance(t, dict) or not t.get("original"):
            continue
        orig = str(t["original"]).strip()
        tr = str(t.get("translation_uk") or "").strip()
        terms.append({"original": orig, "original_norm": v3.norm_key(orig), "translation_uk": tr,
                      "is_game_term": bool(t.get("is_game_term", True)),
                      "in_fragments": bool(re.search(r"\b" + re.escape(orig.lower()) + r"s?\b", low)),
                      "translation_in_answer": bool(tr) and tr.lower()[:max(4, len(tr) - 2)] in str(parsed.get("answer", "")).lower()})
    rec.update(answer=parsed.get("answer", ""), refusal=bool(parsed.get("refusal")), terms=terms, latency_s=round(lat, 2),
               model=r.model, prompt_tokens=r.prompt_tokens, completion_tokens=r.completion_tokens,
               citations=[{"document_id": c.document_id, "page": c.page, "quote": c.quote, "verified": c.verified} for c in cits])
    return rec


def explain_term(db, router, game, original, memory, meter):
    """Retrieval ('<term> definition meaning rules', ~1500 tokens) + one model call; the quote is verified (>= 80%) and the
    page is located in the PDF text layer. Unconfirmed quote -> status 'not_confirmed'; no definition -> 'not_defined'."""
    from rulesapp.qa import retrieval
    from rulesapp.qa.generation import format_fragment
    from rulesapp.content.common import _extract_json, verify_quote
    from ragrules.llm.router import estimate_tokens
    t0 = time.perf_counter()
    res = retrieval.retrieve(db, game.id, [], f"{original} definition meaning rules", mode="dense", budget_tokens=EXPLAIN_BUDGET)
    retr_s = time.perf_counter() - t0
    chunks = list(res.chunks)
    while True:
        system = explain_system(relevant_memory(memory, chunks))
        body = "Rule excerpts:\n\n" + "\n\n".join(format_fragment(c) for c in chunks) + f"\n\nTerm to explain: {original}"
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": body}]
        if estimate_tokens(msgs) + EXPLAIN_COMPLETION <= MAX_REQ or not chunks:
            break
        chunks.pop()
    rec = {"original": original, "retrieval_s": round(retr_s, 2), "n_chunks": len(chunks)}
    if not chunks:
        rec.update(status="not_defined", definition_uk=None, note="у правилах не визначено", llm_s=0, total_s=round(retr_s, 2),
                   prompt_tokens=0, completion_tokens=0)
        return rec
    p0, c0 = meter.p, meter.c
    try:
        parsed, r, lat = llm_json(router, msgs, EXPLAIN_COMPLETION, OP_EXPLAIN, meter, lambda t: _extract_json(t))
    except Exception as e:  # noqa: BLE001
        rec.update(status="error", definition_uk=None, error=f"{type(e).__name__}: {str(e)[:160]}", llm_s=0,
                   total_s=round(time.perf_counter() - t0, 2), prompt_tokens=meter.p - p0, completion_tokens=meter.c - c0)
        return rec
    total = time.perf_counter() - t0
    definition = (parsed.get("definition_uk") or "").strip() or None
    quote, doc, page = parsed.get("quote"), parsed.get("document_id"), parsed.get("page")
    rec.update(model=r.model, llm_s=round(lat, 2), total_s=round(total, 2), prompt_tokens=meter.p - p0,
               completion_tokens=meter.c - c0, raw_definition_uk=definition, raw_quote=quote)
    if definition is None:
        rec.update(status="not_defined", definition_uk=None, note="у правилах не визначено")
        return rec
    v = verify_quote(quote, doc, page if isinstance(page, int) else None, chunks)
    real = v3.locate_page(v[0], v[1], {}, v[2]) if v else None
    if v and real is not None:
        rec.update(status="confirmed", definition_uk=definition, document_id=v[1], quote=v[0], page=real)
    else:
        rec.update(status="not_confirmed", definition_uk=None, note="не підтверджено",
                   document_id=doc, page=page, quote=quote)
    return rec


# ------------------------------------------------------------------------------------------------ analysis
def variant_key(s: str) -> str:
    s = re.sub(r"\(.*?\)", "", s.lower())
    return re.sub(r"[^\w\s'-]", "", s).strip()


def stem(s: str) -> str:
    return " ".join(w[:5] for w in variant_key(s).split())


def variants_table(answers_by_game: dict[str, list[dict]]) -> dict:
    """concept (game, original_norm) -> {variant: occurrences(answers)}; occurrences count once per answer."""
    conc: dict[tuple, dict[str, int]] = {}
    for g, ans in answers_by_game.items():
        for a in ans:
            seen = set()
            for t in a.get("terms", []):
                if not t["translation_uk"]:
                    continue
                k = (g, t["original_norm"], variant_key(t["translation_uk"]))
                if k in seen:
                    continue
                seen.add(k)
                conc.setdefault((g, t["original_norm"]), {})
                conc[(g, t["original_norm"])][variant_key(t["translation_uk"])] = \
                    conc[(g, t["original_norm"])].get(variant_key(t["translation_uk"]), 0) + 1
    multi = {k: v for k, v in conc.items() if sum(v.values()) >= 2}
    occ = sum(sum(v.values()) for v in multi.values())
    modal = sum(max(v.values()) for v in multi.values())
    diff = {k: v for k, v in multi.items() if len(v) > 1}
    stem_diff = 0
    for k, v in multi.items():
        st = {}
        for var, n in v.items():
            st[stem(var)] = 1
        stem_diff += len(st) > 1
    return {"concepts": len(conc), "repeated_concepts": len(multi), "occurrences": occ,
            "modal_share": round(modal / occ, 3) if occ else None, "with_different_variants": len(diff),
            "with_different_variants_after_stem": stem_diff,
            "list": [{"game": k[0], "original": k[1], "variants": v} for k, v in sorted(diff.items())]}


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    i = min(len(xs) - 1, max(0, round(q * (len(xs) - 1))))
    return xs[i]


def cell(s) -> str:
    return "" if s is None else str(s).replace("|", "\\|").replace("\n", " ")


# ------------------------------------------------------------------------------------------------ main
def render(res, base, run_dir, stats):
    L = ["# Terms on demand (experiment outside the product)", "",
         f"Run: `{run_dir}`. Criteria: `experiments/term_on_demand.yaml`. Model: {MODEL} (no fallback). Quality is NOT assessed here.", "",
         "## Numbers (computed by the script)", ""]
    for k, v in stats.items():
        if k.startswith("_"):
            continue
        L.append(f"- {k}: {v}")
    n_pairs = N_SAMPLE * len(res)
    L += ["", f"## Verifier sample: {n_pairs} pairs (10 per game, seed {SEED})", "",
          "| game | term | translation_uk | explanation | quote | page | status | correct+useful? | real game term? |",
          "|---|---|---|---|---|---|---|---|---|"]
    rng = random.Random(SEED)
    for g in GAMES:
        r = res.get(g)
        if not r:
            continue
        ex = list(r["explanations"].values())
        for e in rng.sample(ex, min(N_SAMPLE, len(ex))):
            L.append(f"| {g} | {cell(e['original'])} | {cell(e.get('translation_uk'))} | "
                     f"{cell(e.get('definition_uk') or e.get('note') or e.get('error'))} | {cell(e.get('quote'))} | "
                     f"{cell(e.get('page'))} | {e['status']} | | |")
    L += ["", "## Concept -> different Ukrainian variants (with memory; same original, different translation_uk)", "",
          "| game | original | variants (occurrences) | one variant per verifier? |", "|---|---|---|---|"]
    for x in stats["_var_mem"]["list"]:
        L.append(f"| {x['game']} | {x['original']} | {cell(x['variants'])} | |")
    if base:
        L += ["", "## Control without memory: concept -> different variants", "",
              "| game | original | variants (occurrences) |", "|---|---|---|"]
        for x in stats["_var_base"]["list"]:
            L.append(f"| {x['game']} | {x['original']} | {cell(x['variants'])} |")
    L += ["", "## All flagged terms (for criterion b: is it a real game term?)", "",
          "| game | original | translation_uk | in fragments | real game term? |", "|---|---|---|---|---|"]
    for g in GAMES:
        r = res.get(g)
        if not r:
            continue
        seen = set()
        for a in r["answers"]:
            for t in a.get("terms", []):
                k = (t["original_norm"], variant_key(t["translation_uk"]))
                if k in seen:
                    continue
                seen.add(k)
                L.append(f"| {g} | {cell(t['original'])} | {cell(t['translation_uk'])} | {t['in_fragments']} | |")
    L += ["", "## Answers and explanations (full)"]
    for g in GAMES:
        r = res.get(g)
        if not r:
            continue
        L += ["", f"### {g}", ""]
        for i, a in enumerate(r["answers"], 1):
            L += [f"**Q{i}.** {a['question']}", "", f"{cell(a.get('answer'))}", "",
                  "Terms: " + "; ".join(f"{t['original']} -> {t['translation_uk']}" for t in a.get("terms", [])), ""]
        L += ["| term | status | explanation | page | quote | total s |", "|---|---|---|---|---|---|"]
        for e in r["explanations"].values():
            L.append(f"| {cell(e['original'])} | {e['status']} | {cell(e.get('definition_uk') or e.get('note') or e.get('error'))} | "
                     f"{cell(e.get('page'))} | {cell(e.get('quote'))} | {e.get('total_s')} |")
    return "\n".join(L) + "\n"


def main():
    global SEED
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--games", nargs="*", default=GAMES)
    ap.add_argument("--baseline", action="store_true", help="control: no memory, answers only")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--report-only", action="store_true", help="rebuild report from existing results.json, no DB/LLM")
    ap.add_argument("--seed", type=int, default=SEED, help="sample seed")
    a = ap.parse_args()
    SEED = a.seed
    if a.report_only:
        a.games = []
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from ragrules import runmeta

    run_dir = ROOT / "runs" / f"{a.date}_term_on_demand"
    res_path = run_dir / ("results_baseline.json" if a.baseline else "results.json")
    mem_path = run_dir / "term_memory.json"
    res = json.loads(res_path.read_text(encoding="utf-8")) if res_path.exists() and not a.dry_run else {}
    memory_all = json.loads(mem_path.read_text(encoding="utf-8")) if mem_path.exists() and not a.baseline else {}
    router = None if (a.dry_run or a.report_only) else make_router()
    meter = Meter()
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        for title in a.games:
            if title in res:
                print(f"{title}: already done, skipped", flush=True)
                continue
            game = db.scalar(select(m.Game).where(m.Game.title == title))
            qs = load_questions(title)
            assert len(qs) == 10, (title, len(qs))
            memory = memory_all.setdefault(title, {})
            g0 = (meter.p, meter.c, meter.n)
            answers = []
            for q in (qs[:2] if a.dry_run else qs):
                rec = answer_question(db, router, game, q, memory, not a.baseline, meter, None, dry=a.dry_run)
                answers.append(rec)
                if not a.dry_run and not a.baseline:
                    for t in rec["terms"]:
                        if t["translation_uk"] and t["original_norm"] not in memory:
                            memory[t["original_norm"]] = t["translation_uk"]
                    run_dir.mkdir(parents=True, exist_ok=True)
                    mem_path.write_text(json.dumps(memory_all, ensure_ascii=False, indent=1), encoding="utf-8")
            if a.dry_run:
                print(f"{title}: dry-run request_tokens_est={[x['request_tokens_est'] for x in answers]} "
                      f"(+{ANSWER_COMPLETION} completion, cap {MAX_REQ}) retrieval_s={[x['retrieval_s'] for x in answers]}", flush=True)
                continue
            a_tok = (meter.p - g0[0], meter.c - g0[1], meter.n - g0[2])
            explanations: dict[str, dict] = {}
            if not a.baseline:
                for rec in answers:
                    for t in rec["terms"]:
                        if t["original_norm"] in explanations:
                            explanations[t["original_norm"]]["asked"] += 1
                            continue
                        e = explain_term(db, router, game, t["original"], memory, meter)
                        e.update(translation_uk=memory.get(t["original_norm"]) or t["translation_uk"], asked=1)
                        explanations[t["original_norm"]] = e
            res[title] = {"answers": answers, "explanations": explanations,
                          "tokens_answers": {"prompt": a_tok[0], "completion": a_tok[1], "requests": a_tok[2]},
                          "tokens_total": {"prompt": meter.p - g0[0], "completion": meter.c - g0[1], "requests": meter.n - g0[2]}}
            run_dir.mkdir(parents=True, exist_ok=True)
            res_path.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            ex = list(explanations.values())
            print(f"{title}: answers={len(answers)} terms={sum(len(x['terms']) for x in answers)} unique={len(ex)} "
                  f"confirmed={sum(e['status'] == 'confirmed' for e in ex)} tokens={meter.p - g0[0]}+{meter.c - g0[1]}", flush=True)
    if a.dry_run:
        return 0

    def tokens(r):
        return sum(v["tokens_total"]["prompt"] + v["tokens_total"]["completion"] for v in r.values())

    ex_all = [e for r in res.values() for e in r["explanations"].values()]
    allans = [x for r in res.values() for x in r["answers"]]
    stats: dict = {}
    base_path = run_dir / "results_baseline.json"
    base = json.loads(base_path.read_text(encoding="utf-8")) if base_path.exists() else None
    if a.baseline:
        stats["note"] = "control run without memory (answers only)"
    n_terms = sum(len(x["terms"]) for x in allans)
    stats.update({"games": list(res), "questions": len(allans), "refusals": sum(x["refusal"] for x in allans),
                  "flagged terms (with repeats)": n_terms, "unique terms explained": len(ex_all),
                  "terms in fragments": f"{sum(t['in_fragments'] for x in allans for t in x['terms'])}/{n_terms}",
                  "translation visible in answer": f"{sum(t['translation_in_answer'] for x in allans for t in x['terms'])}/{n_terms}"})
    if ex_all and not a.baseline:
        st = {s: sum(e["status"] == s for e in ex_all) for s in ("confirmed", "not_confirmed", "not_defined", "error")}
        tot = [e["total_s"] for e in ex_all if e["status"] != "error"]
        llm = [e["llm_s"] for e in ex_all if e.get("llm_s")]
        stats.update({"explanations by status": st,
                      "confirmed share": f"{100 * st['confirmed'] / len(ex_all):.1f}%",
                      "explain total s p50/p95 (retrieval+LLM, no cache)": f"{pct(tot, .5)}/{pct(tot, .95)}",
                      "explain LLM-only s p50/p95": f"{pct(llm, .5)}/{pct(llm, .95)}",
                      "explain models": sorted({e.get("model", "-") for e in ex_all}),
                      "answer latency s p50/p95": f"{pct([x['latency_s'] for x in allans], .5)}/{pct([x['latency_s'] for x in allans], .95)}"})
        stats["tokens main run (answers+explanations)"] = tokens(res)
        stats["tokens answers only"] = sum(v["tokens_answers"]["prompt"] + v["tokens_answers"]["completion"] for v in res.values())
        stats["tokens explanations only"] = stats["tokens main run (answers+explanations)"] - stats["tokens answers only"]
    stats["_var_mem"] = variants_table({g: r["answers"] for g, r in res.items()})
    if base:
        stats["_var_base"] = variants_table({g: r["answers"] for g, r in base.items()})
        stats["tokens control run (no memory)"] = tokens(base)
    vm = stats["_var_mem"]
    stats["consistency WITH memory"] = (f"repeated concepts {vm['repeated_concepts']}, modal-variant share {vm['modal_share']}, "
                                        f"concepts with >1 variant {vm['with_different_variants']} (after crude stemming "
                                        f"{vm['with_different_variants_after_stem']})")
    if base:
        vb = stats["_var_base"]
        stats["consistency WITHOUT memory (control)"] = (f"repeated concepts {vb['repeated_concepts']}, modal-variant share "
                                                         f"{vb['modal_share']}, concepts with >1 variant {vb['with_different_variants']} "
                                                         f"(after crude stemming {vb['with_different_variants_after_stem']})")
    if a.report_only:
        stats["tokens per game"] = {g: r["tokens_total"]["prompt"] + r["tokens_total"]["completion"] for g, r in res.items()}
        vm = stats["_var_mem"]
        if vm["repeated_concepts"]:
            stats["share of repeated concepts with ONE variant (memory)"] = (
                f"{100 * (1 - vm['with_different_variants'] / vm['repeated_concepts']):.1f}%")
        stats["DEVIATIONS"] = DEVIATIONS
    else:
      runmeta.write_config(run_dir, {"experiment": "term_on_demand", "model": MODEL, "answer_budget": ANSWER_BUDGET,
                                   "explain_budget": EXPLAIN_BUDGET, "games": GAMES, "sample_seed": SEED,
                                   "criteria_file": "experiments/term_on_demand.yaml", "request_cap": MAX_REQ})
    md = render(res, base, f"runs/{a.date}_term_on_demand/", stats)
    if not a.baseline:
        (run_dir / "summary.md").write_text(md, encoding="utf-8")
        (ROOT / "reports" / "system" / "term_on_demand.md").write_text(md, encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if not k.startswith("_")}, ensure_ascii=False, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

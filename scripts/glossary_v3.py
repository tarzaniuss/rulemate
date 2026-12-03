"""EXPERIMENT (outside the product), iteration 2 (v3, the LAST one): glossary.

Changes vs v2: (1) card/component terms must carry the effect in definition_uk; (2) fixed UK term dictionary
(experiments/glossary_uk_terms.yaml) + second independent language check by another model family (gpt-oss-120b on Groq,
capped; the rest by gemini-3.1-flash-lite); (3) page = real location of the quote in the PDF text; (4) noise filter only by
an explicit generic list, CAPS headings and OCR glue; (5) better dedup.
  python scripts/glossary_v3.py --dry-run | python scripts/glossary_v3.py
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

import yaml  # noqa: E402
import glossary_v2 as v2  # noqa: E402

GAMES = v2.GAMES
WRITER = "gemini-3.5-flash-lite"
LANG_MODEL_A = "openai/gpt-oss-120b"       # different family/provider than the writer
LANG_MODEL_B = "gemini-3.1-flash-lite"     # used when the Groq cap is reached or Groq fails
GROQ_CAP = 20000
BATCH_TOKENS = 3200
v2.EXTRACT_COMPLETION = 1500
PROOF_BATCH = 20
LANG_BATCH = 35
SEED = 20261011
PROMPT_VERSION = "glossary-v3"
OPERATION = "glossary_v3"
UKDICT = yaml.safe_load((ROOT / "experiments" / "glossary_uk_terms.yaml").read_text(encoding="utf-8"))["terms"]
UK_VALUES = {v.lower() for v in UKDICT.values()}

# explicit generic words/phrases only (lowercase)
GENERIC = set("""combat reroll scorepad scoresheet scoring caching-food player players turn turns game card cards
round rounds point points piece pieces token tokens board rule rules setup action actions end start example note page total
value type winner cost bonus score dice die""".split())
HEADING_JUNK = v2.HEADING_JUNK


def is_noise(term: str) -> str | None:
    t = term.strip()
    words = re.findall(r"[\w'’-]+", t)
    if not words or len(t) < 3:
        return "too short"
    if re.search(r"[a-zа-яіїєґ][A-ZА-ЯІЇЄҐ]", t) or re.search(r"[A-Z]{3,}[a-z]{2,}", t):
        return "OCR artifact (glued words)"
    if any(ch.isdigit() for ch in t):
        return "contains digits"
    if t.upper() == t and any(ch.isalpha() for ch in t):
        return "CAPS heading"
    low = "-".join(w.lower() for w in words)
    if low in GENERIC:
        return "generic word (explicit list)"
    if all(w.lower() in v2.COLORS or w.lower() in v2.NUMBERS for w in words):
        return "colour/number"
    if HEADING_JUNK.match(t):
        return "section heading"
    return None


def norm_key(term: str) -> str:
    t = re.sub(r"^(the|a|an)\s+", "", term.strip().lower())
    return v2.norm_key(t)


def dict_prompt(text: str = "") -> str:
    low = text.lower()
    rel = {k: v for k, v in UKDICT.items() if k in low or k.rstrip("s") in low}
    return "; ".join(f"{k} = {v}" for k, v in rel.items()) or "(none)"


def extract_prompt(text: str = "") -> str:
    from rulesapp.content.common import QUOTE_RULE, STYLE_RULE
    return (
        "You build a glossary of GAME TERMS for a board game rules assistant, using ONLY the rule excerpts from the user.\n"
        "Reply with ONE JSON object and nothing else, of this shape:\n"
        '{"terms": [{"term": string, "translation_uk": string|null, "definition_uk": string, "document_id": string, '
        '"page": integer, "quote": string}]}\n'
        "Rules:\n"
        f"1. List up to {v2.MAX_TERMS_PER_BATCH} GAME-SPECIFIC terms that are DEFINED or INTRODUCED in these excerpts: names of "
        "components, actions, phases, states and rules that a new player must look up. Do NOT list general words (player, "
        "turn, card, draw, colours, numbers) or section headings. If nothing qualifies, return an empty list.\n"
        "2. EFFECT RULE (only for names of individual cards/components with an effect, not for general rules concepts): for such a name, definition_uk MUST say what it "
        "does or is for, taken from the quote (e.g. what the player gets or may do). If the quote does not explain the "
        "effect or meaning (it only gives the card type, a colour or a list), do NOT include that term at all.\n"
        '3. "term": exactly as the rules write it, singular, normal capitalisation.\n'
        '4. "translation_uk": ONLY a value from this fixed dictionary that matches the term, otherwise null. Never invent '
        "a translation of a name. The dictionary is NOT a list of terms to extract: extract every game-specific term found in "
        "the excerpts, whether or not it is in the dictionary. Dictionary: " + dict_prompt(text) + ".\n"
        '5. "definition_uk": 1-2 simple sentences in Ukrainian saying what the term is or does in this game. Use the '
        "dictionary's Ukrainian words for those concepts; keep proper names of cards and components in English.\n"
        "6. " + QUOTE_RULE + " The quote should be the sentence that defines or explains the term.\n"
        "7. " + STYLE_RULE.format(lang="Ukrainian"))


def proof_prompt() -> str:
    return (
        "You are a proofreader and fact checker for a Ukrainian glossary of board game terms.\n"
        "The user sends numbered entries: term, translation_uk, definition_uk and the rules quote the definition is based on.\n"
        "For EACH entry decide:\n"
        '- "ok": Ukrainian fields are correct and the definition is fully supported by the quote.\n'
        '- "fix": fix spelling/grammar/word choice of definition_uk, or remove anything the quote does not say; give the '
        'corrected "definition_uk" and "translation_uk" (translation_uk must be null unless it is a value of this fixed '
        "dictionary: " + ", ".join(sorted(UK_VALUES)) + ").\n"
        '- "drop": the definition contradicts or is not supported by the quote, OR the term is not game-specific, OR the term '
        "names an individual card or component (not a general rules concept) and the definition says only its type/colour/category and not what it does or means "
        "(for example 'a treasure or action card' is NOT enough).\n"
        'Reply with ONE JSON object only: {"items": [{"i": int, "status": "ok"|"fix"|"drop", "translation_uk": string|null, '
        '"definition_uk": string}]}. For "ok" and "drop" give only i and status. Plain natural Ukrainian, short sentences.')


def lang_prompt() -> str:
    return (
        "You are a native Ukrainian copy editor for a board game glossary. The user sends numbered entries "
        "'i | term | translation_uk | definition_uk'. Find in translation_uk and definition_uk: typos, non-existent words, "
        "calques from English, wrong grammatical agreement, unfortunate word choices. Keep card and component names in "
        "English; do not change facts. translation_uk must be null or one of: " + ", ".join(sorted(UK_VALUES)) + ".\n"
        'Reply with ONE JSON object only: {"fixes": [{"i": int, "translation_uk": string|null, "definition_uk": string}]} '
        "listing ONLY the entries that you changed, with the full corrected text. If nothing needs fixing: {\"fixes\": []}.")


def _schemas():
    from pydantic import BaseModel, Field
    GTerm, GResult, PItem, PResult = v2._schemas()
    GTerm.model_fields["definition_uk"].annotation = str | None
    GTerm.model_fields["definition_uk"].default = ""
    GTerm.model_rebuild(force=True)
    GResult.model_rebuild(force=True)

    class LFix(BaseModel):
        i: int
        translation_uk: str | None = None
        definition_uk: str | None = None

    class LResult(BaseModel):
        fixes: list[LFix] = Field(default_factory=list)

    return GResult, PResult, LResult


class Meter(v2.Meter):
    def __init__(self):
        super().__init__()
        self.by_model_tokens: dict[str, int] = {}

    def add(self, g):
        super().add(g)
        self.by_model_tokens[g.model] = self.by_model_tokens.get(g.model, 0) + g.prompt_tokens + g.completion_tokens


def gj(router, model, msgs, schema, op, completion):
    """JSON generation with an EXPLICIT model, no fallback (keeps the independence of the language check)."""
    from rulesapp.content.common import Generated, ContentGenerationError, JSON_MODE, _extract_json
    from ragrules.llm.router import TransportError, estimate_tokens
    from pydantic import ValidationError
    pt = ct = 0
    err = ""
    for attempt in (0, 1):
        m = msgs if attempt == 0 else msgs + [{"role": "user", "content": "Reply again with ONLY the valid JSON object."}]
        r = None
        for k in range(4):
            try:
                r = router.complete(model, m, completion, op, temperature=0, reasoning_effort="low",
                                    response_format=JSON_MODE, use_cache=(attempt == 0), allow_fallback=False,
                                    use_model_params=False)
                break
            except TransportError as e:
                if e.status == 400:
                    err = str(e)[:200]
                    break
                if "429" in str(e) or "quota" in str(e).lower() or k == 3:
                    raise
                time.sleep(3 * (k + 1))
            except Exception:  # noqa: BLE001
                if k == 3:
                    raise
                time.sleep(3 * (k + 1))
        if r is None:
            continue
        pt += r.prompt_tokens
        ct += r.completion_tokens
        try:
            return Generated(schema.model_validate(_extract_json(r.text)), r.model, r.provider, False, attempt == 1, pt, ct,
                             estimate_tokens(m))
        except (ValueError, ValidationError) as e:
            err = str(e)[:200]
    raise ContentGenerationError(err)


# ------------------------------------------------------------------------------------------------ pages
_PAGE_CACHE: dict[str, list[str]] = {}


def pdf_pages(doc_id: str, reg: dict) -> list[str]:
    if doc_id not in _PAGE_CACHE:
        import fitz
        f = ROOT / "data" / "pdfs" / f"{doc_id}.pdf"
        pages: list[str] = []
        if f.exists():
            with fitz.open(f) as d:
                pages = [p.get_text() for p in d]
        _PAGE_CACHE[doc_id] = pages
    return _PAGE_CACHE[doc_id]


def locate_page(quote: str, doc_id: str, reg: dict, hint: int | None) -> int | None:
    """1-based PDF page where the quote really sits in the text layer (best coverage; ties -> hint, then lower)."""
    from ragrules.eval.evidence_check import quote_coverage
    best, bp = 0.0, None
    for n, txt in enumerate(pdf_pages(doc_id, reg), 1):
        cov = quote_coverage(quote, txt)
        if cov > best + 1e-9 or (abs(cov - best) <= 1e-9 and cov > 0 and n == hint):
            best, bp = cov, n
    return bp if best >= 0.8 - 1e-9 else None


# ------------------------------------------------------------------------------------------------ stages
def extract(router, batch, GResult, meter, dry, reg, depth=0):
    from rulesapp.content.common import MAX_REQUEST_TOKENS, verify_quote
    from rulesapp.qa.generation import format_fragment
    body = "Rule excerpts:\n\n" + "\n\n".join(format_fragment(c) for c in batch) + "\n\nList the game terms now."
    msgs, total = v2.build(extract_prompt(body), body, v2.EXTRACT_COMPLETION)
    if total > MAX_REQUEST_TOKENS and len(batch) > 1:
        h = len(batch) // 2
        return (extract(router, batch[:h], GResult, meter, dry, reg, depth + 1)
                + extract(router, batch[h:], GResult, meter, dry, reg, depth + 1))
    if dry:
        meter.n += 1
        meter.p += total - v2.EXTRACT_COMPLETION
        return []
    try:
        g = gj(router, WRITER, msgs, GResult, OPERATION, v2.EXTRACT_COMPLETION)
    except Exception as e:  # noqa: BLE001
        meter.errors.append(f"extract: {type(e).__name__}: {str(e)[:200]}")
        return []
    meter.add(g)
    out = []
    for t in g.obj.terms:
        if not (t.definition_uk or "").strip():
            continue
        rec = {"term": t.term.strip(), "translation_uk": (t.translation_uk or "").strip() or None,
               "definition_uk": t.definition_uk.strip(), "document_id": t.document_id, "page": t.page, "quote": t.quote}
        v = verify_quote(t.quote, t.document_id, t.page, batch)
        if v:
            rec.update(quote=v[0], document_id=v[1], page=v[2], verified=True)
            real = locate_page(v[0], v[1], reg, v[2])
            rec["page_chunk"] = v[2]
            if real is not None:
                rec["page"] = real
            rec["page_from_pdf"] = real is not None
        else:
            rec["verified"] = False
        out.append(rec)
    return out


def merge(terms):
    seen: dict[str, dict] = {}
    for t in terms:
        k = norm_key(t["term"])
        cur = seen.get(k)
        if cur is None:
            seen[k] = t
        else:
            if len(t["definition_uk"]) > len(cur["definition_uk"]):
                for f in ("definition_uk", "quote", "page", "document_id", "translation_uk"):
                    cur[f] = t[f]
            cur.setdefault("merged", []).append(t["term"])
    return list(seen.values())


def proofread(router, terms, PResult, meter, dry):
    stats = {"ok": 0, "fix": 0, "drop": 0, "unreviewed": 0, "requests": 0}
    kept = []
    for s in range(0, len(terms), PROOF_BATCH):
        part = terms[s:s + PROOF_BATCH]
        stats["requests"] += 1
        lines = [f'{i}. term: {t["term"]} | translation_uk: {t.get("translation_uk")} | definition_uk: {t["definition_uk"]} '
                 f'| quote: {t["quote"]}' for i, t in enumerate(part)]
        msgs, total = v2.build(proof_prompt(), "\n".join(lines) + "\n\nCheck all entries now.", v2.PROOF_COMPLETION)
        if dry:
            meter.n += 1
            meter.p += total - v2.PROOF_COMPLETION
            kept += part
            continue
        verdict = {}
        try:
            g = gj(router, WRITER, msgs, PResult, OPERATION + "_proof", v2.PROOF_COMPLETION)
            meter.add(g)
            verdict = {it.i: it for it in g.obj.items}
        except Exception as e:  # noqa: BLE001
            meter.errors.append(f"proof: {type(e).__name__}: {str(e)[:200]}")
        for i, t in enumerate(part):
            it = verdict.get(i)
            st = it.status.strip().lower() if it else "unreviewed"
            if st not in ("ok", "fix", "drop"):
                st = "unreviewed"
            stats[st] += 1
            if st == "drop":
                t["dropped_by"] = "proofreader"
                stats.setdefault("dropped", []).append({"term": t["term"], "definition_uk": t["definition_uk"]})
                continue
            if st == "fix" and it is not None:
                if it.definition_uk and it.definition_uk.strip():
                    t["definition_uk"] = it.definition_uk.strip()
                t["translation_uk"] = (it.translation_uk or "").strip() or None
            t["proof"] = st
            kept.append(t)
    return kept, stats


def lang_check(router, terms, LResult, meter, groq, dry):
    """Second, independent language pass. Groq (other family) until its cap, then gemini-3.1-flash-lite."""
    from ragrules.llm.router import estimate_tokens
    st = {"requests": 0, "changed": 0, "by_model": {}, "errors": []}
    for s in range(0, len(terms), LANG_BATCH):
        part = terms[s:s + LANG_BATCH]
        lines = [f'{i} | {t["term"]} | {t.get("translation_uk")} | {t["definition_uk"]}' for i, t in enumerate(part)]
        comp = 1300
        msgs = [{"role": "system", "content": lang_prompt()}, {"role": "user", "content": "\n".join(lines) + "\n\nCheck now."}]
        est = estimate_tokens(msgs)
        if dry:
            meter.n += 1
            meter.p += est
            continue
        use_groq = groq["used"] + est + 500 <= GROQ_CAP and not groq["off"]
        order = [LANG_MODEL_A, LANG_MODEL_B] if use_groq else [LANG_MODEL_B]
        g = None
        for model in order:
            try:
                g = gj(router, model, msgs, LResult, OPERATION + "_lang", comp)
                break
            except Exception as e:  # noqa: BLE001
                st["errors"].append(f"{model}: {type(e).__name__}: {str(e)[:150]}")
                if model == LANG_MODEL_A:
                    groq["off"] = True
        if g is None:
            continue
        meter.add(g)
        st["requests"] += 1
        st["by_model"][g.model] = st["by_model"].get(g.model, 0) + 1
        if g.model == LANG_MODEL_A:
            groq["used"] += g.prompt_tokens + g.completion_tokens
        for f in g.obj.fixes:
            if 0 <= f.i < len(part):
                t = part[f.i]
                if f.definition_uk and f.definition_uk.strip() and f.definition_uk.strip() != t["definition_uk"]:
                    t.setdefault("lang_before", t["definition_uk"])
                    t["definition_uk"] = f.definition_uk.strip()
                    t["lang_fixed_by"] = g.model
                    st["changed"] += 1
                if f.translation_uk is not None or "translation_uk" in f.model_fields_set:
                    t["translation_uk"] = (f.translation_uk or "").strip() or None
        time.sleep(1)
    return st


def enforce_dict(t):
    tr = (t.get("translation_uk") or "").strip().lower()
    if tr and tr not in UK_VALUES:
        t["translation_dropped"] = t["translation_uk"]
        t["translation_uk"] = None
        tr = ""
    if not tr:
        k = re.sub(r"^(the|a|an)\s+", "", t["term"].lower())
        if k in UKDICT:
            t["translation_uk"] = UKDICT[k]
    else:
        t["translation_uk"] = next(v for v in UKDICT.values() if v.lower() == tr)


# ------------------------------------------------------------------------------------------------ per game
def process_game(db, router, game, dry, reg, groq):
    from sqlalchemy import select
    from rulesapp import models as m
    GResult, PResult, LResult = _schemas()
    docs = [gd.document_id for gd in db.scalars(select(m.GameDocument).where(m.GameDocument.game_id == game.id))]
    docs.sort(key=lambda d: (d != game.base_document_id, d))
    order = {d: i for i, d in enumerate(docs)}
    rows = list(db.scalars(select(m.Chunk).where(m.Chunk.document_id.in_(docs), m.Chunk.method == v2.METHOD)))
    rows.sort(key=lambda c: (order[c.document_id], min(c.pages or [0]), c.id))
    batches = v2.make_batches(rows, BATCH_TOKENS)
    meter = Meter()
    raw = []
    for b in batches:
        raw += extract(router, b, GResult, meter, dry, reg)
    r = {"game_id": game.id, "title": game.title, "n_chunks": len(rows), "n_batches": len(batches), "extracted": len(raw)}
    ver = [t for t in raw if t["verified"]]
    r["quote_failed"] = [t for t in raw if not t["verified"]]
    r["after_quote_check"] = len(ver)
    r["page_changed_vs_chunk"] = sum(1 for t in ver if t.get("page_from_pdf") and t["page"] != t.get("page_chunk"))
    r["page_not_found_in_pdf"] = sum(1 for t in ver if not t.get("page_from_pdf"))
    pre, noise = [], []
    for t in ver:
        why = is_noise(t["term"])
        if why:
            noise.append({**t, "reason": why})
        else:
            pre.append(t)
    merged = merge(pre)
    r["after_noise_and_merge"] = len(merged)
    proofed, pst = proofread(router, merged, PResult, meter, dry)
    r["proofread"] = pst
    r["after_proofread"] = len(proofed)
    lst = lang_check(router, proofed, LResult, meter, groq, dry)
    r["lang_check"] = lst
    for t in proofed:
        enforce_dict(t)
    final = merge(proofed)
    r["dedup_after"] = len(proofed) - len(final)
    r["noise_removed"] = noise
    r["accepted"] = final
    r["dropped_by_proofreader"] = len(merged) - len(proofed)
    r["tokens"] = {"requests": meter.n, "prompt": meter.p, "completion": meter.c, "models": meter.models,
                   "tokens_by_model": meter.by_model_tokens}
    r["errors"] = meter.errors
    return r


# ------------------------------------------------------------------------------------------------ report
def v2_sample_terms() -> dict[str, set[str]]:
    p = ROOT / "runs" / "2026-10-10_glossary_v2" / "results.json"
    rng = random.Random(v2.SEED)
    out = {}
    for r in json.loads(p.read_text(encoding="utf-8")):
        s = rng.sample(r["accepted"], min(v2.N_SAMPLE, len(r["accepted"])))
        out[r["title"]] = {norm_key(t["term"]) for t in s}
    return out


def render(results, run_dir):
    cell = v2.cell
    old = v2_sample_terms()
    rng = random.Random(SEED)
    L = ["# Glossary experiment v3 (iteration 2, last; outside the product)", "",
         f"Run: `{run_dir}`. Criteria: `experiments/glossary.yaml`. Dictionary: `experiments/glossary_uk_terms.yaml`. Pipeline: "
         f"batches ~{BATCH_TOKENS} tok -> extraction ({WRITER}) -> quote check >= 80% + page from PDF text -> noise filter "
         f"(explicit list, CAPS, OCR) + dedup -> proofreading ({WRITER}; effect rule) -> language check ({LANG_MODEL_A} up to "
         f"{GROQ_CAP} tokens, then {LANG_MODEL_B}) -> dictionary enforcement + dedup. Quality is NOT assessed here.", "",
         "| game | chunks | batches | extracted | quote ok | after noise+merge | after proofreading (dropped) | accepted (final) | "
         "noise removed | requests | tokens prompt+completion |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    tp = tc = 0
    for r in results:
        t = r["tokens"]
        tp += t["prompt"]
        tc += t["completion"]
        L.append(f"| {r['title']} | {r['n_chunks']} | {r['n_batches']} | {r['extracted']} | {r['after_quote_check']} | "
                 f"{r['after_noise_and_merge']} | {r['after_proofread']} ({r['dropped_by_proofreader']}) | {len(r['accepted'])} | "
                 f"{len(r['noise_removed'])} | {t['requests']} | {t['prompt']}+{t['completion']} |")
    L += ["", f"Total tokens: prompt {tp}, completion {tc}, sum {tp + tc} (target <= 300000)."]
    for r in results:
        p, ls = r["proofread"], r["lang_check"]
        L += ["", f"## {r['title']}", "",
              f"Proofreading: ok {p['ok']}, fix {p['fix']}, drop {p['drop']}, unreviewed {p['unreviewed']}. Language check: "
              f"{ls['requests']} requests {ls['by_model']}, changed {ls['changed']}. Pages: from PDF text, differ from chunk page "
              f"in {r['page_changed_vs_chunk']}, not found {r['page_not_found_in_pdf']}. Duplicates merged after: {r['dedup_after']}. "
              f"Tokens by model: {r['tokens']['tokens_by_model']}. Errors: {r['errors'] + ls['errors'] or 'none'}.", "",
              "### Accepted terms (full list)", "",
              "| term | translation_uk | definition_uk | page | proof | quote |", "|---|---|---|---|---|---|"]
        for t in sorted(r["accepted"], key=lambda x: x["term"].lower()):
            L.append(f"| {cell(t['term'])} | {cell(t['translation_uk'])} | {cell(t['definition_uk'])} | {t['page']} | "
                     f"{t.get('proof', '')} | {cell(t['quote'])} |")
        pool = [t for t in r["accepted"] if norm_key(t["term"]) not in old.get(r["title"], set())]
        sample = rng.sample(pool, min(v2.N_SAMPLE, len(pool)))
        L += ["", f"### Verifier sample ({v2.N_SAMPLE} NEW random accepted terms, seed {SEED}, v2 sample excluded)", "",
              "| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |",
              "|---|---|---|---|---|---|---|---|"]
        for t in sample:
            L.append(f"| {cell(t['term'])} | {cell(t['translation_uk'])} | {cell(t['definition_uk'])} | {t['page']} | "
                     f"{cell(t['quote'])} | | | |")
        if r["noise_removed"]:
            L += ["", "### Removed by noise filter", "", "| term | reason |", "|---|---|"]
            L += [f"| {cell(t['term'])} | {t['reason']} |" for t in r["noise_removed"]]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--games", nargs="*", default=GAMES)
    ap.add_argument("--update", action="store_true", help="replace only --games in an existing results.json of today")
    ap.add_argument("--repage", action="store_true", help="no LLM: recompute pages from the PDF text for today's results.json")
    a = ap.parse_args()
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from ragrules import runmeta

    reg = {}
    for line in (ROOT / "data" / "registry.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            reg[e["id"]] = e
    if a.repage:
        rd = ROOT / "runs" / f"{dt.date.today().isoformat()}_glossary_v3"
        res = json.loads((rd / "results.json").read_text(encoding="utf-8"))
        for r in res:
            ch = nf = 0
            for t in r["accepted"]:
                real = locate_page(t["quote"], t["document_id"], reg, t.get("page"))
                if real is None:
                    nf += 1
                elif real != t["page"]:
                    t["page_before_repage"], t["page"] = t["page"], real
                    ch += 1
            r["page_changed_vs_chunk"] = r.get("page_changed_vs_chunk", 0) + ch
            r["page_not_found_in_pdf"] = nf
            print(r["title"], "repage changed", ch, "not found", nf)
        (rd / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        md = render(res, f"runs/{dt.date.today().isoformat()}_glossary_v3/")
        (rd / "summary.md").write_text(md, encoding="utf-8")
        (ROOT / "reports" / "system" / "glossary_v3.md").write_text(md, encoding="utf-8")
        return 0
    router = None if a.dry_run else make_router()
    day = dt.date.today().isoformat()
    run_dir = ROOT / "runs" / f"{day}_glossary_v3"
    groq = {"used": 0, "off": False}
    results = []
    prev = {}
    if a.update:
        for r in json.loads((run_dir / "results.json").read_text(encoding="utf-8")):
            prev[r["title"]] = r
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        for title in a.games:
            game = db.scalar(select(m.Game).where(m.Game.title == title))
            if game is None:
                print(f"game not found: {title}", flush=True)
                continue
            r = process_game(db, router, game, a.dry_run, reg, groq)
            prev[r["title"]] = r
            results = [prev[g] for g in GAMES if g in prev]
            print(f"{r['title']}: batches={r['n_batches']} extracted={r['extracted']} quote_ok={r['after_quote_check']} "
                  f"pre={r['after_noise_and_merge']} proofed={r['after_proofread']} final={len(r['accepted'])} "
                  f"tokens={r['tokens']['prompt']}+{r['tokens']['completion']} groq_used={groq['used']} "
                  f"errors={len(r['errors']) + len(r['lang_check']['errors'])}", flush=True)
            if not a.dry_run:
                run_dir.mkdir(parents=True, exist_ok=True)
                (run_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.dry_run:
        return 0
    runmeta.write_config(run_dir, {"experiment": "glossary", "iteration": 2, "prompt_version": PROMPT_VERSION,
                                   "writer": WRITER, "lang_models": [LANG_MODEL_A, LANG_MODEL_B], "groq_cap": GROQ_CAP,
                                   "games": GAMES, "update_run_games": a.games, "batch_tokens": BATCH_TOKENS, "proof_batch": PROOF_BATCH,
                                   "lang_batch": LANG_BATCH, "quote_threshold": 0.8, "sample_seed": SEED,
                                   "chunk_method": v2.METHOD})
    md = render(results, f"runs/{day}_glossary_v3/")
    (run_dir / "summary.md").write_text(md, encoding="utf-8")
    (ROOT / "reports" / "system" / "glossary_v3.md").write_text(md, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

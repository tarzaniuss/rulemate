"""EXPERIMENT (outside the product), iteration 1 (v2): glossary with full-document coverage.

Per game: chunks (by page order) -> batches of ~3000 tokens -> model extracts terms defined/introduced in the batch
-> verify_quote >= 80% -> merge/dedup -> proofreading pass (<= 25 terms per request: ok/fix/drop) -> noise filter.
Criteria are fixed in experiments/glossary.yaml. Output: runs/<date>_glossary_v2/ + reports/system/glossary_v2.md

  python scripts/glossary_v2.py --dry-run      # batches + request sizes, no LLM
  python scripts/glossary_v2.py                # real models
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))

GAMES = ["Catan", "Dominion", "Scythe", "Pandemic", "Wingspan", "The Witcher: Old World"]
METHOD = "structural"
BATCH_TOKENS = 3000
MAX_TERMS_PER_BATCH = 10
EXTRACT_COMPLETION = 1800
PROOF_BATCH = 25
PROOF_COMPLETION = 2000
PROMPT_VERSION = "glossary-v2"
OPERATION = "glossary_v2"
N_SAMPLE = 15
SEED = 20261010

COLORS = set("red blue green yellow white black orange purple brown grey gray pink".split())
NUMBERS = set("one two three four five six seven eight nine ten eleven twelve first second third fourth fifth sixth".split())
COMMON = set("""player players turn turns game games card cards round rounds point points piece pieces token tokens board
rule rules setup play action actions reset wager end start first last next draw discard total value type base example
note page step phase number numbers set build place move choose cost bonus score win winner special game end""".split())
HEADING_JUNK = re.compile(r"^(round end|game end|turn end|end of .*|setup|contents|components|overview|introduction)$", re.I)


# ------------------------------------------------------------------------------------------------ helpers
def tok(c) -> int:
    return int(c.tokens or 0) or max(1, len(c.text) // 4)


def make_batches(chunks, budget: int = BATCH_TOKENS) -> list[list]:
    out, cur, used = [], [], 0
    for c in chunks:
        t = tok(c)
        if cur and used + t > budget:
            out.append(cur)
            cur, used = [], 0
        cur.append(c)
        used += t
    if cur:
        out.append(cur)
    return out


def norm_key(term: str) -> str:
    t = re.sub(r"[\s\-–—_'’]+", "", term.lower())
    t = re.sub(r"[^\w]", "", t)
    for suf in ("ies", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            return t[: -len(suf)] + ("y" if suf == "ies" else "")
    return t


def is_noise(term: str) -> str | None:
    t = term.strip()
    words = re.findall(r"[\w'’-]+", t)
    if not words or len(t) < 3:
        return "too short"
    low = [w.lower() for w in words]
    if re.search(r"[a-zа-яіїєґ][A-ZА-ЯІЇЄҐ]", t):
        return "OCR artifact (glued words)"
    if re.search(r"[A-Z]{3,}[a-z]{2,}", t):
        return "OCR artifact (glued words)"
    if any(ch.isdigit() for ch in t):
        return "contains digits"
    if all(w in COLORS or w in NUMBERS for w in low):
        return "colour/number"
    if all(w in COMMON or w in COLORS or w in NUMBERS for w in low):
        return "common word"
    if HEADING_JUNK.match(t):
        return "section heading"
    return None


def _schemas():
    from pydantic import BaseModel, Field

    class GTerm(BaseModel):
        term: str
        translation_uk: str | None = None
        definition_uk: str
        document_id: str | None = None
        page: int | None = None
        quote: str | None = None

    class GResult(BaseModel):
        terms: list[GTerm] = Field(default_factory=list)

    class PItem(BaseModel):
        i: int
        status: str                      # ok | fix | drop
        translation_uk: str | None = None
        definition_uk: str | None = None

    class PResult(BaseModel):
        items: list[PItem] = Field(default_factory=list)

    return GTerm, GResult, PItem, PResult


def extract_prompt() -> str:
    from rulesapp.content.common import QUOTE_RULE, STYLE_RULE
    return (
        "You build a glossary of GAME TERMS for a board game rules assistant, using ONLY the rule excerpts from the user.\n"
        "Reply with ONE JSON object and nothing else, of this shape:\n"
        '{"terms": [{"term": string, "translation_uk": string|null, "definition_uk": string, "document_id": string, '
        '"page": integer, "quote": string}]}\n'
        "Rules:\n"
        f"1. List up to {MAX_TERMS_PER_BATCH} GAME-SPECIFIC terms that are DEFINED or INTRODUCED in these excerpts: names of "
        "components, actions, phases, states and rules that a new player must look up. Do NOT list general words (player, "
        "turn, card, draw, colours, numbers), names of individual card effects, or section headings. If the excerpts "
        "introduce no such term, return an empty list.\n"
        '2. "term": exactly as the rules write it, in the singular, normal capitalisation.\n'
        '3. "translation_uk": ONLY an ESTABLISHED Ukrainian equivalent used by Ukrainian players or the official edition; '
        "otherwise null. Never invent a translation.\n"
        '4. "definition_uk": 1-2 simple sentences in Ukrainian saying what the term is or means in this game.\n'
        "5. " + QUOTE_RULE + " The quote should be the sentence that defines or explains the term.\n"
        "6. " + STYLE_RULE.format(lang="Ukrainian"))


def proof_prompt() -> str:
    return (
        "You are a proofreader and fact checker for a Ukrainian glossary of board game terms.\n"
        "The user sends numbered entries: term, translation_uk, definition_uk and the rules quote the definition is based on.\n"
        "For EACH entry decide:\n"
        '- "ok": Ukrainian fields are correct and the definition is fully supported by the quote.\n'
        '- "fix": fix spelling/grammar/word choice of the Ukrainian fields, or remove anything in the definition that the quote '
        'does not say; give the corrected "definition_uk" and "translation_uk" (translation_uk null if it is not an '
        "established Ukrainian term or is wrong).\n"
        '- "drop": the definition contradicts or is not supported by the quote at all, or the term is not a game-specific term.\n'
        'Reply with ONE JSON object only: {"items": [{"i": int, "status": "ok"|"fix"|"drop", "translation_uk": string|null, '
        '"definition_uk": string}]}. For "ok" and "drop" give only i and status. Plain natural Ukrainian, short sentences.')


def build(system: str, user: str, completion: int):
    from ragrules.llm.router import estimate_tokens
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    return msgs, estimate_tokens(msgs) + completion


def gen(router, msgs, schema, op, completion):
    """generate_json with retries on transient transport errors (connection refused etc.)."""
    import time
    from rulesapp.content.common import generate_json
    last = None
    for k in range(5):
        try:
            return generate_json(router, "content", msgs, schema, op, max_completion=completion)
        except Exception as e:  # noqa: BLE001
            last = e
            if "429" in str(e) or "quota" in str(e).lower():
                raise
            time.sleep(3 * (k + 1))
    raise last


class Meter:
    def __init__(self):
        self.p = self.c = self.n = 0
        self.models: dict[str, int] = {}
        self.errors: list[str] = []

    def add(self, g):
        self.p += g.prompt_tokens
        self.c += g.completion_tokens
        self.n += 1
        self.models[g.model] = self.models.get(g.model, 0) + 1


# ------------------------------------------------------------------------------------------------ stages
def extract(router, batch, GResult, meter: Meter, dry: bool, depth: int = 0) -> list[dict]:
    from rulesapp.content.common import MAX_REQUEST_TOKENS, generate_json, verify_quote
    from rulesapp.qa.generation import format_fragment
    body = "Rule excerpts:\n\n" + "\n\n".join(format_fragment(c) for c in batch) + "\n\nList the game terms now."
    msgs, total = build(extract_prompt(), body, EXTRACT_COMPLETION)
    if total > MAX_REQUEST_TOKENS and len(batch) > 1:
        h = len(batch) // 2
        return extract(router, batch[:h], GResult, meter, dry, depth + 1) + extract(router, batch[h:], GResult, meter, dry, depth + 1)
    if dry:
        meter.n += 1
        meter.p += total - EXTRACT_COMPLETION
        return []
    try:
        g = gen(router, msgs, GResult, OPERATION, EXTRACT_COMPLETION)
    except Exception as e:  # noqa: BLE001
        meter.errors.append(f"extract: {type(e).__name__}: {str(e)[:200]}")
        return []
    meter.add(g)
    out = []
    for t in g.obj.terms:
        rec = {"term": t.term.strip(), "translation_uk": (t.translation_uk or "").strip() or None,
               "definition_uk": t.definition_uk.strip(), "document_id": t.document_id, "page": t.page, "quote": t.quote}
        v = verify_quote(t.quote, t.document_id, t.page, batch)
        if v:
            rec.update(quote=v[0], document_id=v[1], page=v[2])
            rec["verified"] = True
        else:
            rec["verified"] = False
        out.append(rec)
    return out


def merge(terms: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for t in terms:
        k = norm_key(t["term"])
        if k not in seen:
            seen[k] = t
        else:
            cur = seen[k]
            if not cur.get("translation_uk") and t.get("translation_uk"):
                cur["translation_uk"] = t["translation_uk"]
            if len(t["definition_uk"]) > len(cur["definition_uk"]) * 1.3 and False:
                cur["definition_uk"] = t["definition_uk"]
    return list(seen.values())


def proofread(router, terms: list[dict], PResult, meter: Meter, dry: bool) -> tuple[list[dict], dict]:
    from rulesapp.content.common import generate_json
    stats = {"ok": 0, "fix": 0, "drop": 0, "unreviewed": 0, "requests": 0}
    kept = []
    for s in range(0, len(terms), PROOF_BATCH):
        part = terms[s:s + PROOF_BATCH]
        stats["requests"] += 1
        lines = [f'{i}. term: {t["term"]} | translation_uk: {t.get("translation_uk")} | definition_uk: {t["definition_uk"]} '
                 f'| quote: {t["quote"]}' for i, t in enumerate(part)]
        msgs, total = build(proof_prompt(), "\n".join(lines) + "\n\nCheck all entries now.", PROOF_COMPLETION)
        if dry:
            meter.n += 1
            meter.p += total - PROOF_COMPLETION
            kept += part
            continue
        verdict: dict[int, object] = {}
        try:
            g = gen(router, msgs, PResult, OPERATION + "_proof", PROOF_COMPLETION)
            meter.add(g)
            verdict = {it.i: it for it in g.obj.items}
        except Exception as e:  # noqa: BLE001
            meter.errors.append(f"proof: {type(e).__name__}: {str(e)[:200]}")
        for i, t in enumerate(part):
            it = verdict.get(i)
            st = (it.status.strip().lower() if it else "unreviewed")
            if st not in ("ok", "fix", "drop"):
                st = "unreviewed"
            stats[st] += 1
            if st == "drop":
                t["dropped_by"] = "proofreader"
                continue
            if st == "fix" and it is not None:
                if it.definition_uk and it.definition_uk.strip():
                    t["definition_uk"] = it.definition_uk.strip()
                t["translation_uk"] = (it.translation_uk or "").strip() or None
            t["proof"] = st
            kept.append(t)
    return kept, stats


# ------------------------------------------------------------------------------------------------ per game
def process_game(db, router, game, dry: bool) -> dict:
    from sqlalchemy import select
    from rulesapp import models as m
    _, GResult, _, PResult = _schemas()
    docs = [gd.document_id for gd in db.scalars(select(m.GameDocument).where(m.GameDocument.game_id == game.id))]
    docs.sort(key=lambda d: (d != game.base_document_id, d))
    order = {d: i for i, d in enumerate(docs)}
    rows = list(db.scalars(select(m.Chunk).where(m.Chunk.document_id.in_(docs), m.Chunk.method == METHOD)))
    rows.sort(key=lambda c: (order[c.document_id], min(c.pages or [0]), c.id))
    batches = make_batches(rows)
    meter = Meter()
    raw: list[dict] = []
    for b in batches:
        raw += extract(router, b, GResult, meter, dry)
    r = {"game_id": game.id, "title": game.title, "n_chunks": len(rows), "n_batches": len(batches),
         "extracted": len(raw)}
    unver = [t for t in raw if not t["verified"]]
    ver = [t for t in raw if t["verified"]]
    r["quote_failed"] = unver
    merged = merge(ver)
    r["after_quote_check"] = len(ver)
    r["after_merge"] = len(merged)
    proofed, pst = proofread(router, merged, PResult, meter, dry)
    r["proofread"] = pst
    r["after_proofread"] = len(proofed)
    accepted, noise = [], []
    for t in proofed:
        why = is_noise(t["term"])
        if why:
            noise.append({**t, "reason": why})
        else:
            accepted.append(t)
    r["noise_removed"] = noise
    r["accepted"] = accepted
    r["dropped_by_proofreader"] = len(merged) - len(proofed)
    r["tokens"] = {"requests": meter.n, "prompt": meter.p, "completion": meter.c, "models": meter.models}
    r["errors"] = meter.errors
    return r


# ------------------------------------------------------------------------------------------------ report
def cell(s) -> str:
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def render(results: list[dict], run_dir: str) -> str:
    rng = random.Random(SEED)
    L = ["# Glossary experiment v2 (outside the product)", "",
         f"Run: `{run_dir}`. Criteria: `experiments/glossary.yaml`. Pipeline: batches of ~{BATCH_TOKENS} tokens over all chunks "
         "-> extraction (role content) -> quote check (>= 80%) -> merge/dedup -> proofreading pass (ok/fix/drop) -> noise filter. "
         "Quality is NOT assessed here; a verifier rates the sample.", "",
         "| game | chunks | batches | extracted | quote ok | after merge | after proofreading (dropped) | accepted (final) | "
         "noise removed | requests | tokens prompt+completion |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    tp = tc = 0
    for r in results:
        t = r["tokens"]
        tp += t["prompt"]
        tc += t["completion"]
        L.append(f"| {r['title']} | {r['n_chunks']} | {r['n_batches']} | {r['extracted']} | {r['after_quote_check']} | "
                 f"{r['after_merge']} | {r['after_proofread']} ({r['dropped_by_proofreader']}) | {len(r['accepted'])} | "
                 f"{len(r['noise_removed'])} | {t['requests']} | {t['prompt']}+{t['completion']} |")
    L += ["", f"Total tokens: prompt {tp}, completion {tc}, sum {tp + tc} (target <= 250000)."]
    for r in results:
        p = r["proofread"]
        L += ["", f"## {r['title']}", "",
              f"Proofreading verdicts: ok {p['ok']}, fix {p['fix']}, drop {p['drop']}, unreviewed {p['unreviewed']} "
              f"({p['requests']} requests). Models: {r['tokens']['models']}. Errors: {r['errors'] or 'none'}.", "",
              "### Accepted terms (full list)", "",
              "| term | translation_uk | definition_uk | page | proof | quote |", "|---|---|---|---|---|---|"]
        for t in sorted(r["accepted"], key=lambda x: x["term"].lower()):
            L.append(f"| {cell(t['term'])} | {cell(t['translation_uk'])} | {cell(t['definition_uk'])} | {t['page']} | "
                     f"{t.get('proof', '')} | {cell(t['quote'])} |")
        sample = rng.sample(r["accepted"], min(N_SAMPLE, len(r["accepted"])))
        L += ["", f"### Verifier sample ({N_SAMPLE} random accepted terms)", "",
              "| term | definition_uk | page | quote | correct+useful? | generic word? | language error? |",
              "|---|---|---|---|---|---|---|"]
        for t in sample:
            L.append(f"| {cell(t['term'])} | {cell(t['definition_uk'])} | {t['page']} | {cell(t['quote'])} | | | |")
        if r["noise_removed"]:
            L += ["", "### Removed by noise filter", "", "| term | reason |", "|---|---|"]
            L += [f"| {cell(t['term'])} | {t['reason']} |" for t in r["noise_removed"]]
        if r["quote_failed"]:
            L += ["", "### Rejected: quote not verified", "", "; ".join(cell(t["term"]) for t in r["quote_failed"])]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--games", nargs="*", default=GAMES)
    a = ap.parse_args()
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from ragrules import runmeta

    router = None if a.dry_run else make_router()
    day = dt.date.today().isoformat()
    run_dir = ROOT / "runs" / f"{day}_glossary_v2"
    results = []
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        for title in a.games:
            game = db.scalar(select(m.Game).where(m.Game.title == title))
            if game is None:
                print(f"game not found: {title}", flush=True)
                continue
            r = process_game(db, router, game, a.dry_run)
            results.append(r)
            print(f"{r['title']}: chunks={r['n_chunks']} batches={r['n_batches']} extracted={r['extracted']} "
                  f"quote_ok={r['after_quote_check']} merged={r['after_merge']} proofed={r['after_proofread']} "
                  f"final={len(r['accepted'])} tokens={r['tokens']['prompt']}+{r['tokens']['completion']} "
                  f"errors={len(r['errors'])}", flush=True)
            if not a.dry_run:
                run_dir.mkdir(parents=True, exist_ok=True)
                (run_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.dry_run:
        return 0
    runmeta.write_config(run_dir, {"experiment": "glossary", "iteration": 1, "prompt_version": PROMPT_VERSION,
                                   "role": "content", "games": a.games, "batch_tokens": BATCH_TOKENS,
                                   "max_terms_per_batch": MAX_TERMS_PER_BATCH, "proof_batch": PROOF_BATCH,
                                   "quote_threshold": 0.8, "sample_seed": SEED, "chunk_method": METHOD})
    md = render(results, f"runs/{day}_glossary_v2/")
    (run_dir / "summary.md").write_text(md, encoding="utf-8")
    (ROOT / "reports" / "system" / "glossary_v2.md").write_text(md, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

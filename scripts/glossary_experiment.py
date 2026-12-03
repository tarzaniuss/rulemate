"""EXPERIMENT (outside the product): can we build a verified glossary of game terms from the indexed rule chunks?

Per game: (1) candidates without LLM (capitalised mid-sentence phrases, quoted/bold, headings, "X is/means ...",
frequent bigrams), top ~60; (2) up to 2 router calls (role content, shared JSON mechanism with one retry, <= 6000 tokens
each, context ~3500 tokens of fragments where candidates occur); (3) verify_quote >= 80% -> accepted, else rejected with
a reason. Output: runs/<date>_glossary_experiment/{config.yaml,results.json,summary.md} + reports/system/glossary_experiment.md

  python scripts/glossary_experiment.py --dry-run     # candidates + prompt sizes, no LLM
  python scripts/glossary_experiment.py               # real models (~10k tokens per game)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))

GAMES = ["Catan", "Dominion", "Pandemic", "Carcassonne", "Wingspan", "Scythe", "The Witcher: Old World",
         "Rules UNO Colors Rule Mattel"]
METHOD = "structural"
N_CANDIDATES = 60
N_REQUESTS = 2
CONTEXT_BUDGET = 3500
MAX_TERMS_PER_REQUEST = 12
LANG = "uk"
PROMPT_VERSION = "glossary-exp-v1"
OPERATION = "glossary_experiment"
N_SAMPLE = 10
SEED = 20261010

STOP = set("""a an the and or but if when while then than that this these those there here it its is are was were be been
being to of in on at by for from with without into onto as not no nor so each every any all some other another one two
three four five six seven eight nine ten first second third next last more most less least also only just may must can
cannot should would could will shall you your yours he she they them their his her we our i me my who whom whose which
what where why how after before during until once again both either neither such same own do does did done have has had
note example examples page pages see figure step steps then however otherwise instead because since though although
player players turn turns game games card cards round rounds point points number numbers""".split())
GENERIC = set("""player players turn turns game games card cards round rounds point points piece pieces token tokens board
rule rules setup play action actions""".split())

WORD = r"[A-Z][\w'’-]*"
CAP_RUN = re.compile(rf"\b{WORD}(?:\s+(?:of|the|de|du|and|in|to)\s+{WORD}|\s+{WORD}){{0,3}}")
QUOTED = re.compile(r"[\"“«]([^\"”»\n]{3,40})[\"”»]")
BOLD = re.compile(r"\*\*([^*\n]{3,40})\*\*")
DEF_EN = re.compile(rf"(\b{WORD}(?:\s+{WORD}){{0,3}}|[\"“][^\"”]{{3,40}}[\"”])\s+(?:is|are|means|refers to|is called|are called)\b")
DEF_UK = re.compile(r"([A-ZА-ЯІЇЄҐ][\w'’-]*(?:\s+[A-ZА-ЯІЇЄҐ][\w'’-]*){0,3})\s+[—–-]\s+(?:це|означає)\b")
SENT_SPLIT = re.compile(r"(?<=[.!?:;])\s+|\n+")
TOKEN = re.compile(r"[A-Za-zА-Яа-яІіЇїЄєҐґ][\w'’-]*")


# ------------------------------------------------------------------------------------------------ candidates
def _clean(p: str) -> str:
    p = p.strip(" \t.,;:()[]\"“”«»*-–—'’")
    return re.sub(r"\s+", " ", p)


def _ok_phrase(p: str) -> bool:
    ws = [w.lower() for w in TOKEN.findall(p)]
    if not ws or len(p) < 3 or len(p) > 40:
        return False
    if all(w in STOP or w in GENERIC for w in ws):
        return False
    if ws[0] in STOP and len(ws) == 1:
        return False
    return not any(ch.isdigit() for ch in p)


def extract_candidates(chunks, top: int = N_CANDIDATES) -> list[dict]:
    """chunks: objects with .text and .section_path. Returns [{term, score, signals, count}] best first."""
    sig: dict[str, set] = defaultdict(set)
    count: Counter = Counter()
    forms: dict[str, Counter] = defaultdict(Counter)
    bigr: Counter = Counter()
    bigr_form: dict[str, str] = {}

    def add(phrase: str, signal: str) -> None:
        p = _clean(phrase)
        if not _ok_phrase(p):
            return
        k = p.lower()
        sig[k].add(signal)
        forms[k][p] += 1

    for c in chunks:
        text = c.text or ""
        for part in re.split(r"[>/|]", c.section_path or ""):
            add(part, "heading")
        for m in QUOTED.finditer(text):
            add(m.group(1), "quoted")
        for m in BOLD.finditer(text):
            add(m.group(1), "bold")
        for rx in (DEF_EN, DEF_UK):
            for m in rx.finditer(text):
                add(m.group(1), "definition")
        for sent in SENT_SPLIT.split(text):
            ws = list(TOKEN.finditer(sent))
            for m in CAP_RUN.finditer(sent):
                if m.start() == (ws[0].start() if ws else 0):    # sentence-initial word: capitalisation is no signal
                    first = m.group(0).split()
                    if len(first) < 2:
                        continue
                    add(" ".join(first), "caps2")
                    continue
                add(m.group(0), "caps")
            low = [w.group(0).lower() for w in ws]
            for a, b in zip(low, low[1:]):
                if a in STOP or b in STOP or a in GENERIC and b in GENERIC or len(a) < 3 or len(b) < 3:
                    continue
                bigr[f"{a} {b}"] += 1
    full = "\n".join((c.text or "") for c in chunks)
    low_full = full.lower()
    cands: dict[str, dict] = {}
    for k, ss in sig.items():
        n = len(re.findall(rf"(?<!\w){re.escape(k)}(?!\w)", low_full))
        strong = ss & {"heading", "quoted", "bold", "definition"}
        if n < 2 and not strong:
            continue
        sc = math.log2(1 + n) * 2 + 4 * ("definition" in ss) + 3 * ("heading" in ss) + 2 * bool(ss & {"quoted", "bold"}) \
            + 1.5 * ("caps" in ss) + 0.5 * (" " in k)
        cands[k] = {"term": forms[k].most_common(1)[0][0], "score": round(sc, 2), "signals": sorted(ss), "count": n}
    nb = 0
    for k, n in bigr.most_common():
        if n < 4 or nb >= 15:
            break
        if k in cands or any(k in x or x in k for x in cands):
            continue
        cands[k] = {"term": k, "score": round(math.log2(1 + n) * 1.2, 2), "signals": ["bigram"], "count": n}
        nb += 1
    ranked = sorted(cands.values(), key=lambda d: (-d["score"], d["term"].lower()))
    return ranked[:top]


# ------------------------------------------------------------------------------------------------ prompt
class LLMTerm:
    pass


def _make_schema():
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

    return GTerm, GResult


def system_prompt() -> str:
    from rulesapp.content.common import QUOTE_RULE, STYLE_RULE
    return (
        "You build a glossary of GAME TERMS for a board game rules assistant, using ONLY the rule excerpts from the user.\n"
        "Reply with ONE JSON object and nothing else, of this shape:\n"
        '{{"terms": [{{"term": string, "translation_uk": string|null, "definition_uk": string, "document_id": string, '
        '"page": integer, "quote": string}}]}}\n'
        "Rules:\n"
        "1. From the candidate list pick at most {n} candidates that are REAL game-specific terms: named game concepts, "
        "components, actions, phases, card/region/faction names whose meaning a new player must look up. SKIP general words "
        "and phrases (player, turn, card, draw, the, ordinary description) and anything the excerpts do not explain.\n"
        '2. "term" is written exactly as the rules write it.\n'
        '3. "translation_uk": the established Ukrainian equivalent ONLY if one exists in the official Ukrainian edition or '
        "common usage; otherwise null. Never invent a translation.\n"
        '4. "definition_uk": 1-2 simple sentences in Ukrainian saying what the term is or means in this game.\n'
        "5. " + QUOTE_RULE + " The quote should be the sentence that explains the term.\n"
        "6. " + STYLE_RULE.format(lang="Ukrainian")
    ).replace("{{", "{").replace("}}", "}").replace("{n}", str(MAX_TERMS_PER_REQUEST))


def pick_context(cands: list[dict], chunks, budget: int = CONTEXT_BUDGET) -> list:
    """Greedy: fragments covering most still-uncovered candidates (each <= 1/2 of the budget), whole fragments only."""
    tok = lambda c: int(c.tokens or 0) or max(1, len(c.text) // 4)  # noqa: E731
    pats = [re.compile(rf"(?<!\w){re.escape(c['term'])}(?!\w)", re.I) for c in cands]
    has = {c.id: {i for i, p in enumerate(pats) if p.search(c.text or "")} for c in chunks}
    uncovered = set(range(len(cands)))
    chosen, used = [], 0
    pool = [c for c in chunks if has[c.id] and tok(c) <= budget // 2]
    while pool and uncovered:
        best = max(pool, key=lambda c: (len(has[c.id] & uncovered) / tok(c) ** 0.5, -tok(c)))
        gain = has[best.id] & uncovered
        pool.remove(best)
        if not gain or used + tok(best) > budget:
            continue
        chosen.append(best)
        used += tok(best)
        uncovered -= gain
    return chosen


def build_messages(cands: list[dict], ctx: list, max_completion: int):
    from ragrules.llm.router import estimate_tokens
    from rulesapp.content.common import MAX_REQUEST_TOKENS
    from rulesapp.qa.generation import format_fragment
    used = list(ctx)
    cl = "; ".join(c["term"] for c in cands)
    while True:
        body = "Rule excerpts:\n\n" + "\n\n".join(format_fragment(c) for c in used)
        msgs = [{"role": "system", "content": system_prompt()},
                {"role": "user", "content": f"{body}\n\nCandidates: {cl}\n\nBuild the glossary now."}]
        if estimate_tokens(msgs) + max_completion <= MAX_REQUEST_TOKENS or not used:
            return msgs, used
        used.pop()


# ------------------------------------------------------------------------------------------------ per game
def process_game(db, router, game, dry: bool) -> dict:
    from sqlalchemy import select
    from rulesapp import models as m
    from rulesapp.content.common import GUARD_COMPLETION, ContentGenerationError, generate_json, verify_quote
    from ragrules.llm.router import estimate_tokens

    docs = [gd.document_id for gd in db.scalars(select(m.GameDocument).where(m.GameDocument.game_id == game.id))]
    docs.sort(key=lambda d: (d != game.base_document_id, d))
    rows = list(db.scalars(select(m.Chunk).where(m.Chunk.document_id.in_(docs), m.Chunk.method == METHOD)))
    order = {d: i for i, d in enumerate(docs)}
    rows.sort(key=lambda c: (order[c.document_id], min(c.pages or [0]), c.id))
    cands = extract_candidates(rows)
    out = {"game_id": game.id, "title": game.title, "n_chunks": len(rows), "n_candidates": len(cands),
           "candidates": [c["term"] for c in cands], "requests": [], "selected": 0, "accepted": [], "rejected": []}
    _, GResult = _make_schema()
    seen: set[str] = set()
    for r in range(N_REQUESTS):
        part = cands[r::N_REQUESTS]
        ctx = pick_context(part, rows)
        msgs, used = build_messages(part, ctx, GUARD_COMPLETION)
        info = {"n_candidates": len(part), "n_fragments": len(used), "request_tokens": estimate_tokens(msgs)}
        if dry:
            out["requests"].append(info)
            continue
        try:
            g = generate_json(router, "content", msgs, GResult, OPERATION)
        except (ContentGenerationError, Exception) as e:  # noqa: BLE001
            info["error"] = f"{type(e).__name__}: {str(e)[:300]}"
            out["requests"].append(info)
            if "429" in info["error"] or "rate" in info["error"].lower() or "quota" in info["error"].lower():
                out["stopped_on_limit"] = True
                break
            continue
        info.update(model=g.model, provider=g.provider, fallback=g.fallback_used, retried=g.retried,
                    prompt_tokens=g.prompt_tokens, completion_tokens=g.completion_tokens)
        out["requests"].append(info)
        for t in g.obj.terms:
            key = t.term.strip().lower()
            if key in seen:
                continue
            seen.add(key)
            out["selected"] += 1
            v = verify_quote(t.quote, t.document_id, t.page, used)
            rec = {"term": t.term.strip(), "translation_uk": t.translation_uk, "definition_uk": t.definition_uk.strip(),
                   "document_id": t.document_id, "page": t.page, "quote": t.quote}
            if v:
                rec.update(quote=v[0], document_id=v[1], page=v[2])
                out["accepted"].append(rec)
            else:
                rec["reason"] = "no quote" if not t.quote else "quote not verified (<80% of words in the fragments)"
                out["rejected"].append(rec)
    return out


# ------------------------------------------------------------------------------------------------ reports
def md_cell(s) -> str:
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def render(results: list[dict], run_dir: str) -> str:
    rng = random.Random(SEED)
    L = ["# Glossary experiment (outside the product)", "",
         f"Run: `{run_dir}`. Per game: candidates without LLM (top {N_CANDIDATES}) -> {N_REQUESTS} requests (role content) "
         "-> verbatim-quote check (>= 80% of quote words, `verify_quote`). Numbers below come from `results.json`.", "",
         "| game | chunks | candidates | selected by model | accepted | rejected (no verified quote) |",
         "|---|---|---|---|---|---|"]
    for r in results:
        L.append(f"| {r['title']} | {r['n_chunks']} | {r['n_candidates']} | {r['selected']} | {len(r['accepted'])} "
                 f"| {len(r['rejected'])} |")
    tot = lambda k: sum(len(r[k]) for r in results)  # noqa: E731
    L += ["", f"Total: accepted {tot('accepted')}, rejected {tot('rejected')}, selected {sum(r['selected'] for r in results)}."]
    for r in results:
        L += ["", f"## {r['title']}", "",
              f"Candidates {r['n_candidates']}; selected {r['selected']}; accepted {len(r['accepted'])}; "
              f"rejected {len(r['rejected'])}."]
        for i, q in enumerate(r["requests"]):
            L.append(f"- request {i + 1}: " + ", ".join(f"{k}={v}" for k, v in q.items()))
        if r["accepted"]:
            L += ["", "### Accepted terms (full list)", "", "| term | translation_uk | definition_uk | page | quote |",
                  "|---|---|---|---|---|"]
            for t in r["accepted"]:
                L.append(f"| {md_cell(t['term'])} | {md_cell(t['translation_uk'])} | {md_cell(t['definition_uk'])} "
                         f"| {t['page']} | {md_cell(t['quote'])} |")
            sample = rng.sample(r["accepted"], min(N_SAMPLE, len(r["accepted"])))
            L += ["", "### Manual check sample (10 random accepted terms)", "",
                  "| term | definition_uk | page | quote | правильно? (заповнить перевіряючий) |", "|---|---|---|---|---|"]
            for t in sample:
                L.append(f"| {md_cell(t['term'])} | {md_cell(t['definition_uk'])} | {t['page']} | {md_cell(t['quote'])} | |")
        if r["rejected"]:
            L += ["", "### Rejected", "", "| term | reason |", "|---|---|"]
            L += [f"| {md_cell(t['term'])} | {t['reason']} |" for t in r["rejected"]]
        L += ["", "<details><summary>Candidates</summary>", "", "; ".join(r["candidates"]), "", "</details>"]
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
    run_dir = ROOT / "runs" / f"{day}_glossary_experiment"
    results = []
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        for title in a.games:
            game = db.scalar(select(m.Game).where(m.Game.title == title))
            if game is None:
                print(f"game not found: {title}", flush=True)
                continue
            r = process_game(db, router, game, a.dry_run)
            results.append(r)
            print(f"{r['title']}: candidates={r['n_candidates']} selected={r['selected']} accepted={len(r['accepted'])} "
                  f"rejected={len(r['rejected'])} requests={r['requests']}", flush=True)
            if r.get("stopped_on_limit"):
                print("STOPPED: provider limit hit", flush=True)
                break
    if a.dry_run:
        return 0
    runmeta.write_config(run_dir, {"experiment": "glossary", "prompt_version": PROMPT_VERSION, "role": "content",
                                   "games": a.games, "n_candidates": N_CANDIDATES, "n_requests_per_game": N_REQUESTS,
                                   "context_budget": CONTEXT_BUDGET, "max_terms_per_request": MAX_TERMS_PER_REQUEST,
                                   "quote_threshold": 0.8, "sample_seed": SEED, "chunk_method": METHOD})
    (run_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    md = render(results, f"runs/{day}_glossary_experiment/")
    (run_dir / "summary.md").write_text(md, encoding="utf-8")
    (ROOT / "reports" / "system" / "glossary_experiment.md").write_text(md, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

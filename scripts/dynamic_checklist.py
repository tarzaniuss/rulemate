"""EXPERIMENT (outside the product): dynamic setup checklist (options + conditional steps).
Criteria: experiments/dynamic_checklist.yaml (fixed before the run).
  python scripts/dynamic_checklist.py --dry-run | --games Catan | (all games)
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
for p in ("src", "app/backend", "scripts"):
    sys.path.insert(0, str(ROOT / p))

import glossary_v3 as v3  # noqa: E402  (locate_page, gj, Meter via v2)
import glossary_v2 as v2  # noqa: E402

GAMES = ["Catan", "Dominion", "Pandemic", "Carcassonne", "Wingspan", "Scythe", "Rules UNO Colors Rule Mattel"]
LABEL = {"Rules UNO Colors Rule Mattel": "UNO Colors"}
WRITER = "gemini-3.5-flash-lite"
COMPLETION = 2800
CONTEXT_BUDGET = 2600
SECTION_BUDGET = 1800
PER_QUERY_BUDGET = 700
TOKEN_CAP = 150000
SEED = 20261012
N_SAMPLE = 10
PROMPT_VERSION = "dynamic-checklist-v2"
OPERATION = "dynamic_checklist"
QUERIES = ["setup", "preparation", "components", "starting resources", "variants", "difficulty level", "solo game",
           "before the game begins", "setup for number of players", "who goes first"]
SECTION_RE = r"set.?up|prepar|component|contents|before (the )?game|starting|variant|difficult|solo|scenario|mode"
KINDS = {"players", "mode", "difficulty", "variant", "scenario", "other"}


def system_prompt() -> str:
    from rulesapp.content.common import QUOTE_RULE, STYLE_RULE
    return (
        "You build a DYNAMIC pre-game SETUP CHECKLIST for a board game rules assistant, using ONLY the rule excerpts from the "
        "user. No outside knowledge, no inventions.\n"
        "Reply with ONE JSON object and nothing else:\n"
        '{"options": [{"id": string, "label_uk": string, "kind": "players"|"mode"|"difficulty"|"variant"|"scenario"|"other", '
        '"values": [{"id": string, "label_uk": string}], "document_id": string, "page": integer, "quote": string}], '
        '"steps": [{"text_uk": string, "document_id": string, "page": integer, "quote": string, '
        '"applies_when": null | {"<option id>": "<value id>"}}]}\n'
        "Rules:\n"
        "1. OPTIONS are ONLY parameters that the players choose or that are fixed before the game and for which the SETUP "
        "in the excerpts really DIFFERS (e.g. number of players, a named mode, difficulty level, a named variant or scenario). "
        "Every option needs a verbatim quote showing that the setup differs by it. Do NOT invent options and do NOT list "
        "parameters that do not change the setup (for example, game length, or rules that apply only during play). If "
        'setup does not depend on any parameter, return "options": [].\n'
        '2. "id" values: short lowercase latin slugs. "values": at least 2 REAL, separate cases taken from the setup text '
        '(e.g. 2, 3, 4 players when the setup text gives different numbers for them). The ends of a range are NOT values: '
        '"1-5 players" on a cover is not the options "1" and "5". Do not merge values that have different setup rules (3 and 4 '
        'players with different numbers of cards are separate values). An option MUST have at least one step with applies_when '
        'on it; otherwise do not return the option. The option quote is ONE line of the excerpt, never several lines glued together.\n'
        "3. STEPS: 8 to 16 steps in the logical order of setup (board/map, cards, pieces, decks, starting resources, who goes "
        "first). Each step is one short action. Include 'who goes first' if the excerpts say how it is decided.\n"
        '4. "applies_when": null for steps that are the same for everyone; otherwise an object {option id: value id} for steps '
        "that are done ONLY for that value (e.g. different amount of cards for 2 players). A step may depend only on an option "
        "from your list. If the excerpts give different numbers for different values, write a separate step for each value.\n"
        "5a. PREFER dependencies stated in the Setup/Preparation section over dependencies of other sections. Do NOT list as "
        "general steps actions about single kingdom cards or components that are used only if chosen (e.g. the special supply "
        "amount of one particular card); skip such a step unless it has applies_when on a real option that selects it.\n"
        "5b. If the excerpts show both a fixed beginners' setup and a variable/advanced setup (with its own set-up phase), make that "
        "ONE option (e.g. layout: beginner / variable) and give the steps of each setup only the matching applies_when. If the excerpts contain a separate Setup for a solo or "
        "automated-opponent mode (e.g. a document or section about playing against an automa/bot), you MUST make it a mode option (normal / solo) with the quote of that Setup; its steps (including who goes first) apply "
        "only to it, and the 'who goes first' step of the normal mode only to the normal mode.\n"
        "5c. For a value-dependent step quote ONE line of the excerpt that really states the dependency (e.g. the line that gives "
        "the numbers for several values); the same quote may be reused for steps of different values.\n"
        "5. Do not mix alternatives (variants/modes) into general steps: a step from a variant must have applies_when for "
        "that variant.\n"
        "6. " + QUOTE_RULE + " Each option and each step has its own quote.\n"
        "7. " + STYLE_RULE.format(lang="Ukrainian") + " Fields text_uk and label_uk are in Ukrainian.")


def _tok(c) -> int:
    return int(c.tokens or 0) or max(1, len(c.text) // 4)


def select_fragments(db, game, embed=None, rerank=None, qdrant=None):
    from sqlalchemy import select
    from rulesapp import models as m
    from rulesapp.qa import retrieval
    scope = retrieval.scope_for(db, game.id, [])
    ordered = sorted(scope, key=lambda d: (d != game.base_document_id, d))
    sec_re = re.compile(SECTION_RE, re.I)
    chosen, seen, used = [], set(), 0

    def add(c, budget) -> None:
        nonlocal used
        if c.id in seen or used + _tok(c) > budget:
            return
        seen.add(c.id)
        used += _tok(c)
        chosen.append(c)

    sec_used = 0
    for d in ordered:
        rows = [c for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == d, m.Chunk.method == retrieval.DEFAULT_METHOD))
                if c.pages and sec_re.search(c.section_path or "")]
        rows.sort(key=lambda c: (min(c.pages), c.id))
        for c in rows:
            if sec_used + _tok(c) > SECTION_BUDGET:
                continue
            sec_used += _tok(c)
            add(retrieval.RetrievedChunk(c.id, c.document_id, list(c.pages), c.section_path, c.text, None, _tok(c)), CONTEXT_BUDGET)
    per_query = [retrieval.retrieve(db, game.id, [], q, embed=embed, rerank=rerank, qdrant=qdrant,
                                    budget_tokens=PER_QUERY_BUDGET, scope=scope).chunks for q in QUERIES]
    for i in range(max((len(x) for x in per_query), default=0)):
        for lst in per_query:
            if i < len(lst):
                add(lst[i], CONTEXT_BUDGET)
    order = {d: i for i, d in enumerate(ordered)}
    chosen.sort(key=lambda c: (order.get(c.document_id, 99), min(c.pages or [0])))
    return chosen, scope


def build_messages(chunks):
    from ragrules.llm.router import estimate_tokens
    from rulesapp.qa.generation import format_fragment
    system = system_prompt()
    used = list(chunks)
    while True:
        body = "Rule excerpts:\n\n" + "\n\n".join(format_fragment(c) for c in used) + "\n\nWrite the dynamic setup checklist now."
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": body}]
        total = estimate_tokens(msgs) + COMPLETION
        if total <= 6000:
            return msgs, used, total
        # drop the last fragment of the document that has the most fragments (every document keeps coverage)
        from collections import Counter
        top = Counter(c.document_id for c in used).most_common(1)[0][0]
        used.pop(max(i for i, c in enumerate(used) if c.document_id == top))


def schemas():
    from pydantic import BaseModel, Field

    class Val(BaseModel):
        id: str
        label_uk: str = ""

    class Opt(BaseModel):
        id: str
        label_uk: str = ""
        kind: str = "other"
        values: list[Val] = Field(default_factory=list)
        document_id: str | None = None
        page: int | None = None
        quote: str | None = None

    class Step(BaseModel):
        text_uk: str
        document_id: str | None = None
        page: int | None = None
        quote: str | None = None
        applies_when: dict[str, str] | None = None

    class Res(BaseModel):
        options: list[Opt] = Field(default_factory=list)
        steps: list[Step] = Field(default_factory=list)

    return Res


def _n(t: str) -> str:
    from ragrules.textnorm import normalize
    return normalize(t.replace("�", ""))


def strict_page(quote, doc_id, reg, hint):
    """1-based PDF page whose normalized text CONTAINS the normalized quote (hint preferred, else lowest); None if absent."""
    q = _n(quote or "")
    if len(q.split()) < 4:
        return None
    hits = [n for n, txt in enumerate(v3.pdf_pages(doc_id, reg), 1) if q in _n(txt)]
    if not hits:
        return None
    return hint if hint in hits else hits[0]


def validate(raw, sent, reg):
    from rulesapp.content.common import verify_quote
    out = {"options": [], "steps": [], "dropped_options": [], "dropped_steps": [], "demoted_steps": []}

    def real_page(v, hint):
        p = v3.locate_page(v[0], v[1], reg, v[2])
        return p if p is not None else v[2], p is not None

    cand: dict[str, tuple] = {}
    for o in raw.options:
        v = verify_quote(o.quote, o.document_id, o.page, sent)
        vals = [x for x in o.values if x.id]
        if not v or len(vals) < 2:
            out["dropped_options"].append({**o.model_dump(), "reason": "no verified quote" if not v else "fewer than 2 values"})
            continue
        pg = strict_page(v[0], v[1], reg, o.page if o.page else v[2])
        if pg is None:
            out["dropped_options"].append({**o.model_dump(), "reason": "quote is not a contiguous fragment of a PDF page"})
            continue
        cand[o.id] = (o, v, pg, vals)
    steps = []
    for s in raw.steps:
        v = verify_quote(s.quote, s.document_id, s.page, sent)
        rec = {"text_uk": s.text_uk.strip(), "applies_when": s.applies_when or None}
        if not v or not rec["text_uk"]:
            out["dropped_steps"].append({**s.model_dump(), "reason": "no verified quote"})
            continue
        sp = strict_page(v[0], v[1], reg, s.page)
        if sp is not None:
            pg, fp, strict = sp, True, True
        else:
            strict = False
            pg, fp = real_page(v, s.page)
        if rec["applies_when"] and not strict and any(k in cand for k in rec["applies_when"]):
            out["dropped_steps"].append({**s.model_dump(), "reason": "conditional step: quote is not a contiguous fragment of a PDF page"})
            continue
        rec.update(document_id=v[1], page=pg, page_from_pdf=fp, quote=v[0], quote_contiguous=strict)
        steps.append(rec)
    bound: dict[str, set[str]] = {}
    for rec in steps:
        for k, val in (rec["applies_when"] or {}).items():
            bound.setdefault(k, set()).add(val)
    good_vals: dict[str, set[str]] = {}
    for oid, (o, v, pg, vals) in cand.items():
        if oid not in bound:
            out["dropped_options"].append({**o.model_dump(), "reason": "no step bound to the option"})
            continue
        kind = o.kind if o.kind in KINDS else "other"
        out["options"].append({"id": o.id, "label_uk": o.label_uk, "kind": kind, "values": [x.model_dump() for x in vals],
                               "document_id": v[1], "page": pg, "page_from_pdf": True, "quote": v[0]})
        good_vals[oid] = {x.id for x in vals}
    for rec in steps:
        aw = rec["applies_when"]
        if aw and not all(k in good_vals and val in good_vals[k] for k, val in aw.items()):
            rec["demoted_from"] = aw
            rec["applies_when"] = None
            out["demoted_steps"].append(rec["text_uk"])
        out["steps"].append(rec)
    return out


def applicable(step, combo):
    aw = step["applies_when"]
    return not aw or all(combo.get(k) == v for k, v in aw.items())


def renders(res):
    """Two different combos (first values vs. alternative values) and the steps that differ."""
    opts = res["options"]
    if not opts:
        return None
    a = {o["id"]: o["values"][0]["id"] for o in opts}
    b = {o["id"]: o["values"][-1]["id"] for o in opts}
    only_a = [s["text_uk"] for s in res["steps"] if applicable(s, a) and not applicable(s, b)]
    only_b = [s["text_uk"] for s in res["steps"] if applicable(s, b) and not applicable(s, a)]
    return {"combo_a": a, "combo_b": b, "n_a": sum(applicable(s, a) for s in res["steps"]),
            "n_b": sum(applicable(s, b) for s in res["steps"]), "only_a": only_a, "only_b": only_b}


def cell(s):
    return v2.cell(s)


def render_md(results, run_dir, dry=False):
    L = ["# Dynamic setup checklist experiment (outside the product)", "",
         f"Run: `{run_dir}`. Criteria: `experiments/dynamic_checklist.yaml` (fixed before the run). Prompt `{PROMPT_VERSION}`, "
         f"model `{WRITER}` via router (Groq exhausted, no fallback), one request per game (+1 JSON retry). Options and conditional steps: normalized quote must be a substring of the normalized text of the cited PDF page; other steps >= 80% "
         f"in a sent fragment; page = location of the quote in the PDF text layer. Quality is NOT assessed here.", "",
         "| game | fragments | request tokens (est.) | options returned / kept | steps returned / kept | demoted to general | "
         "steps conditional | tokens prompt+completion |", "|---|---|---|---|---|---|---|---|"]
    tp = tc = 0
    for r in results:
        t = r["tokens"]
        tp += t["prompt"]
        tc += t["completion"]
        L.append(f"| {r['title']} | {r['n_fragments']} | {r['request_tokens']} | {r.get('n_options_raw', '')} / {len(r.get('options', []))} | "
                 f"{r.get('n_steps_raw', '')} / {len(r.get('steps', []))} | {len(r.get('demoted_steps', []))} | "
                 f"{sum(1 for s in r.get('steps', []) if s['applies_when'])} | {t['prompt']}+{t['completion']} |")
    L += ["", f"Total tokens: prompt {tp}, completion {tc}, sum {tp + tc} (cap {TOKEN_CAP})."]
    if dry:
        return "\n".join(L) + "\n"
    rng = random.Random(SEED)
    for r in results:
        L += ["", f"## {r['title']}", "", f"Model: {r.get('model')}. Errors: {r.get('errors') or 'none'}.", "",
              "### Options (full)", ""]
        if r["options"]:
            L += ["| id | label_uk | kind | values | page | quote |", "|---|---|---|---|---|---|"]
            for o in r["options"]:
                L.append(f"| {o['id']} | {cell(o['label_uk'])} | {o['kind']} | {cell(', '.join(v['id'] + '=' + v['label_uk'] for v in o['values']))} "
                         f"| {o['page']} | {cell(o['quote'])} |")
        else:
            L.append("(none: `options: []`)")
        if r["dropped_options"]:
            L += ["", "Dropped options: " + "; ".join(f"{d['id']} ({d['reason']})" for d in r["dropped_options"])]
        L += ["", "### Steps (full)", "", "| # | text_uk | page | applies_when | quote |", "|---|---|---|---|---|"]
        for i, s in enumerate(r["steps"], 1):
            L.append(f"| {i} | {cell(s['text_uk'])} | {s['page']} | {cell(s['applies_when'] or '')}{' (demoted from ' + str(s['demoted_from']) + ')' if s.get('demoted_from') else ''} | {cell(s['quote'])} |")
        if r["dropped_steps"]:
            L += ["", f"Dropped steps (no verified quote): {len(r['dropped_steps'])}: " + "; ".join(cell(d['text_uk'])[:70] for d in r["dropped_steps"])]
        rd = r["render"]
        L += ["", "### Render for two combinations", ""]
        if rd:
            L += [f"A = {rd['combo_a']} ({rd['n_a']} steps); B = {rd['combo_b']} ({rd['n_b']} steps).", "",
                  "Only in A: " + (" / ".join(cell(x) for x in rd["only_a"]) or "-"), "",
                  "Only in B: " + (" / ".join(cell(x) for x in rd["only_b"]) or "-")]
        else:
            L.append("No options: one checklist for all.")
        pool = r["steps"]
        sample = rng.sample(pool, min(N_SAMPLE, len(pool)))
        L += ["", f"### Verifier table: sample of {N_SAMPLE} steps (seed {SEED})", "",
              "| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |",
              "|---|---|---|---|---|---|"]
        for s in sample:
            L.append(f"| {cell(s['text_uk'])} | {s['page']} | {cell(s['applies_when'] or '')} | {cell(s['quote'])} | | |")
        L += ["", "### Verifier table: ALL options", "", "| option id | label_uk | values | page | quote | real (setup differs)? |",
              "|---|---|---|---|---|---|"]
        for o in r["options"]:
            L.append(f"| {o['id']} | {cell(o['label_uk'])} | {cell(', '.join(v['id'] for v in o['values']))} | {o['page']} | {cell(o['quote'])} | |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--games", nargs="*", default=GAMES)
    ap.add_argument("--update", action="store_true", help="merge --games into today's results.json")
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
    router = None if a.dry_run else make_router()
    day = dt.date.today().isoformat()
    run_dir = ROOT / "runs" / f"{day}_dynamic_checklist_v2"
    Res = schemas()
    prev = {}
    rpath = run_dir / "results.json"
    if a.update and rpath.exists():
        prev = {r["game"]: r for r in json.loads(rpath.read_text(encoding="utf-8"))}
    spent = sum(r["tokens"]["prompt"] + r["tokens"]["completion"] for r in prev.values())
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        for name in a.games:
            game = db.scalar(select(m.Game).where(m.Game.title == name))
            if game is None:
                print("game not found:", name, flush=True)
                continue
            chunks, scope = select_fragments(db, game)
            msgs, used, total = build_messages(chunks)
            r = {"game": name, "title": LABEL.get(name, name), "n_fragments": len(used), "request_tokens": total,
                 "documents": scope, "options": [], "steps": [], "dropped_options": [], "dropped_steps": [],
                 "demoted_steps": [], "render": None, "errors": [], "tokens": {"prompt": 0, "completion": 0}}
            if a.dry_run:
                r["tokens"]["prompt"] = total - COMPLETION
                print(f"{r['title']}: fragments={len(used)}/{len(chunks)} docs={scope} request_est={total} (incl. completion {COMPLETION})", flush=True)
                prev[name] = r
                continue
            if spent >= TOKEN_CAP:
                print("token cap reached, stop", flush=True)
                break
            try:
                g = v3.gj(router, WRITER, msgs, Res, OPERATION, COMPLETION)
            except Exception as e:  # noqa: BLE001
                r["errors"].append(f"{type(e).__name__}: {str(e)[:300]}")
                print(f"{r['title']}: ERROR {r['errors'][-1]}", flush=True)
                prev[name] = r
                continue
            spent += g.prompt_tokens + g.completion_tokens
            r["model"], r["retried"] = g.model, g.retried
            r["tokens"] = {"prompt": g.prompt_tokens, "completion": g.completion_tokens}
            r["n_options_raw"], r["n_steps_raw"] = len(g.obj.options), len(g.obj.steps)
            r.update(validate(g.obj, used, reg))
            r["render"] = renders(r)
            print(f"{r['title']}: options {r['n_options_raw']}->{len(r['options'])} steps {r['n_steps_raw']}->{len(r['steps'])} "
                  f"demoted={len(r['demoted_steps'])} tokens={g.prompt_tokens}+{g.completion_tokens} total_spent={spent} "
                  f"retried={g.retried}", flush=True)
            prev[name] = r
            run_dir.mkdir(parents=True, exist_ok=True)
            rpath.write_text(json.dumps([prev[g_] for g_ in GAMES if g_ in prev], ensure_ascii=False, indent=1), encoding="utf-8")
    results = [prev[g_] for g_ in GAMES if g_ in prev]
    if a.dry_run:
        print(render_md(results, "dry-run", dry=True).split("\n\n", 1)[1][:0])
        print("dry-run total request tokens:", sum(r["request_tokens"] for r in results))
        return 0
    runmeta.write_config(run_dir, {"experiment": "dynamic_checklist_v2", "prompt_version": PROMPT_VERSION, "writer": WRITER,
                                   "games": GAMES, "completion": COMPLETION, "context_budget": CONTEXT_BUDGET,
                                   "quote_threshold": 0.8, "sample_seed": SEED, "n_sample": N_SAMPLE, "token_cap": TOKEN_CAP,
                                   "chunk_method": v2.METHOD})
    md = render_md(results, f"runs/{day}_dynamic_checklist_v2/")
    (run_dir / "summary.md").write_text(md, encoding="utf-8")
    (ROOT / "reports" / "system" / "dynamic_checklist_v2.md").write_text(md, encoding="utf-8")
    with (run_dir / "results.jsonl").open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Term notes check (experiments/term_notes.yaml): the same 16 cross-language questions with the current rule 10 (A,
originals in parentheses) and with term notes (B); code metrics + blind hand-check sheets.

  python scripts/system_term_notes_run.py run     -> runs/2026-11-30_term_notes/{results.jsonl,config.yaml}
                                                     + annotations/term_notes_{notes,pairs}.md (+ keys in the run folder)
  python scripts/system_term_notes_run.py score   -> summary.md (needs annotations/term_notes_labels.json)"""
from __future__ import annotations

import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

OUT = ROOT / "runs" / "2026-11-30_term_notes"
CFG = ROOT / "experiments" / "term_notes.yaml"
NOTES_SHEET = ROOT / "annotations" / "term_notes_notes.md"
PAIRS_SHEET = ROOT / "annotations" / "term_notes_pairs.md"
LABELS = ROOT / "annotations" / "term_notes_labels.json"
CYR, LAT = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]"), re.compile(r"[A-Za-z]")
WORD = re.compile(r"\w+(?:['’ʼ-]\w+)*")
PAREN = re.compile(r"\(([^()\n]{1,120})\)")


def questions() -> dict[str, list[str]]:
    import yaml
    return yaml.safe_load(CFG.read_text(encoding="utf-8"))["questions"]


def foreign(text: str, lang: str) -> list[str]:
    other = LAT if lang == "uk" else CYR
    return [w for w in WORD.findall(text or "") if other.search(w)]


def orig_parens(text: str, lang: str) -> int:
    other = LAT if lang == "uk" else CYR
    return sum(1 for m in PAREN.finditer(text or "") if other.search(m.group(1)))


def run(variants: tuple[str, ...] = ("A", "B")) -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from ragrules import runmeta
    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.config import get_settings
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.qa import generation, service
    qs = questions()
    OUT.mkdir(parents=True, exist_ok=True)
    runmeta.write_config(OUT, {"experiment": "term_notes", "config_file": str(CFG.relative_to(ROOT)), "mode": "system",
                               "prompt_version": generation.PROMPT_VERSION, "notes_version": generation.TERM_NOTES_VERSION,
                               "questions": sum(len(v) for v in qs.values())})
    router = make_router()
    st = get_settings()
    rows = []
    done = set()
    if (OUT / "results.jsonl").exists():                      # resume after a break
        rows = [json.loads(x) for x in (OUT / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        done = {(r["game"], r["question"], r["variant"]) for r in rows}
    with Session(get_engine()) as db:
        for slug, items in qs.items():
            g = db.scalars(select(m.Game).where(m.Game.slug == slug)).one()
            for q in items:
                for variant in variants:
                    if (slug, q, variant) in done:
                        continue
                    st.TERM_NOTES = variant == "B"
                    r = service.ask(db, router, g.id, S.AskRequest(question=q))
                    msg = db.get(m.Message, r.message_id)
                    aj = msg.answer_json or {}
                    rows.append({"game": slug, "question": q, "variant": variant, "lang": r.lang, "refusal": r.refusal,
                                 "answer": r.answer, "terms": aj.get("terms"), "term_notes": aj.get("term_notes") or [],
                                 "prompt_version": aj.get("prompt_version"), "model": r.model,
                                 "citations": [{"page": c.page, "quote": c.quote[:300]} for c in r.citations],
                                 "foreign": foreign(r.answer, r.lang), "orig_parens": orig_parens(r.answer, r.lang)})
                    with open(OUT / "results.jsonl", "a", encoding="utf-8") as f:
                        f.write(json.dumps(rows[-1], ensure_ascii=False) + "\n")
                    print(slug, variant, r.refusal, len(rows[-1]["foreign"]), len(rows[-1]["term_notes"]), q, flush=True)
    st.TERM_NOTES = False
    sheets([r for r in rows if r["variant"] in ("A", "B")])
    if "A2" in variants:
        noise_sheet(rows)


def sheets(rows: list[dict]) -> None:
    rnd = random.Random(5)
    notes = [(r, n) for r in rows if r["variant"] == "B" for n in r["term_notes"]]
    L, key = ["# Term notes: are they useful?", "",
              "Per note: anchor ok (the mark is on that term)? note useful / partial / useless for understanding the term.", ""], []
    for i, (r, n) in enumerate(notes, 1):
        ctx = r["answer"][max(0, n["start"] - 60):n["end"] + 60].replace("\n", " ")
        key.append({"item": i, "game": r["game"], "question": r["question"], "original": n["original"]})
        L += [f"## {i} ({r['game']})", f"**In the answer:** …{ctx}… → mark after «{r['answer'][n['start']:n['end']]}»",
              f"**Original:** {n['original']} · **translation:** {n['translation']}",
              f"**Rules sentence (p. {n.get('page')}):** {n.get('sentence')}", f"**Role:** {n.get('role')}", ""]
    NOTES_SHEET.write_text("\n".join(L), encoding="utf-8")
    (OUT / "notes_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    by = defaultdict(dict)
    for r in rows:
        by[(r["game"], r["question"])][r["variant"]] = r
    P, pkey = ["# Term notes: A vs B answers (shuffled sides)", "",
               "Per pair: same rule facts? (same / partial / different); which text reads cleaner? (X / Y / equal)", ""], []
    for i, ((g, q), v) in enumerate(sorted(by.items()), 1):
        if "A" not in v or "B" not in v:
            continue
        sides = ["A", "B"] if rnd.random() < 0.5 else ["B", "A"]
        pkey.append({"item": i, "game": g, "question": q, "X": sides[0], "Y": sides[1]})
        P += [f"## {i} ({g}) {q}", f"**X:** {v[sides[0]]['answer']}", "", f"**Y:** {v[sides[1]]['answer']}", ""]
    PAIRS_SHEET.write_text("\n".join(P), encoding="utf-8")
    (OUT / "pairs_key.json").write_text(json.dumps(pkey, ensure_ascii=False, indent=1), encoding="utf-8")


def noise_sheet(rows: list[dict]) -> None:
    """amendment_1: A vs A2 (the same prompt asked twice) -> run-to-run variation of the content."""
    rnd = random.Random(7)
    by = defaultdict(dict)
    for r in rows:
        by[(r["game"], r["question"])][r["variant"]] = r
    P, key = ["# Term notes, amendment 1: A vs A2 (same prompt twice, shuffled sides)", "",
              "Per pair: same rule facts? (same / partial / different)", ""], []
    for i, ((g, q), v) in enumerate(sorted(by.items()), 1):
        if "A" not in v or "A2" not in v:
            continue
        sides = ["A", "A2"] if rnd.random() < 0.5 else ["A2", "A"]
        key.append({"item": i, "game": g, "question": q, "X": sides[0], "Y": sides[1]})
        P += [f"## {i} ({g}) {q}", f"**X:** {v[sides[0]]['answer']}", "", f"**Y:** {v[sides[1]]['answer']}", ""]
    (ROOT / "annotations" / "term_notes_noise.md").write_text(chr(10).join(P), encoding="utf-8")
    (OUT / "noise_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")


def score() -> None:
    rows = [json.loads(x) for x in (OUT / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    L = ["# Term notes: results", "", "Protocol: experiments/term_notes.yaml. Run: runs/2026-11-30_term_notes.", "",
         "| variant | answers | refusals | with foreign words | foreign words / answer | original parentheses / answer | mean length |",
         "|---|---|---|---|---|---|---|"]
    for v in ("A", "B"):
        rs = [r for r in rows if r["variant"] == v]
        n = max(len(rs), 1)
        L.append(f"| {v} | {len(rs)} | {sum(r['refusal'] for r in rs)} | {sum(bool(r['foreign']) for r in rs)} | "
                 f"{sum(len(r['foreign']) for r in rs) / n:.2f} | {sum(r['orig_parens'] for r in rs) / n:.2f} | "
                 f"{sum(len(r['answer']) for r in rs) / n:.0f} |")
    b = [r for r in rows if r["variant"] == "B" and not r["refusal"]]
    nt = sum(len(r["terms"] or []) for r in b)
    nn = sum(len(r["term_notes"]) for r in b)
    L += ["", f"B: translated terms listed {nt}, notes (anchored) {nn} ({nn / max(nt, 1):.0%}); "
          f"with a rules sentence {sum(bool(n.get('sentence')) for r in b for n in r['term_notes'])}; "
          f"with a role {sum(bool(n.get('role')) for r in b for n in r['term_notes'])}; "
          f"answers with >= 1 note {sum(bool(r['term_notes']) for r in b)}/{len(b)}."]
    L += ["", "Foreign words left in B:", ""] + [f"- {r['game']}: {r['question']} -> {r['foreign']}" for r in b if r["foreign"]]
    if LABELS.exists():
        lab = json.loads(LABELS.read_text(encoding="utf-8"))
        nl, pl = lab.get("notes", {}), lab.get("pairs", {})
        cnt = defaultdict(int)
        for x in nl.values():
            cnt[x["useful"]] += 1
            cnt["anchor_bad"] += not x["anchor_ok"]
        pk = {str(p["item"]): p for p in json.loads((OUT / "pairs_key.json").read_text(encoding="utf-8"))}
        facts = defaultdict(int)
        cleaner = defaultdict(int)
        for i, x in pl.items():
            facts[x["facts"]] += 1
            c = x["cleaner"]
            cleaner["equal" if c == "equal" else pk[i][c]] += 1
        nz = defaultdict(int)
        for x in lab.get("noise", {}).values():
            nz[x["facts"]] += 1
        L += ["", "## Hand check (evaluator; annotations/term_notes_labels.json)", "",
              f"Notes ({len(nl)}): useful {cnt['useful']}, partial {cnt['partial']}, useless {cnt['useless']}; wrong anchor {cnt['anchor_bad']}.",
              f"Pairs ({len(pl)}): facts same {facts['same']}, partial {facts['partial']}, different {facts['different']}; "
              f"cleaner A {cleaner['A']}, B {cleaner['B']}, equal {cleaner['equal']}."]
        if nz:
            L += [f"Amendment 1, A vs A2 ({sum(nz.values())}): facts same {nz['same']}, partial {nz['partial']}, different {nz['different']}."]
    (OUT / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(tuple(sys.argv[2:]) or ("A", "B"))
    else:
        score()

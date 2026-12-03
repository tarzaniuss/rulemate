"""Latin-script runs in non-Latin (Ukrainian) answers and stored content cards: legitimate vs leak (no LLM, DB read-only).

  python scripts/system_foreign_words.py [--runs runs/A runs/B] [--out reports/system/foreign_words_data.md] [--json x.json]

Answers: corpus = texts of the chunks in `context_chunk_ids` of each result + the citation quotes + the question and game title
(the user wrote the game name; it is a legitimate Latin run). Cards (table content,
lang != Latin script): corpus = all chunks of the game's documents (the card prompts are built from them). Classification
by rulesapp.qa.foreign.check (the rule under test). Stdlib + project code; writes UTF-8.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

DEFAULT_RUNS = ["runs/2026-10-21_demo_final_v12b", "runs/2026-10-22_demo_final_v14b"]


def snip(text: str, run: str, width: int = 36) -> str:
    i = text.find(run)
    seg = text[max(0, i - width): i + len(run) + width] if i >= 0 else text[:2 * width]
    return re.sub(r"\s+", " ", seg).strip()


def analyse_answers(db, run_dir: Path) -> list[dict]:
    from sqlalchemy import select
    from rulesapp import models as m
    from rulesapp.qa import foreign
    out = []
    for line in (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("error") or not r.get("answer"):
            continue
        ids = r.get("context_chunk_ids") or []
        chunks = db.execute(select(m.Chunk.text).where(m.Chunk.id.in_(ids))).scalars().all() if ids else []
        src = list(chunks) + [c.get("quote") or "" for c in r.get("citations") or []]
        rep = foreign.check(r["answer"], src, trusted=[r.get("question") or "", r.get("game") or ""])
        out.append({"src": run_dir.name, "id": r["id"], "game": r["game"], "text": r["answer"], "n_chunks": len(chunks),
                    "legit": rep.legit, "leaks": rep.leaks, "why": rep.why})
    return out


def analyse_cards(db) -> list[dict]:
    from sqlalchemy import select
    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.content import support
    from rulesapp.qa import foreign
    games = {g.id: g.title for g in db.execute(select(m.Game)).scalars()}
    corp: dict[int, str] = {}
    out = []
    for r in db.execute(select(m.Content)).scalars():
        kind = r.kind.value
        if kind not in ("overview", "checklist", "quiz"):
            continue
        cls = {"checklist": S.ChecklistContent, "quiz": S.QuizContent}.get(kind, S.OverviewContent)
        c = cls.model_validate({k: v for k, v in r.json.items() if k != "quality"})
        texts = [support.card_text(kind, c)]
        if kind == "overview":
            texts += [p.heading or "" for p in c.paragraphs]
        if kind == "quiz":
            texts += [q.explanation or "" for q in c.questions]
        if r.game_id not in corp:
            docs = db.execute(select(m.GameDocument.document_id).where(m.GameDocument.game_id == r.game_id)).scalars().all()
            corp[r.game_id] = "\n".join(db.execute(select(m.Chunk.text).where(m.Chunk.document_id.in_(docs))).scalars().all())
        text = "\n".join(texts)
        rep = foreign.check(text, corp[r.game_id], trusted=[games.get(r.game_id, "")])
        out.append({"src": "cards", "id": f"{kind}#{r.id}", "game": games.get(r.game_id, "?"), "kind": kind, "lang": r.lang,
                    "text": text, "legit": rep.legit, "leaks": rep.leaks, "why": rep.why})
    return out


def table(rows: list[dict], key=lambda r: r["src"]) -> list[str]:
    srcs = sorted({key(r) for r in rows})
    lines = ["| source | texts | with leak | leak runs | legit runs |", "|---|---|---|---|---|"]
    for s in srcs:
        rs = [r for r in rows if key(r) == s]
        lines.append(f"| {s} | {len(rs)} | {sum(bool(r['leaks']) for r in rs)} | {sum(len(r['leaks']) for r in rs)} | "
                     f"{sum(len(r['legit']) for r in rs)} |")
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="*", default=DEFAULT_RUNS)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--no-cards", action="store_true")
    a = ap.parse_args()
    from sqlalchemy.orm import Session
    from rulesapp.db import get_engine
    db = Session(get_engine())
    rows: list[dict] = []
    for rd in a.runs:
        rows += analyse_answers(db, ROOT / rd)
    if not a.no_cards:
        rows += analyse_cards(db)
    if a.json:
        Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# Latin-script runs in Ukrainian answers and cards (rule: rulesapp.qa.foreign.check)", ""]
    md += table(rows) + [""]
    md += ["## per game", "", "| game | source | texts | with leak | leak runs |", "|---|---|---|---|---|"]
    per = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        p = per[(r["game"], r["src"] if r["src"] != "cards" else "cards")]
        p[0] += 1
        p[1] += bool(r["leaks"])
        p[2] += len(r["leaks"])
    for (g, s), (n, w, k) in sorted(per.items()):
        if w:
            md.append(f"| {g} | {s} | {n} | {w} | {k} |")
    md += ["", "## leaks", "", "| source | id | game | leaked fragment | why | context |", "|---|---|---|---|---|---|"]
    for r in rows:
        for x in r["leaks"]:
            md.append(f"| {r['src']} | {r['id']} | {r['game']} | `{x}` | {r['why'][x]} | {snip(r['text'], x).replace('|', '/')} |")
    md += ["", "## legitimate runs (counts)", "", "| source | run | reason | n |", "|---|---|---|---|"]
    cnt = Counter((r["src"] if r["src"] == "cards" else "answers", x, r["why"][x]) for r in rows for x in r["legit"])
    for (s, x, w), n in sorted(cnt.items()):
        md.append(f"| {s} | `{x}` | {w} | {n} |")
    text = "\n".join(md) + "\n"
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)


if __name__ == "__main__":
    main()

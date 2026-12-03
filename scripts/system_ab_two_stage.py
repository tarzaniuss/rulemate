"""A/B of the two-stage answer (TWO_STAGE_ANSWER False vs True) through the service layer (qa.service.ask).
Same generator model for both variants (stage 1 is cached, so identical); stage 2 = role `service` (gpt-oss-120b).

  python scripts/system_ab_two_stage.py --fake --limit 4        # dry run: fake router, stub retrieval, no DB/network
  python scripts/system_ab_two_stage.py --limit 3               # REAL smoke (DB + Qdrant + GPU embedder + .env keys)
  python scripts/system_ab_two_stage.py [--model openai/gpt-oss-120b]   # REAL full run; rerun resumes
  python scripts/system_ab_two_stage.py --review-only           # rebuild the blind sheet from results.jsonl

Questions: annotations/questions/quality_demo.jsonl (games must exist in the app library DB; others are skipped and
listed). Out: runs/<date>_two_stage_ab/{config.yaml,results.jsonl,summary.md}; blind sheet annotations/two_stage_review.md
(+ two_stage_review_key.json), gitignored (annotations/two_stage_review*). Seed 0 for the A/B order.
Generation: the chat model is replaced by --model (default openai/gpt-oss-120b, Groq) with fallback OFF for the answer."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend")); sys.path.insert(0, str(ROOT / "scripts"))
if "--fake" in sys.argv:
    os.environ["RULESAPP_LLM"] = "fake"
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

QUESTIONS = ROOT / "annotations" / "questions" / "quality_demo.jsonl"
REVIEW = ROOT / "annotations" / "two_stage_review.md"
KEY = ROOT / "annotations" / "two_stage_review_key.json"
RATINGS = "краще / так само / гірше"


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


class ModelPin:
    """Router view: role `chat` -> the chosen model, no fallback for the answer call (same generator in both variants)."""
    def __init__(self, router, model: str):
        self._r, self._m = router, model

    def model_for(self, role):
        return self._m if role == "chat" else self._r.model_for(role)

    def complete(self, *a, **kw):
        if len(a) >= 4 and a[3] == "app_answer":
            kw["allow_fallback"] = False
            if "gpt-oss" in a[0]:   # yaml params (medium effort) would eat the 1600 cap; same low effort for off and on
                kw["use_model_params"] = False
                kw["reasoning_effort"] = "low"
        return self._r.complete(*a, **kw)


def numbers_not_in_sources(answer: str, sources: list[str]) -> list[str]:
    from rulesapp.qa import quote_translation as qt
    return sorted(qt.numbers(qt.strip_numerators(answer), True) - qt.numbers(" ".join(sources), True))


def checks(row: dict) -> dict:
    cits = row["citations"]
    ver = [c for c in cits if c["verified"]]
    src = [c["quote"] for c in ver] + [c["quote_translation"] for c in cits if c.get("quote_translation")]
    return {"citations": len(cits), "verified_share": (len(ver) / len(cits)) if cits else None,
            "numbers_not_in_sources": [] if row["refusal"] else numbers_not_in_sources(row["answer"], src + [row["question"]])}


def make_ask_real(router):
    from sqlalchemy.orm import Session
    from rulesapp import schemas_api as S
    from rulesapp.db import get_engine
    from rulesapp.models import Game
    from rulesapp.qa import service
    from rulesapp.seed import slugify
    db = Session(get_engine())
    gids = {g.slug: g.id for g in db.query(Game)}

    def has_game(name):
        return slugify(name) in gids

    def ask(q: dict, two_stage: bool) -> dict:
        r = service.ask(db, router, gids[slugify(q["game"])], S.AskRequest(question=q["text"]), two_stage=two_stage)
        return {"answer": r.answer, "refusal": r.refusal, "simplified": r.simplified, "model": r.model,
                "tokens": r.tokens.model_dump(),
                "citations": [{"document_id": c.document_id, "page": c.page, "quote": c.quote, "verified": c.verified,
                               "quote_translation": c.quote_translation} for c in r.citations]}
    return has_game, ask


def make_ask_fake(router):
    """Stub retrieval: the question's own evidence quotes are the fragments. Still runs generation + simplify."""
    from types import SimpleNamespace as NS
    from rulesapp.qa import generation, simplify

    def ask(q: dict, two_stage: bool) -> dict:
        ev = q.get("related_evidence") or [{"document_id": "x", "page": 1, "quote": "Fake rule text about the game."}]
        chunks = [NS(id=f"{e['document_id']}:{i}", document_id=e["document_id"], pages=[e["page"]], text=e["quote"],
                     tokens=60, section_path=None) for i, e in enumerate(ev)]
        a = generation.answer(router, q["text"], chunks, q.get("language", "en"), {})
        new = simplify.simplify(router, a, q.get("language", "en"), None) if two_stage and not a.refusal else None
        return {"answer": new or a.answer, "refusal": a.refusal, "simplified": bool(new), "model": a.model,
                "tokens": a.tokens,
                "citations": [{"document_id": c.document_id, "page": c.page, "quote": c.quote, "verified": c.verified,
                               "quote_translation": c.quote_translation} for c in a.citations]}
    return (lambda name: True), ask


def build_review(rows: list[dict]) -> tuple[str, dict]:
    rng = random.Random(0)
    key = {}
    L = ["<!-- two_stage_review -->", "# Порівняння відповідей: проста мова проти звичайної", "",
         "Для кожного питання дві відповіді, A і B (порядок випадковий, звідки яка — не вказано). Оціни **B відносно A**: "
         f"`{RATINGS}`. Дивись на зміст (чи правильно, чи зрозуміло, чи не додано зайвого) і на читабельність. "
         "Еталон — під питанням.", ""]
    by_q: dict[str, dict] = {}
    for r in rows:
        by_q.setdefault(r["id"], {})[r["variant"]] = r
    n = 0
    for qid, v in by_q.items():
        if "off" not in v or "on" not in v:
            continue
        n += 1
        order = ["off", "on"]
        rng.shuffle(order)
        key[qid] = {"A": order[0], "B": order[1], "simplified": v["on"]["simplified"]}
        o = v["off"]
        L += [f"## {n}. {o['game']} ({o['language']}) — `{qid}`", "", f"**Питання:** {o['question']}", ""]
        if o.get("key_facts"):
            L += ["<details><summary>Еталон</summary>", "", *[f"- {f}" for f in o["key_facts"]], "", "</details>", ""]
        for lab, var in zip("AB", order):
            L += [f"### Відповідь {lab}", "", v[var]["answer"], ""]
        L += [f"**Оцінка B відносно A** ({RATINGS}): ", ""]
    return "\n".join(L) + "\n", key


def summarize(rows: list[dict], skipped: list[str], errors: list[dict] | None = None) -> str:
    L = ["# Two-stage answer A/B", "", f"Skipped (game not in library): {', '.join(skipped) or '-'}", "",
         "| variant | n | refusal rate | verified citation share | answers with numbers not in sources | simplified |",
         "|---|---|---|---|---|---|"]
    for var in ("off", "on"):
        rs = [r for r in rows if r["variant"] == var]
        if not rs:
            continue
        cs = [r["checks"] for r in rs]
        vs = [c["verified_share"] for c in cs if c["verified_share"] is not None]
        L.append(f"| {var} | {len(rs)} | {sum(r['refusal'] for r in rs)}/{len(rs)} | "
                 f"{(sum(vs) / len(vs)) if vs else 0:.2f} | {sum(bool(c['numbers_not_in_sources']) for c in cs)} | "
                 f"{sum(r['simplified'] for r in rs)} |")
    if errors:
        L += ["", f"Errors ({len(errors)}, rerun retries them):", *[f"- {e['id']} [{e['variant']}]: {e['error']}" for e in errors]]
    L += ["", "Human ratings: fill annotations/two_stage_review.md, then score against annotations/two_stage_review_key.json."]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=f"runs/{dt.date.today().isoformat()}_two_stage_ab")
    ap.add_argument("--model", default="openai/gpt-oss-120b")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--fake", action="store_true", help="dry run: fake router, stub retrieval, files go to <out>_fake")
    ap.add_argument("--review-only", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out + ("_fake" if a.fake else ""))
    out = out if out.is_absolute() else ROOT / out
    out.mkdir(parents=True, exist_ok=True)
    state = out / "results.jsonl"
    rows = load_jsonl(state)
    skipped: list[str] = []
    errors: list[dict] = []
    if not a.review_only:
        from rulesapp.deps import make_router
        router = ModelPin(make_router(), a.model)
        has_game, ask = (make_ask_fake if a.fake else make_ask_real)(router)
        qs = load_jsonl(QUESTIONS)
        if a.limit:
            qs = qs[: a.limit]
        done = {(r["id"], r["variant"]) for r in rows}
        for q in qs:
            if not has_game(q["game"]):
                skipped.append(q["id"])
                continue
            for var, flag in (("off", False), ("on", True)):
                if (q["id"], var) in done:
                    continue
                try:
                    r = ask(q, flag)
                except Exception as e:   # record and go on; errors are not "done", so a rerun retries them
                    err = {"id": q["id"], "variant": var, "error": f"{type(e).__name__}: {str(e)[:300]}"}
                    errors.append(err)
                    print("ERROR", err, flush=True)
                    continue
                row = {"id": q["id"], "game": q["game"], "language": q.get("language"), "question": q["text"],
                       "key_facts": q.get("key_facts"), "variant": var, **r, "generator": a.model}
                row["checks"] = checks(row)
                with state.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                rows.append(row)
        from ragrules.runmeta import write_config
        write_config(out, {"questions": str(QUESTIONS.relative_to(ROOT)), "generator_model": a.model,
                           "stage2": "role service", "fake": a.fake, "limit": a.limit}, seed=0)
    (out / "summary.md").write_text(summarize(rows, skipped, errors), encoding="utf-8")
    sheet, key = build_review(rows)
    review, keyp = (out / "two_stage_review.md", out / "two_stage_review_key.json") if a.fake else (REVIEW, KEY)
    review.write_text(sheet, encoding="utf-8")
    keyp.write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} rows -> {state}; sheet -> {review}; skipped {len(skipped)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

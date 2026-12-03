"""Web fallback research runner (phase A, outside the application).

  python scripts/run_webfb_exp.py --version v1 --set research            # real run (Tavily + Gemini via router, experiment mode)
  python scripts/run_webfb_exp.py --version old --set control --limit 3
  python scripts/run_webfb_exp.py --version v1 --set research --dry-run  # plan only (no network / LLM / GPU)

Versions live in experiments/web_fallback.yaml (`versions:`); the set -> questions mapping is fixed there too (`control_questions`).
Page texts stay in cache/webfb (git-ignored): runs/<dir>/results.jsonl keeps only excerpts <= 300 chars and links.
A run is resumable (state in cache/webfb/state/<run>.jsonl). Tavily 401/403/429/432/433 or own budget -> stop."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import yaml  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from ragrules.webfb.client import TavilyStop, WebTavily  # noqa: E402

SHORT = 300


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def append_jsonl(p: Path, rec: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_questions(cfg: dict, which: str, ids: list[str] | None, limit: int | None):
    from ragrules.schemas import Question  # noqa: F401  (rows are plain dicts here: no Question fields beyond text)

    class Q:
        def __init__(self, d):
            self.__dict__.update(d)
    rows = [json.loads(x) for x in (ROOT / cfg["questions_file"]).read_text(encoding="utf-8").splitlines() if x.strip()]
    ctrl = set(cfg["control_questions"])
    if which == "research":
        rows = [r for r in rows if r["id"] not in ctrl]
    elif which == "control":
        rows = [r for r in rows if r["id"] in ctrl]
    elif which == "all":
        pass
    else:
        raise SystemExit(f"unknown --set {which}")
    if ids:
        rows = [r for r in rows if r["id"] in ids]
    if limit:
        rows = rows[:limit]
    return [Q(r) for r in rows]


def build_deps(cfg: dict, device: str, max_credits: int):
    from ragrules.forum.bgg import BggClient
    from ragrules.forum.common import HttpClient
    from ragrules.forum.se import SEClient
    from ragrules.llm.router import Router
    from ragrules.retrieve import rerank as rr_mod
    from ragrules.webfb.pipeline import Deps

    key = (os.environ.get("TAVILY_API_KEY") or "").strip()
    if not key:
        raise SystemExit("TAVILY_API_KEY is not set in .env")
    state: dict = {}
    cache = rr_mod.ScoreCache("bge-reranker-v2-m3", ROOT / "cache/webfb/rerank")

    def scorer(query: str, texts: list[str]) -> list[float]:
        try:
            return cache.scores(None, query, texts)
        except RuntimeError:
            if "rr" not in state:
                state["rr"] = rr_mod.Reranker("bge-reranker-v2-m3", device)
            return cache.scores(state["rr"], query, texts)

    http = HttpClient(ROOT / "cache/webfb/http", min_interval_s={"boardgamegeek.com": 5.0, "default": 1.0})
    bgg = BggClient(http) if (os.environ.get("BGG_API_TOKEN") or "").strip() else None
    se = SEClient(http)
    tav = WebTavily(key, ROOT / "cache/webfb", max_credits)
    return Deps(router=Router(mode="experiment"), generator=cfg["generator"], rewrite_model=cfg["rewrite_model"],
                scorer=scorer, tav=tav, bgg=bgg, se=se, max_completion=cfg["max_completion"])


def pdf_ref_for(deps, q, q_en: str, k: int):
    """Rulebook excerpts (BM25 + reranker over the game's PDFs). Cached by reranker score cache; cheap."""
    from ragrules.webfb.pdfref import pdf_reference
    return pdf_reference(q.game, f"{q.game}: {q_en}", deps.scorer, k)


def short_row(rec: dict, version: str, run: str, credits: int) -> dict:
    row = {"run": run, "version": version, "question_id": rec["question_id"], "queries": rec.get("queries"),
           "credits": credits}
    if "old" in rec:
        o = rec["old"]
        return {**row, "status": "no_answer" if o["refusal"] else "answered", "answer": o["answer"][:1200],
                "tokens": o["tokens"], "web_urls": rec["web_urls"], "domains": rec["domains"]}
    a = rec["result"]["answer"]
    return {**row, "status": a["status"], "answer": (a.get("final_text") or a.get("answer", ""))[:1200],
            "verified": a["verified"], "claimed": a["claimed"],
            "sources": [{**s, "quote": s["quote"][:SHORT]} for s in a["sources"]],
            "tokens": rec.get("answer_tokens"), "attempts": rec["attempts"], "total_s": rec["total_s"],
            "context": [{k: c[k] for k in ("n", "domain", "kind", "url", "score")} | {"excerpt": c["text"][:SHORT]}
                        for c in a.get("context", [])]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="experiments/web_fallback.yaml")
    ap.add_argument("--version", required=True)
    ap.add_argument("--set", default="research", dest="which")
    ap.add_argument("--ids")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--every", type=int, default=1, help="take every N-th question of the set (file order)")
    ap.add_argument("--offset", type=int, default=0, help="start index for --every (1 = the other half)")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--tag", default="")
    ap.add_argument("--qfile", help="other questions file (jsonl with id/game/language/text), e.g. the earlier 25 questions")
    a = ap.parse_args(argv)

    cfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8"))
    if a.qfile:
        cfg["questions_file"] = a.qfile
        a.which = "all"
    if a.version not in cfg["versions"]:
        raise SystemExit(f"version {a.version!r} not in {a.config}")
    vcfg = {**cfg["versions"][a.version], "name": a.version}
    qs = load_questions(cfg, a.which, a.ids.split(",") if a.ids else None, None)[a.offset::a.every]
    if a.limit:
        qs = qs[:a.limit]
    run = f"{time.strftime('%Y-%m-%d')}_webfb_{a.version}_{a.which}{a.tag}"
    per_q = (2 if vcfg.get("depth") == "advanced" else 1) * (len(vcfg.get("queries", [1])) + (vcfg.get("expand_llm") or 0))
    if vcfg.get("retry_weak"):
        per_q *= 2
    if vcfg.get("mode") == "old":
        per_q = 1
    print(f"run {run}: {len(qs)} questions; Tavily credits max ~{per_q * len(qs)} (cache hits are free); "
          f"own budget {cfg['budget']['tavily_credits_total_max']}")
    if a.dry_run:
        return 0
    gen = {"generator": cfg.get("generator", "gemini-3.5-flash-lite"),
           "rewrite_model": cfg.get("rewrite_model", "gemini-3.5-flash-lite"),
           "max_completion": vcfg.get("max_completion", 1200)}
    deps = build_deps(gen, a.device, cfg["budget"]["tavily_credits_total_max"])
    out = ROOT / "runs" / run
    out.mkdir(parents=True, exist_ok=True)
    state = ROOT / "cache/webfb/state" / f"{run}.jsonl"
    done = {r["question_id"] for r in read_jsonl(state)}
    stop = None
    for q in qs:
        if q.id in done:
            continue
        c0 = deps.tav.credits_used()
        try:
            if vcfg.get("mode") == "old":
                from ragrules.webfb.old import run_old
                from ragrules.webfb.pipeline import english_question
                q_en, _ = english_question(deps, q)
                ref, _best = pdf_ref_for(deps, q, q_en, 15)
                rec = run_old(deps, q, ref)
            else:
                from ragrules.webfb.pipeline import english_question, run_question
                ref = None
                if vcfg.get("pdf_k"):
                    q_en, _ = english_question(deps, q)
                    ref = pdf_ref_for(deps, q, q_en, vcfg["pdf_k"])
                rec = run_question(deps, vcfg, q, ref)
        except TavilyStop as e:
            stop = str(e)
            break
        rec["credits"] = deps.tav.credits_used() - c0
        append_jsonl(state, rec)
        print(f"[{q.id}] credits+{rec['credits']} total {deps.tav.credits_used()}")
    recs = read_jsonl(state)
    ids = {q.id for q in qs}
    with (out / "results.jsonl").open("w", encoding="utf-8") as f:
        for r in recs:
            if r["question_id"] in ids:
                f.write(json.dumps(short_row(r, a.version, run, r.get("credits", 0)), ensure_ascii=False) + "\n")
    (out / "config.yaml").write_text(yaml.safe_dump({"run": run, "version": a.version, "cfg": vcfg, "set": a.which,
                                                    "n": len(recs)}, allow_unicode=True), encoding="utf-8")
    if stop:
        print(f"STOPPED: {stop}")
        return 3
    print(f"done {len(recs)}; state {state}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

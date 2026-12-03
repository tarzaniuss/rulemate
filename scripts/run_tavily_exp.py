"""Tavily web fallback experiment (research only; app/ and the main index are not touched).

Question: when the rulebook PDF does not answer, does an ordinary web search (Tavily, no domain filter) help?
Questions: the evaluation questions of the forum run on which the PDF did not answer (triggered) + one new question
`tv_catan_6p` (Catan WITHOUT the 5-6 Player Extension in scope) -> annotations/questions/tavily_exp.jsonl.

  python scripts/run_tavily_exp.py --dry-run [--limit N]    # plan, no network / LLM / GPU
  python scripts/run_tavily_exp.py --limit 3                # REAL run (needs TAVILY_API_KEY in .env); rerun to resume
  python scripts/run_tavily_exp.py                          # full run
  python scripts/run_tavily_exp.py --review-only            # rebuild sheet + key + report from state (no network)

Per question: 1 Tavily search (basic, include_answer=false, no include_domains) with query "<game> <English
rewrite>"; if no snippet fragment reaches min_fragment_score, 1 Tavily Extract of the top result. Fragments (150
words) are reranked (bge-reranker-v2-m3) together with the question; <= 3 web fragments + PDF fragments, total 2500
tokens. Answers: Gemini via the router (experiment, no fallback). pdf_only is reused from the forum run (same
contexts/prompt) for the old questions. On HTTP 401/403/429 the run STOPS (no retry, no workaround).
Page texts stay in cache/tavily (not in git); state/results keep <= 300-char excerpts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from ragrules.forum import review as rv  # noqa: E402
from ragrules.forum import tavily as tv  # noqa: E402
from ragrules.forum.common import ForumHTTPError, HttpClient  # noqa: E402
from ragrules.forum.pipeline import Deps  # noqa: E402
from ragrules.llm.router import BudgetExceeded, DailyLimitExceeded, RequestTooLarge, Router, _Exhausted  # noqa: E402
from ragrules.schemas import Question  # noqa: E402

SHORT = 300
NEW_Q = {"id": "tv_catan_6p", "game": "Catan", "text": "Чи можна грати в Catan вшістьох і що для цього потрібно?",
         "language": "uk", "qtype": "unanswerable", "evidence": [],
         "reference_answer": "Еталона немає: питання додане для цього експерименту, анотатор його не перевіряв. "
                             "База Catan без доповнення 5-6 Player Extension.",
         "author": "human", "paired_with": None, "source_url": None, "scope": ["catan"], "source_thread_id": None,
         "forum_exp_source": "tavily_new", "pdf_check": None, "pdf_check_note": None}


def read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def append_jsonl(p: Path, rec: dict) -> None:
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def select_rows(forum_cfg: dict, forum_run: Path) -> list[dict]:
    """Raw Question rows of forum_exp.jsonl for evaluation questions where the PDF did not answer, + the new one."""
    trig = {r["question_id"] for r in read_jsonl(forum_run / "results.jsonl") if r["config"] == "pdf_only" and r["triggered"]}
    dev = set(forum_cfg.get("dev_questions", []))
    rows = [json.loads(x) for x in (ROOT / forum_cfg["questions_file"]).read_text(encoding="utf-8").splitlines() if x.strip()]
    return [r for r in rows if r["id"] in trig and r["id"] not in dev] + [dict(NEW_Q)]


def ensure_question_file(path: Path, forum_cfg: dict, forum_run: Path) -> None:
    if path.exists():
        return
    rows = select_rows(forum_cfg, forum_run)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def load_questions(path: Path) -> list[Question]:
    qs = [Question(**json.loads(x)) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    if len({q.id for q in qs}) != len(qs):
        raise ValueError("duplicate question ids")
    return qs


def pdf_checks(path: Path) -> dict:
    out = {}
    for d in read_jsonl(path):
        out[d["id"]] = (d.get("pdf_check") or "unchecked", d.get("pdf_check_note"))
    return out


def fcfg(cfg: dict):
    from ragrules.forum.pipeline import ForumCfg
    return ForumCfg(max_forum_fragments=cfg["web"]["max_web_fragments"], max_per_thread=cfg["web"]["max_per_page"],
                    context_budget_tokens=cfg["context_budget_tokens"], fragment_words=cfg["web"]["fragment_words"],
                    min_fragment_score=cfg["web"]["min_fragment_score"])


def plan(n: int, cfg: dict, env: dict) -> dict:
    p = {"questions": n, "tavily_search_requests_max": n, "tavily_extract_requests_max": n,
         "credits_max (1 per search, 1 per extract)": 2 * n, "credit_budget": cfg["tavily"]["max_credits"],
         "llm_rewrite_calls_max (non-EN)": n, "llm_answer_calls_max": 2 * n}
    print("PLAN (upper bounds; cached Tavily responses cost nothing):")
    for k, v in p.items():
        print(f"  {k}: {v}")
    print(f"  env TAVILY_API_KEY: {'set' if (env.get('TAVILY_API_KEY') or '').strip() else 'NOT SET (real run impossible)'}")
    return p


def pdf_phase(qs, out: Path, cfg: dict, forum_run: Path, device: str) -> dict:
    """pdf_contexts.jsonl: reused from the forum run for old questions (same index/scope), computed for new ones."""
    path = out / "pdf_contexts.jsonl"
    have = {r["question_id"]: r for r in read_jsonl(path)}
    old = {r["question_id"]: r for r in read_jsonl(forum_run / "pdf_contexts.jsonl")}
    for q in qs:
        if q.id not in have and q.id in old:
            have[q.id] = old[q.id]
            append_jsonl(path, old[q.id])
    todo = [q for q in qs if q.id not in have]
    if todo:
        from run_forum_exp import pdf_phase as forum_pdf_phase
        fcfgd = yaml.safe_load((ROOT / cfg["forum_config"]).read_text(encoding="utf-8"))
        res = forum_pdf_phase(todo, out, fcfgd, device)
        have.update(res)
    return have


def build_deps(cfg: dict, device: str) -> tuple[Deps, tv.TavilyClient]:
    from ragrules.retrieve import rerank as rr_mod
    key = (os.environ.get("TAVILY_API_KEY") or "").strip()
    if not key:
        raise SystemExit("TAVILY_API_KEY is not set in .env")
    http = HttpClient(ROOT / "cache/tavily", min_interval_s={"api.tavily.com": cfg["tavily"]["min_interval_s"]},
                      max_attempts=1)                     # no retries: 401/403/429 stop the run
    forum_cfg = yaml.safe_load((ROOT / cfg["forum_config"]).read_text(encoding="utf-8"))
    rname = forum_cfg["pdf"]["reranker"]
    cache = rr_mod.ScoreCache(rname, ROOT / "cache/forum/rerank")
    state: dict = {}

    def scorer(query: str, texts: list[str]) -> list[float]:
        try:
            return cache.scores(None, query, texts)
        except RuntimeError:
            if "rr" not in state:
                state["rr"] = rr_mod.Reranker(rname, device)
            return cache.scores(state["rr"], query, texts)

    deps = Deps(router=Router(mode="experiment"), generator=cfg["generator"], rewrite_model=cfg["rewrite_model"],
                scorer=scorer, max_completion=cfg["max_completion_tokens"])
    return deps, tv.TavilyClient(http, key, cfg["tavily"]["max_credits"])


def short_row(rec: dict, name: str, c: dict, run_id: str, chash: str) -> dict:
    row = {"run_id": run_id, "config_hash": chash, "question_id": rec["question_id"], "config": name,
           "language": rec["language"], "best_pdf_score": rec["best_pdf_score"], "web_query": rec.get("web_query"),
           "web": rec.get("web"), "total_s": rec.get("total_s")}
    if "same_as" in c:
        return {**row, "same_as": c["same_as"], "reason": c["reason"]}
    return {**row, "answer": c["answer"][:SHORT] + (" ..." if len(c["answer"]) > SHORT else ""),
            "refusal": c["refusal"], "tokens": c["tokens"], "latency_s": c["latency_s"], "model": c["model"],
            "finish_reason": c["finish_reason"], "context_tokens": c["context_tokens"],
            "citations": [{**x, "quote": x["quote"][:SHORT]} for x in c["citations"]],
            "web_fragments": [{k: f[k] for k in ("frag_id", "domain", "url", "rerank_score", "excerpt")}
                              for f in c["forum_fragments"]]}


def norm(s: str) -> str:
    return " ".join((s or "").split())


def stats(records: list[dict]) -> dict:
    n = len(records)
    with_web = [r for r in records if r["web"]["n_above_threshold"] > 0]
    gen = [r for r in records if "same_as" not in r["configs"]["pdf_web"]]
    changed = [r for r in gen if norm(r["configs"]["pdf_web"]["answer"]) != norm(r["configs"]["pdf_only"]["answer"])]
    used_web = [r for r in gen if r["configs"]["pdf_web"]["forum_fragments"]]
    ref2ans = [r for r in gen if r["configs"]["pdf_only"]["refusal"] and not r["configs"]["pdf_web"]["refusal"]]
    web_cit = [r for r in gen if any(c["source_kind"] == "web" for c in r["configs"]["pdf_web"]["citations"])]
    dom = Counter(f["domain"] for r in gen for f in r["configs"]["pdf_web"]["forum_fragments"])
    dom_all = Counter(d for r in records for d in r["web"]["domains"])
    tok = {"web_answer_prompt": 0, "web_answer_completion": 0, "rewrite": 0}
    for r in gen:
        tok["web_answer_prompt"] += r["configs"]["pdf_web"]["tokens"]["prompt"]
        tok["web_answer_completion"] += r["configs"]["pdf_web"]["tokens"]["completion"]
    for r in records:
        tok["rewrite"] += (r.get("rewrite_tokens") or {}).get("prompt", 0) + (r.get("rewrite_tokens") or {}).get("completion", 0)
    return {"n": n, "with_web": len(with_web), "generated": len(gen), "changed": len(changed),
            "used_web_in_context": len(used_web), "refusal_to_answer": len(ref2ans), "web_cited": len(web_cit),
            "extracted": sum(1 for r in records if r["web"]["extracted"]),
            "own_removed": sum(len(r["web"]["own_removed"]) for r in records),
            "top_domains_used": dom.most_common(8), "top_domains_found": dom_all.most_common(8), "tokens": tok,
            "time_total_s": round(sum(r.get("total_s") or 0 for r in records), 1),
            "answer_s_sum": round(sum(r["configs"]["pdf_web"]["latency_s"] for r in gen), 1)}


def write_report(records, tav, out: Path, run_id: str, cfg: dict, n_total: int) -> dict:
    s = stats(records)
    u = tav.used() if tav else {"search": "?", "extract": "?"}
    L = [f"# Tavily as a fallback search when the PDF did not answer — run `{run_id}`", "",
         "Research script `scripts/run_tavily_exp.py`; application and main index untouched. Quality is NOT assessed here "
         "(blind rating by Vadym: `annotations/tavily_review.md`, key `annotations/tavily_review_key.json`).", "",
         "## What was done",
         f"- Questions: {s['n']}/{n_total} (24 evaluation questions of the forum run where the PDF did not answer + new "
         "`tv_catan_6p`, Catan base only, without 5-6 Player Extension); file `annotations/questions/tavily_exp.jsonl`.",
         f"- Tavily search (basic, `include_answer=false`, no `include_domains`, max_results {cfg['tavily']['max_results']}): "
         f"{u['search']} requests = {u['search']} credits. Query = game name + English rewrite of the question "
         "(service model via the router; English questions as they are).",
         f"- Tavily Extract (basic): {u['extract']} requests (1 credit each, 1 URL per request). Rule fixed in the code: only "
         "when no snippet fragment reached the minimum reranker score, extract the top search result "
         f"({s['extracted']} questions).",
         f"- Credits spent by this experiment: {tav.credits_used() if tav else '?'} (budget {cfg['tavily']['max_credits']}); the "
         "earlier forum run had used 57 credits on the same free plan (counter cache/forum/tavily_requests.json).",
         f"- Pipeline as in the forum run: fragments of {cfg['web']['fragment_words']} words, bge-reranker-v2-m3 with the "
         f"question, <= {cfg['web']['max_web_fragments']} web fragments (<= {cfg['web']['max_per_page']} per page) with score >= "
         f"{cfg['web']['min_fragment_score']}, total context {cfg['context_budget_tokens']} tokens, "
         f"{cfg['generator']} through the router (experiment, no fallback). pdf_only answers are reused from the forum run.",
         "", "## Numbers",
         f"- Questions with web fragments above the threshold: {s['with_web']}/{s['n']}.",
         f"- Questions where PDF+web differs from pdf_only (new answer generated, text differs): {s['changed']}/{s['n']}; "
         f"web fragment present in the used context: {s['used_web_in_context']}; an answer cites a web fragment as the "
         f"confirming source: {s['web_cited']}; refusal -> non-refusal: {s['refusal_to_answer']}.",
         f"- Own source thread removed from Tavily results (question's origin thread): {s['own_removed']} URL(s).",
         f"- Top domains in answer contexts: {', '.join(f'{d} ({k})' for d, k in s['top_domains_used']) or '-'}.",
         f"- Top domains among all search results: {', '.join(f'{d} ({k})' for d, k in s['top_domains_found']) or '-'}.",
         f"- LLM tokens (PDF+web answers): prompt {s['tokens']['web_answer_prompt']}, completion "
         f"{s['tokens']['web_answer_completion']}; rewrite {s['tokens']['rewrite']}.",
         f"- Time: sum of per-question wall time {s['time_total_s']} s (incl. Tavily, reranker, LLM); answer latency sum "
         f"{s['answer_s_sum']} s.", "",
         "Page texts are in cache/tavily (not in git); the repository holds only <= 300-char excerpts and links."]
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "tavily_exp.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (out / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return s


def make_review(records, questions, ann_dir: Path, seed: int, checks) -> None:
    md, key = rv.build_review(records, {q.id: q for q in questions}, seed, checks)
    md = (md.replace("# Оцінювання відповідей форум-експерименту", "# Оцінювання відповідей експерименту «Tavily як резервний пошук»")
          .replace("Цитати форумів — короткі витяги; автор і посилання вказані (форум — неофіційна думка гравців).",
                   "Цитати з вебу — короткі витяги; домен і посилання вказані (веб-сторінки — неофіційні джерела).")
          .replace("<!-- forum_review:", "<!-- tavily_review:"))
    (ann_dir / "tavily_review.md").write_text(md, encoding="utf-8")
    (ann_dir / "tavily_review_key.json").write_text(rv.dump_key(key), encoding="utf-8")


def write_outputs(records, out: Path, run_id: str, chash: str) -> None:
    with (out / "results.jsonl").open("w", encoding="utf-8") as f:
        for r in records:
            for name, c in r["configs"].items():
                f.write(json.dumps(short_row(r, name, c, run_id, chash), ensure_ascii=False) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="experiments/tavily.yaml")
    ap.add_argument("--out")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--review-only", action="store_true")
    ap.add_argument("--annotations-dir", default=str(ROOT / "annotations"))
    a = ap.parse_args(argv)

    cfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8"))
    forum_cfg = yaml.safe_load((ROOT / cfg["forum_config"]).read_text(encoding="utf-8"))
    forum_run = ROOT / cfg["forum_run"]
    qpath = ROOT / cfg["questions_file"]
    out = Path(a.out) if a.out else ROOT / "runs" / f"{cfg['run_date']}_tavily_exp"
    if not out.is_absolute():
        out = ROOT / out
    if a.dry_run:
        rows = select_rows(forum_cfg, forum_run)
        n = len(rows[:a.limit] if a.limit else rows)
        plan(n, cfg, dict(os.environ))
        print(f"  questions file {'exists' if qpath.exists() else 'will be created'}: {qpath}; would write to {out}")
        return 0
    ensure_question_file(qpath, forum_cfg, forum_run)
    qs = load_questions(qpath)
    if a.limit:
        qs = qs[:a.limit]
    out.mkdir(parents=True, exist_ok=True)
    state_path = out / "tavily_state.jsonl"
    run_id = out.name
    qsha = hashlib.sha256(qpath.read_bytes()).hexdigest()
    c_all = {"stage": "tavily_exp", "prompt_version": tv.PROMPT_VERSION, "config_file": a.config, "yaml": cfg,
             "questions_file": str(qpath), "n_questions": len(qs), "questions_sha256": qsha,
             "router_mode": "experiment", "fallback": False}
    chash = hashlib.sha256(json.dumps(c_all, sort_keys=True, default=str).encode()).hexdigest()[:12]
    ids = {q.id for q in qs}
    if a.review_only:
        records = [r for r in read_jsonl(state_path) if r["question_id"] in ids]
        write_outputs(records, out, run_id, chash)
        make_review(records, qs, Path(a.annotations_dir), cfg["review_seed"], pdf_checks(qpath))
        deps_tav = tv.TavilyClient(HttpClient(ROOT / "cache/tavily"), "x", cfg["tavily"]["max_credits"])
        write_report(records, deps_tav, out, run_id, cfg, len(qs))
        print("sheet, key and report rebuilt from state")
        return 0
    from ragrules.runmeta import write_config
    write_config(out, {"run_id": run_id, **c_all, "config_hash": chash}, keep_meta=True)

    pdf = pdf_phase(qs, out, cfg, forum_run, a.device)
    deps, tav = build_deps(cfg, a.device)
    old_pdf_only = {r["question_id"]: r["configs"]["pdf_only"] for r in read_jsonl(forum_run / "forum_state.jsonl")}
    done = {r["question_id"] for r in read_jsonl(state_path)}
    stop = None
    for i, q in enumerate([q for q in qs if q.id not in done], 1):
        try:
            rec = tv.run_question(deps, tav, q, pdf[q.id], fcfg(cfg), old_pdf_only.get(q.id), cfg["tavily"]["max_results"])
        except ForumHTTPError as e:
            if e.status in (401, 403, 429):
                stop = f"Tavily answered HTTP {e.status}; stopped without retry (not bypassed)"
                break
            print(f"[skip] {q.id}: {e}")
            continue
        except (BudgetExceeded, DailyLimitExceeded, _Exhausted) as e:
            stop = f"{type(e).__name__}: {e}"
            break
        except (RequestTooLarge, ValueError) as e:
            stop = f"{type(e).__name__}: {e}"
            break
        append_jsonl(state_path, rec)
        print(f"[{i}] {q.id} web_above_thr={rec['web']['n_above_threshold']} extracted={bool(rec['web']['extracted'])} "
              f"total {rec['total_s']}s credits={tav.credits_used()}")
    records = [r for r in read_jsonl(state_path) if r["question_id"] in ids]
    write_outputs(records, out, run_id, chash)
    make_review(records, qs, Path(a.annotations_dir), cfg["review_seed"], pdf_checks(qpath))
    write_report(records, tav, out, run_id, cfg, len(qs))
    if stop:
        print(f"STOPPED: {stop}. Progress saved; rerun the same command to continue.")
        return 3
    print(f"done: {len(records)}/{len(qs)}; sheet: annotations/tavily_review.md; report: reports/tavily_exp.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())

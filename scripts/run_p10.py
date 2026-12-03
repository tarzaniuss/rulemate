"""P10: answers of one generator on all questions from prepared contexts, then judging by another family.

  python scripts/run_p10.py --generator gpt-oss-120b --judge gemini-3.1-flash-lite \
      --contexts runs/<id>/contexts.jsonl --out runs/<id> --reasoning-effort medium [--stage generate|judge|all]
  python scripts/run_p10.py --generator gemini-3.5-flash-lite --judge gpt-oss-120b --contexts ... --out ...
      (judge gpt-oss-120b = Cerebras; the generator gpt-oss-120b stays Groq unless --generator-provider cerebras)
  python scripts/run_p10.py --generator gpt-oss-120b --dry-run --out <tmp dir>    # fake router, synthetic contexts

Resumable: state lives in <out>/answers_full.jsonl (generation, full text, NOT for git) and
<out>/judgments.jsonl; rerun the same command to continue (finished items are skipped). Stops cleanly when the
daily limit is reached. results.jsonl (short answers, in git) and summary.md are rebuilt from the state files.
contexts.jsonl format: see src/ragrules/generate.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.eval.judge import (check_families, full_model_name, judge_answer, model_family,  # noqa: E402
                                 build_judge_prompt, resolve_judge_name, summarize_p10)
from ragrules.generate import (DEFAULT_MAX_COMPLETION, PROMPT_VERSION, build_answer_prompt, format_context,  # noqa: E402
                               generate_answer, load_contexts, validate_contexts)
from ragrules.llm.router import BudgetExceeded, DailyLimitExceeded, RequestTooLarge, Router, TransportResult, _Exhausted  # noqa: E402
from ragrules.schemas import Question  # noqa: E402

DEFAULT_QUESTION_FILES = ["annotations/questions/bgg.jsonl", "annotations/questions/agent.jsonl"]
SHORT_ANSWER_CHARS = 600
STOP_MSG = ("Stopped: {why}. Progress is saved; continue tomorrow (or later) with the same command - "
            "finished items are skipped.")


def load_questions(files) -> list[Question]:
    qs = []
    for f in files:
        for line in Path(f).read_text(encoding="utf-8").splitlines():
            if line.strip():
                qs.append(Question(**json.loads(line)))
    ids = [q.id for q in qs]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate question ids")
    return qs


def read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def append_jsonl(p: Path, rec: dict) -> None:
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---- stage 1: generation
def run_generation(router, questions, ctxs, out: Path, model: str, effort: str | None,
                   max_completion: int, limit: int | None = None) -> str | None:
    """Returns None if everything is done, else the reason for a clean stop."""
    path = out / "answers_full.jsonl"
    done = {r["question_id"] for r in read_jsonl(path)}
    todo = [q for q in questions if q.id not in done]
    if limit is not None:
        todo = todo[:limit]
    for i, q in enumerate(todo, 1):
        prompt = build_answer_prompt(q, ctxs[q.id], q.language, max_completion)
        try:
            g = generate_answer(router, model, prompt, effort)
        except BudgetExceeded as e:
            return f"budget stop ({e})"
        except DailyLimitExceeded as e:
            return f"daily limit reached ({e})"
        except _Exhausted as e:       # RetriesExhausted: the model keeps answering 429/503
            return f"model keeps failing with 429/503 ({e})"
        except RequestTooLarge as e:  # cannot happen after trimming; skip, do not stop the run
            print(f"[skip] {q.id}: {e}")
            continue
        append_jsonl(path, {
            "question_id": q.id, "answer": g.answer, "model": g.model, "provider": g.provider,
            "tokens": g.usage, "latency_s": round(g.latency_s, 3), "finish_reason": g.finish_reason,
            "refusal_marker": g.refusal, "context_tokens": prompt.context_tokens,
            "retrieved_chunk_ids": prompt.used_chunk_ids, "context_truncated": prompt.context_truncated,
            "cached": g.cached, "created_at": _now()})
        print(f"[gen {i}/{len(todo)}] {q.id} {g.finish_reason} {g.usage['completion']} tok")
    return None


# ---- stage 2: judging
def run_judging(router, questions, ctxs, out: Path, judge_model: str, effort: str | None,
                max_completion: int, retry_failed: bool = False, limit: int | None = None,
                jfile: str = "judgments.jsonl", role: str | None = None) -> str | None:
    answers = {r["question_id"]: r for r in read_jsonl(out / "answers_full.jsonl")}
    jpath = out / jfile
    judged = {}
    for r in read_jsonl(jpath):
        judged[r["question_id"]] = r
    todo = []
    for q in questions:
        if q.id not in answers:
            continue
        j = judged.get(q.id)
        if j is None or (retry_failed and j["judge"].get("verdict") is None):
            todo.append(q)
    if limit is not None:
        todo = todo[:limit]
    for i, q in enumerate(todo, 1):
        a = answers[q.id]
        used = set(a["retrieved_chunk_ids"])
        ctx_text = "\n\n".join(format_context(k + 1, c) for k, c in enumerate(
            [c for c in ctxs[q.id] if c["chunk_id"] in used]))
        msgs = build_judge_prompt(q.text, q.reference_answer, a["answer"], [e.quote for e in q.evidence],
                                  unanswerable=(q.qtype == "unanswerable"), contexts_text=ctx_text,
                                  max_completion_tokens=max_completion)
        try:
            j = judge_answer(router, judge_model, msgs, q.qtype == "unanswerable", effort, max_completion)
        except BudgetExceeded as e:
            return f"budget stop ({e})"
        except DailyLimitExceeded as e:
            return f"daily limit reached ({e})"
        except _Exhausted as e:
            return f"judge model keeps failing with 429/503 ({e})"
        append_jsonl(jpath, {"question_id": q.id, "judge": j, "judge_model": j.get("judge_model"),
                             "judge_provider": j.get("judge_provider"), "created_at": _now(),
                             **({"judge_role": role} if role else {})})
        print(f"[judge {i}/{len(todo)}] {q.id} -> {j['verdict']}")
    return None


# ---- results / summary
def build_results(questions, out: Path, run_id: str, config_hash: str, jfile: str = "judgments.jsonl",
                  write: bool = True) -> list[dict]:
    answers = {r["question_id"]: r for r in read_jsonl(out / "answers_full.jsonl")}
    jrecs = {r["question_id"]: r for r in read_jsonl(out / jfile)}   # old files: no judge_model field
    judged = {k: r["judge"] for k, r in jrecs.items()}
    rows = []
    for q in questions:
        a = answers.get(q.id)
        if a is None:
            continue
        ans = a["answer"]
        rows.append({
            "run_id": run_id, "config_hash": config_hash, "question_id": q.id, "qtype": q.qtype,
            "language": q.language, "retrieved_chunk_ids": a["retrieved_chunk_ids"],
            "context_tokens": a["context_tokens"], "context_truncated": a["context_truncated"],
            "answer": ans if len(ans) <= SHORT_ANSWER_CHARS else ans[:SHORT_ANSWER_CHARS] + " ...",
            "refusal_marker": a["refusal_marker"], "judge": judged.get(q.id),
            "judge_model": (jrecs.get(q.id) or {}).get("judge_model") or (judged.get(q.id) or {}).get("judge_model"),
            "judge_provider": (jrecs.get(q.id) or {}).get("judge_provider")
            or (judged.get(q.id) or {}).get("judge_provider"), "model": a["model"],
            "provider": a["provider"], "tokens": a["tokens"], "latency_s": a["latency_s"],
            "finish_reason": a["finish_reason"], "created_at": a["created_at"]})
    if write:
        with (out / "results.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return rows


def _pct(x):
    return "n/a" if x != x else f"{100 * x:.0f}%"


def write_summary(rows, out: Path, args_info: dict, n_total: int, tables_dir: Path, common: bool = False) -> None:
    import csv

    groups = summarize_p10(rows)
    jprov = sorted({r["judge_provider"] for r in rows if r.get("judge_provider")}) or ["unknown (old records)"]
    role = "COMMON judge (third family, same rubric for all generators)" if common else "judge"
    lines = [f"# P10 summary{' (common judge)' if common else ''}: {args_info['generator']} ({role} {args_info['judge']}, "
             f"judge provider {'/'.join(jprov)})", "",
             f"Run: `{args_info['run_id']}`; answered {len(rows)}/{n_total}; judged "
             f"{sum(1 for r in rows if (r.get('judge') or {}).get('verdict'))}; generated by "
             f"`{args_info['generator']}` at reasoning_effort={args_info['reasoning_effort']}, "
             f"max_completion_tokens={args_info['max_completion_tokens']}; created {_now()[:10]}.", "",
             "Correctness = share of `correct` among judged answers (95% bootstrap CI, 2000 resamples, seed 0). "
             "For unanswerable questions `correct` means a correct refusal. The judge is a different model family "
             "from the generator, so scores of two generators judged by different judges are not directly "
             "comparable. Judge parse failures count as unjudged.", "",
             "| group | n | judged | correct (CI) | partial | incorrect | faithful yes | refusal ok | "
             "request tokens (prompt+completion) | ctx tokens | latency s | truncated | over-refusal |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for g in groups:
        lines.append(f"| {g['group']} | {g['n']} | {g['n_judged']} | {_pct(g['correct'])} "
                     f"[{_pct(g['correct_lo'])}, {_pct(g['correct_hi'])}] | {_pct(g['partial'])} | "
                     f"{_pct(g['incorrect'])} | {_pct(g['faithful_yes'])} | "
                     f"{_pct(g['refusal_correct'])} (n={g['n_refusal_items']}) | "
                     f"{g['mean_tokens_per_answer']:.0f} | {g['mean_context_tokens']:.0f} | "
                     f"{g['mean_latency_s']:.1f} | {_pct(g['truncated_share'])} "
                     f"(context cut: {g['context_truncated_n']}) | {_pct(g['over_refusal'])} "
                     f"(of {g['n_answerable']} answerable) |")
    lines += ["", "over-refusal = share of ANSWERABLE questions where the model refused to answer; read it together "
              "with `refusal ok` (a model that always refuses has refusal ok 100%). truncated = answers cut by the "
              "token limit; context cut = answers whose context was trimmed to fit the request cap."]
    (out / ("summary_common.md" if common else "summary.md")).write_text("\n".join(lines) + "\n", encoding="utf-8")
    tables_dir.mkdir(parents=True, exist_ok=True)
    gen = args_info["generator"].replace("/", "_")
    with (tables_dir / f"p10_{gen}{'_common' if common else ''}.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(groups[0].keys()))
        w.writeheader()
        w.writerows(groups)


# ---- dry-run helpers
def fake_transport(provider, model, messages, mct, temperature, effort, rf) -> TransportResult:
    sysmsg, user = messages[0]["content"], messages[-1]["content"]
    if "strict grader" in sysmsg:
        unans = "UNANSWERABLE" in user
        d = {"verdict": "correct", "refusal_correct": True if unans else None, "faithfulness": "yes",
             "reasons": "dry-run"}
        txt = "```json\n" + json.dumps(d) + "\n```"
    else:
        txt = "[NO_ANSWER_IN_CONTEXT] dry-run" if "(none)" in user else "Dry-run answer [doc, p.1]."
    return TransportResult(text=txt, prompt_tokens=100, completion_tokens=20, finish_reason="stop")


def synthetic_contexts(questions, path: Path) -> None:
    with path.open("w", encoding="utf-8") as f:
        for q in questions:
            ctx = [{"chunk_id": f"{q.id}-c{i}", "document_id": e.document_id, "page": e.page,
                    "section_path": ["Synthetic"], "text": e.quote} for i, e in enumerate(q.evidence)]
            if not ctx:
                ctx = [{"chunk_id": f"{q.id}-c0", "document_id": (q.scope or ["x"])[0], "page": 1,
                        "section_path": ["Synthetic"], "text": "Unrelated filler text about setup."}]
            f.write(json.dumps({"question_id": q.id, "contexts": ctx}, ensure_ascii=False) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--generator", required=True, help="gpt-oss-120b | gemini-3.5-flash-lite")
    ap.add_argument("--judge", help="default: gemini-3.1-flash-lite for gpt-oss, gpt-oss-120b (Cerebras) for Gemini. "
                    "Plain 'gpt-oss-120b' as judge = Cerebras; 'openai/gpt-oss-120b' / 'gpt-oss-20b' = Groq")
    ap.add_argument("--generator-provider", choices=["groq", "cerebras"], default="groq",
                    help="provider of a gpt-oss-120b generator; default groq (as in all earlier runs)")
    ap.add_argument("--contexts", help="contexts.jsonl (default <out>/contexts.jsonl)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--reasoning-effort", default="medium", help="generator effort; used for gpt-oss only")
    ap.add_argument("--max-completion-tokens", type=int, default=DEFAULT_MAX_COMPLETION)
    ap.add_argument("--stage", choices=["generate", "judge", "common-judge", "all"], default="all",
                    help="common-judge: judge ALL existing answers with --common-judge into judgments_common.jsonl "
                    "(primary judgments/results are not touched)")
    ap.add_argument("--common-judge", default="qwen-3.8-27b", help="model of the common judge (third family)")
    ap.add_argument("--questions", nargs="*", default=DEFAULT_QUESTION_FILES)
    ap.add_argument("--limit", type=int, help="process at most N items per stage (testing)")
    ap.add_argument("--retry-failed-judge", action="store_true")
    ap.add_argument("--allow-missing-contexts", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="fake router, synthetic contexts, no LLM calls")
    a = ap.parse_args(argv)

    gen = full_model_name(a.generator, a.generator_provider if a.generator_provider == "cerebras" else None)
    gfam = model_family(gen)
    judge = resolve_judge_name(a.judge or ("gemini-3.1-flash-lite" if gfam != "google" else "gpt-oss-120b"))
    check_families(gen, judge)
    gen_effort = a.reasoning_effort if gfam == "openai-gpt-oss" else None
    judge_effort = "low" if model_family(judge) == "openai-gpt-oss" else None
    judge_mct = 1200 if judge_effort else 900

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    qs = [q for q in load_questions([str(ROOT / f) if not Path(f).is_absolute() else f for f in a.questions])]
    ctx_path = Path(a.contexts) if a.contexts else out / "contexts.jsonl"
    if a.dry_run and not ctx_path.exists():
        synthetic_contexts(qs, ctx_path)
    ctxs = load_contexts(ctx_path)
    errs = validate_contexts(ctxs, [q.id for q in qs])
    if a.allow_missing_contexts:
        errs = [e for e in errs if not e.endswith("no contexts line")]
        qs = [q for q in qs if q.id in ctxs]
    if errs:
        print("contexts.jsonl problems:\n  " + "\n  ".join(errs[:20]))
        return 2

    run_id = out.name
    if a.stage == "common-judge":
        cj = resolve_judge_name(a.common_judge)
        check_families(gen, cj)
        # qwen on Cerebras thinks by default and often spends 1000-3000 tokens on it (JSON then never arrives
        # within the 6000-token cap); reasoning_effort="none" switches thinking off (checked 2026-10-09)
        cfam = model_family(cj)
        ceff = "low" if cfam == "openai-gpt-oss" else ("none" if cfam == "qwen" else None)
        cmct = 1200 if cfam == "openai-gpt-oss" else 900
        router = (Router(cache_dir=out / "_dry_cache", ledger_path=out / "_dry_cache/ledger.jsonl",
                         transport=fake_transport, sleep=lambda s: None, mode="experiment")
                  if a.dry_run else Router(mode="experiment"))
        stop = run_judging(router, qs, ctxs, out, cj, ceff, cmct, a.retry_failed_judge, a.limit,
                           jfile="judgments_common.jsonl", role="common")
        import yaml
        cfgp = out / "config.yaml"
        chash = (yaml.safe_load(cfgp.read_text(encoding="utf-8")) or {}).get("config_hash", "") if cfgp.exists() else ""
        rows = build_results(qs, out, run_id, chash, "judgments_common.jsonl", write=False)
        write_summary(rows, out, {"run_id": run_id, "generator": gen, "judge": cj, "reasoning_effort": None,
                                  "max_completion_tokens": a.max_completion_tokens}, len(qs),
                      (out / "_tables") if a.dry_run else ROOT / "reports/tables", common=True)
        with (out / "results_common.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps({**r, "judge_role": "common"}, ensure_ascii=False) + "\n")
        if stop:
            print(STOP_MSG.format(why=stop))
            return 3
        print(f"common judge done: {len(rows)} answers")
        return 0
    ctx_sha = hashlib.sha256(ctx_path.read_bytes()).hexdigest()
    cfg = {"stage": "P10", "generator": gen, "judge": judge, "reasoning_effort": gen_effort,
           "max_completion_tokens": a.max_completion_tokens, "judge_max_completion_tokens": judge_mct,
           "judge_reasoning_effort": judge_effort, "prompt_version": PROMPT_VERSION,
           "contexts_file": str(ctx_path), "contexts_sha256": ctx_sha, "n_questions": len(qs),
           "router_mode": "experiment", "dry_run": a.dry_run}
    config_hash = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]
    cfg["config_hash"] = config_hash
    from ragrules.runmeta import write_config
    write_config(out, {"run_id": run_id, **cfg}, keep_meta=True)

    if a.dry_run:
        router = Router(cache_dir=out / "_dry_cache", ledger_path=out / "_dry_cache/ledger.jsonl",
                        transport=fake_transport, sleep=lambda s: None, mode="experiment")
    else:
        router = Router(mode="experiment")

    stop = None
    if a.stage in ("generate", "all"):
        stop = run_generation(router, qs, ctxs, out, gen, gen_effort, a.max_completion_tokens, a.limit)
    if stop is None and a.stage in ("judge", "all"):
        stop = run_judging(router, qs, ctxs, out, judge, judge_effort, judge_mct, a.retry_failed_judge, a.limit)
    rows = build_results(qs, out, run_id, config_hash)
    info = {"run_id": run_id, "generator": gen, "judge": judge, "reasoning_effort": gen_effort,
            "max_completion_tokens": a.max_completion_tokens}
    write_summary(rows, out, info, len(qs), (out / "_tables") if a.dry_run else ROOT / "reports/tables")
    if stop:
        print(STOP_MSG.format(why=stop))
        return 3
    print(f"done: {len(rows)}/{len(qs)} answered")
    return 0


if __name__ == "__main__":
    sys.exit(main())

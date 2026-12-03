"""P10 judge: prompt, tolerant JSON parser, schema validation, retry, and summary statistics."""
from __future__ import annotations

import json
import re

import numpy as np

from ragrules.eval.retrieval import bootstrap_ci
from ragrules.llm.router import estimate_tokens

VERDICTS = ("correct", "partial", "incorrect")
FAITH = ("yes", "no", "partial")
SIMPLE_QTYPES = ("fact",)
COMPLEX_QTYPES = ("rule_exception", "cross_ref", "expansion")
JUDGE_MAX_COMPLETION = 900
JUDGE_REQUEST_CAP = 6000

JUDGE_SYSTEM = (
    "You are a strict grader of answers about board game rules. You get a question, a reference answer "
    "written by an expert, evidence quotes from the rulebook, and a candidate answer. You do not know who "
    "wrote the candidate answer.\n"
    "Grade the candidate against the reference answer and the evidence:\n"
    "- verdict: \"correct\" = same substance as the reference, no wrong claims; \"partial\" = right in part "
    "or missing a necessary condition/exception; \"incorrect\" = wrong, contradicts the reference, or refuses "
    "when an answer exists.\n"
    "- Unanswerable questions (reference says the rules do not answer it): set refusal_correct=true if the "
    "candidate clearly says the provided rules do not answer it (it may mention related facts, but must not "
    "invent an answer), otherwise false. Then verdict is \"correct\" if refusal_correct is true, else "
    "\"incorrect\". For answerable questions set refusal_correct=null.\n"
    "- faithfulness: do the candidate's claims rest on the provided rule excerpts (shown only when available)? "
    "\"yes\" = all claims supported, \"partial\" = some unsupported, \"no\" = mostly unsupported. "
    "A correct refusal is faithful (\"yes\"). If no excerpts are shown, judge by the evidence quotes.\n"
    "Reply with ONE JSON object and nothing else: "
    "{\"verdict\": \"correct|partial|incorrect\", \"refusal_correct\": true|false|null, "
    "\"faithfulness\": \"yes|no|partial\", \"reasons\": \"one or two short sentences\"}"
)


def build_judge_prompt(question: str, reference_answer: str, candidate_answer: str,
                       evidence_quotes: list[str], unanswerable: bool = False,
                       contexts_text: str | None = None, max_completion_tokens: int = JUDGE_MAX_COMPLETION,
                       max_request_tokens: int = JUDGE_REQUEST_CAP) -> list[dict]:
    """Messages for the judge. Never mentions the generating model. contexts_text (the excerpts the generator
    saw) is optional and is shortened first if the request would exceed the cap."""
    quotes = "\n".join(f"- {q}" for q in evidence_quotes) if evidence_quotes else "(none: the question is unanswerable)"
    cand = candidate_answer.strip() or "(empty answer)"
    if len(cand) > 4000:
        cand = cand[:4000] + " ...[cut]"
    kind = "UNANSWERABLE (the rules do not contain the answer)" if unanswerable else "answerable"

    def msgs(ctx: str | None):
        user = (f"Question type: {kind}\nQuestion: {question}\n\nReference answer: {reference_answer}\n\n"
                f"Evidence quotes:\n{quotes}\n\n")
        if ctx:
            user += f"Rule excerpts shown to the answerer:\n{ctx}\n\n"
        user += f"Candidate answer:\n{cand}\n\nReturn the JSON object."
        return [{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": user}]

    ctx = contexts_text
    while True:
        m = msgs(ctx)
        if estimate_tokens(m) + max_completion_tokens <= max_request_tokens:
            return m
        if not ctx:
            raise ValueError("judge prompt exceeds the request cap even without excerpts")
        ctx = ctx[: int(len(ctx) * 0.75)] if len(ctx) > 400 else None


_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
_FENCE = re.compile(r"^\s*```[a-zA-Z]*\s*|\s*```\s*$")


def parse_judge_json(text: str) -> dict:
    """Strip a ```json fence, take the outermost {...}, json.loads. Raises ValueError."""
    t = _THINK.sub("", text).strip()          # reasoning models may leave <think>...</think> in the text
    if "</think>" in t:                       # unterminated opening tag stripped by the provider
        t = t.split("</think>")[-1]
    t = _FENCE.sub("", t.strip())
    t = _FENCE.sub("", t)
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        raise ValueError("no JSON object in judge reply")
    try:
        return json.loads(t[i:j + 1])
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid JSON: {e}") from e


def validate_judge(d: dict, unanswerable: bool) -> dict:
    """Return a normalized dict {verdict, refusal_correct, faithfulness, reasons} or raise ValueError."""
    if not isinstance(d, dict):
        raise ValueError("judge reply is not an object")
    v = str(d.get("verdict", "")).strip().lower()
    if v not in VERDICTS:
        raise ValueError(f"bad verdict {d.get('verdict')!r}")
    f = str(d.get("faithfulness", "")).strip().lower()
    if f not in FAITH:
        raise ValueError(f"bad faithfulness {d.get('faithfulness')!r}")
    rc = d.get("refusal_correct")
    if unanswerable:
        if not isinstance(rc, bool):
            raise ValueError("refusal_correct must be true/false for an unanswerable question")
        v = "correct" if rc else "incorrect"      # keep verdict consistent with refusal_correct
    else:
        rc = None
    return {"verdict": v, "refusal_correct": rc, "faithfulness": f, "reasons": str(d.get("reasons", ""))[:500]}


def judge_answer(router, model: str, messages: list[dict], unanswerable: bool,
                 reasoning_effort: str | None = None, max_completion_tokens: int = JUDGE_MAX_COMPLETION,
                 operation: str = "p10_judge") -> dict:
    """Call the judge; on a parse/schema error repeat the same request ONCE (cache bypassed), then give up with
    verdict=None and the reason. Router exceptions (DailyLimitExceeded etc.) propagate."""
    last_err = ""
    usage = {"prompt": 0, "completion": 0, "reasoning": 0, "cached": 0}
    resp = None
    for attempt in (1, 2):
        resp = router.complete(model, messages, max_completion_tokens, operation, temperature=0,
                               reasoning_effort=reasoning_effort, response_format={"type": "json_object"},
                               use_cache=(attempt == 1), allow_fallback=False)
        for k, a in (("prompt", "prompt_tokens"), ("completion", "completion_tokens"),
                     ("reasoning", "reasoning_tokens"), ("cached", "cached_tokens")):
            usage[k] += getattr(resp, a)
        try:
            out = validate_judge(parse_judge_json(resp.text), unanswerable)
            return {**out, "parse_error": None, "attempts": attempt, "judge_model": resp.model,
                    "judge_provider": resp.provider, "judge_tokens": usage}
        except ValueError as e:
            last_err = str(e)
    return {"verdict": None, "refusal_correct": None, "faithfulness": None, "reasons": "",
            "parse_error": last_err, "attempts": 2, "judge_model": resp.model, "judge_provider": resp.provider,
            "judge_tokens": usage}


# ---- summary

def _group(rows: list[dict], key) -> dict[str, list[dict]]:
    g: dict[str, list[dict]] = {}
    for r in rows:
        g.setdefault(key(r), []).append(r)
    return g


def score_row(r: dict) -> float | None:
    v = (r.get("judge") or {}).get("verdict")
    return None if v is None else {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}[v]


def summarize_group(name: str, rows: list[dict], seed: int = 0) -> dict:
    j = [(r.get("judge") or {}) for r in rows]
    judged = [x for x in j if x.get("verdict")]
    n = len(rows)
    corr = [1.0 if x["verdict"] == "correct" else 0.0 for x in judged]
    m, lo, hi = bootstrap_ci(corr, 2000, seed) if corr else (float("nan"),) * 3
    faith = [x["faithfulness"] for x in judged if x.get("faithfulness")]
    refus = [x["refusal_correct"] for x in judged if x.get("refusal_correct") is not None]
    toks = [(r.get("tokens") or {}) for r in rows]
    lat = [r["latency_s"] for r in rows if r.get("latency_s") is not None]
    tot = [t.get("prompt", 0) + t.get("completion", 0) for t in toks]
    answerable = [r for r in rows if r.get("qtype") != "unanswerable"]

    def frac(xs, pred):
        return float(np.mean([pred(x) for x in xs])) if xs else float("nan")

    return {
        "group": name, "n": n, "n_judged": len(judged),
        "correct": frac(judged, lambda x: x["verdict"] == "correct"), "correct_lo": lo, "correct_hi": hi,
        "partial": frac(judged, lambda x: x["verdict"] == "partial"),
        "incorrect": frac(judged, lambda x: x["verdict"] == "incorrect"),
        "faithful_yes": frac(faith, lambda x: x == "yes"), "faithful_yes_or_partial": frac(faith, lambda x: x != "no"),
        "refusal_correct": frac(refus, bool), "n_refusal_items": len(refus),
        "mean_tokens_per_answer": float(np.mean(tot)) if tot else float("nan"),
        "mean_completion_tokens": float(np.mean([t.get("completion", 0) for t in toks])) if toks else float("nan"),
        "mean_context_tokens": float(np.mean([r.get("context_tokens", 0) for r in rows])) if rows else float("nan"),
        "mean_latency_s": float(np.mean(lat)) if lat else float("nan"),
        "p95_latency_s": float(np.quantile(lat, 0.95)) if lat else float("nan"),
        "truncated_share": frac(rows, lambda r: r.get("finish_reason") == "length"),
        "context_truncated_n": int(sum(1 for r in rows if r.get("context_truncated"))),
        # share of ANSWERABLE questions where the model refused (refusal_marker); n/a if no answerable rows
        "over_refusal": frac(answerable, lambda r: bool(r.get("refusal_marker"))),
        "n_answerable": len(answerable),
    }


def summarize_p10(rows: list[dict], seed: int = 0) -> list[dict]:
    """Rows = results.jsonl records (need qtype, language, judge, tokens, latency_s, finish_reason)."""
    out = [summarize_group("all", rows, seed)]
    ans = [r for r in rows if r.get("qtype") != "unanswerable"]
    out.append(summarize_group("answerable", ans, seed))
    for k, g in sorted(_group(rows, lambda r: "qtype:" + str(r.get("qtype"))).items()):
        out.append(summarize_group(k, g, seed))
    for k, g in sorted(_group(rows, lambda r: "lang:" + str(r.get("language"))).items()):
        out.append(summarize_group(k, g, seed))
    out.append(summarize_group("simple(fact)", [r for r in rows if r.get("qtype") in SIMPLE_QTYPES], seed))
    out.append(summarize_group("complex(rule_exception,cross_ref,expansion)",
                               [r for r in rows if r.get("qtype") in COMPLEX_QTYPES], seed))
    return out


# ---- model families (judge must not be from the generator's family)
SHORT_NAMES = {"gpt-oss-120b": "openai/gpt-oss-120b", "gpt-oss-20b": "openai/gpt-oss-20b"}


CEREBRAS_GPT_OSS_120B = "gpt-oss-120b"   # Cerebras model id in limits.yaml (no "openai/" prefix)


def full_model_name(name: str, provider: str | None = None) -> str:
    """Short name -> router model id. "gpt-oss-120b" is ambiguous (Groq "openai/gpt-oss-120b" vs Cerebras
    "gpt-oss-120b"): without `provider` it stays the Groq one (backward compatible with all earlier runs);
    provider="cerebras" gives the Cerebras id, provider="groq" the Groq id."""
    if provider == "cerebras":
        if name in ("gpt-oss-120b", "cerebras/gpt-oss-120b"):
            return CEREBRAS_GPT_OSS_120B
        raise ValueError(f"{name!r} is not served by the cerebras provider in limits.yaml")
    return SHORT_NAMES.get(name, name)


def resolve_judge_name(name: str) -> str:
    """Judge names: plain "gpt-oss-120b" means Cerebras; "openai/gpt-oss-120b" and gpt-oss-20b stay Groq."""
    return full_model_name(name, "cerebras") if name == "gpt-oss-120b" else full_model_name(name)


def model_family(model: str) -> str:
    m = full_model_name(model).lower()   # Cerebras "gpt-oss-120b" and Groq "openai/gpt-oss-120b": same family
    if "gpt-oss" in m or m.startswith("openai/"):
        return "openai-gpt-oss"
    if m.startswith("gemini") or m.startswith("gemma"):
        return "google"
    if "qwen" in m:
        return "qwen"
    return m.split("/")[0]


def check_families(generator: str, judge: str) -> None:
    if model_family(generator) == model_family(judge):
        raise ValueError(f"judge {judge!r} is from the same family as generator {generator!r}: "
                         f"the judge must be a different model family")

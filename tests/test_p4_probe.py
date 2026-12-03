import json
import sys
from pathlib import Path

import pytest

from ragrules.llm.probe import FakeTransport, fit, make_router, summarize, truncate_tokens
from ragrules.llm.router import RequestTooLarge, TransportError, estimate_tokens

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def test_truncate_and_fit_respect_limit():
    long = "word " * 20000
    msgs, est = fit(lambda s: [{"role": "user", "content": truncate_tokens(long, int(8000 * s))}], 800)
    assert est + 800 <= 6000 and est == estimate_tokens(msgs)


def test_router_refuses_over_6k_without_flag_but_allows_with_flag(tmp_path):
    r, _, t = make_router(True, cache_dir=tmp_path / "c", ledger_path=tmp_path / "l.jsonl", no_fallback=True)
    big = [{"role": "user", "content": "rule text " * 5000}]
    with pytest.raises(RequestTooLarge):
        r.complete("openai/gpt-oss-120b", big, 100, operation="t", use_cache=False)
    assert t.calls == 0
    with pytest.raises(TransportError) as e:   # fake Groq answers 413 above TPM
        r.complete("openai/gpt-oss-120b", big, 100, operation="t", use_cache=False, allow_oversize=True)
    assert e.value.status == 413 and t.calls == 1


def test_summarize_mean_and_max():
    rows = [{"section": "ops", "status": "ok", "operation": "judge", "model": "m", "effort": "low",
             "prompt_tokens": p, "completion_tokens": 10, "reasoning_tokens": 4, "latency_s": 1.0}
            for p in (100, 200, 600)] + [{"section": "ops", "status": "error", "operation": "judge",
                                           "model": "m", "effort": "low"}]
    (s,) = summarize(rows)
    assert s["n"] == 3 and s["prompt_mean"] == 300.0 and s["prompt_max"] == 600 and s["plan_estimate"] == 2000


@pytest.mark.skipif(not (Path(__file__).resolve().parents[1] / "data/registry.jsonl").exists(),
                    reason="needs the local corpus (data/, not in git)")
def test_measure_limits_dry_run_resumable(tmp_path):
    import measure_limits
    out = tmp_path / "o"
    args = ["--dry-run", "--out", str(out), "--only", "cache"]
    measure_limits.main(args)
    n1 = len((out / "results.jsonl").read_text().splitlines())
    measure_limits.main(args)           # second run skips finished keys
    assert n1 == 2 and len((out / "results.jsonl").read_text().splitlines()) == 2
    assert (out / "config.yaml").exists() and (out / "summary.md").exists()
    assert json.loads((out / "results.jsonl").read_text().splitlines()[1])["cached_tokens"] > 0


def test_summarize_uses_latest_attempt_and_truncation_fraction():
    from ragrules.llm.probe import is_truncated

    def row(att, mct, comp, **kw):
        return {"section": "ops", "status": "ok", "operation": "judge", "model": "m", "effort": "medium",
                "prompt_tokens": 100, "completion_tokens": comp, "reasoning_tokens": 1, "latency_s": 1.0,
                "max_completion_tokens": mct, **({"attempt": att} if att > 1 else {}), **kw}
    rows = [row(1, 600, 600), row(1, 600, 600), row(1, 600, 300), row(2, 1200, 700), row(2, 1200, 800)]
    (s,) = summarize(rows)
    assert s["attempt"] == 2 and s["n"] == 2 and s["truncated_frac"] == 0.0 and s["completion_max"] == 800
    (s1,) = summarize(rows[:3])
    assert s1["truncated_frac"] == 0.67
    assert is_truncated({"finish_reason": "length", "completion_tokens": 1, "max_completion_tokens": 9})
    assert not is_truncated({"finish_reason": "stop", "completion_tokens": 9, "max_completion_tokens": 9})

"""Model roles and fallback chains of limits_system.yaml (two Gemini models with their own daily quotas, DECISIONS 34)."""
import yaml

from limits_support import limits_with_caps
from ragrules.llm.router import Router, TransportError, TransportResult
from rulesapp.content import quality
from rulesapp.deps import LIMITS_SYSTEM

G35, G31, GQ, QW = "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "openai/gpt-oss-120b", "qwen3:8b"


def test_roles_and_fallbacks_in_yaml():
    cfg = yaml.safe_load(LIMITS_SYSTEM.read_text(encoding="utf-8"))
    assert cfg["roles"] == {"chat": G35, "service": GQ, "content": G31}
    assert cfg["fallbacks"][G35] == [G31, GQ, QW]
    assert cfg["fallbacks"][G31] == [G35, GQ, QW]
    assert cfg["fallbacks"][GQ] == [G31, G35, QW]


def test_chain_order_and_own_daily_quota(tmp_path):
    seen = []

    def tr(provider, model, *a):
        seen.append(model)
        if model == G35:
            raise TransportError(429, "rl", {"retry-after": "1"})
        return TransportResult(text="{}", prompt_tokens=1, completion_tokens=1)

    r = Router(limits_with_caps(tmp_path), tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
               sleep=lambda s: None, mode="system")
    resp = r.complete(G35, [{"role": "user", "content": "hi"}], 100, "t", use_cache=False)
    assert resp.model == G31 and resp.fallback_from == G35 and seen[-1] == G31 and GQ not in seen
    # separate daily counters: 3.5 exhausted, 3.1 untouched
    r._usage_path().write_text('{"%s": {"requests": 500, "tokens": 0}}' % G35, encoding="utf-8")
    assert r.daily_remaining_fraction(G35) == 0 and r.daily_remaining_fraction(G31) == 1.0


def test_quality_alternatives():
    assert quality.alternative_models(G31) == [G35, GQ]
    assert quality.alternative_models(G35) == [G31, GQ]
    assert quality.alternative_models(GQ) == [G31, G35]
    assert quality.alternative_model(G31) == G35

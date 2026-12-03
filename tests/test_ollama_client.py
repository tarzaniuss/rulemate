import httpx
import pytest

from ragrules.llm import RequestTooLarge, Router
from ragrules.llm import ollama_client as oc
from ragrules.llm.router import TransportError

REPLY = {"message": {"role": "assistant", "content": '{"a": 1}'}, "done_reason": "stop", "prompt_eval_count": 120,
         "eval_count": 30, "prompt_eval_duration": 200_000_000, "eval_duration": 1_000_000_000,
         "total_duration": 1_500_000_000}


def fake(seen):
    def h(req):
        import json
        seen.append(json.loads(req.content))
        return httpx.Response(200, json=REPLY)
    return httpx.Client(transport=httpx.MockTransport(h))


def test_transport_parses_and_sends_options():
    seen = []
    r = oc.transport("ollama", "qwen3:8b", [{"role": "user", "content": "x"}], 400, 0, None,
                     {"type": "json_object"}, client=fake(seen), base_url="http://x")
    assert (r.prompt_tokens, r.completion_tokens, r.text) == (120, 30, '{"a": 1}')
    b = seen[0]
    assert b["think"] is False and b["format"] == "json" and b["stream"] is False
    assert b["options"]["num_predict"] == 400 and b["options"]["temperature"] == 0
    t = oc.timings(r.usage_raw)
    assert t["gen_tps"] == 30.0 and t["prompt_tps"] == 600.0 and t["total_s"] == 1.5


def test_http_error_becomes_transport_error():
    c = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(500, text="boom")))
    with pytest.raises(TransportError) as e:
        oc.transport("ollama", "qwen3:8b", [], 10, 0, None, None, client=c, base_url="http://x")
    assert e.value.status == 500


def test_router_ollama_provider_and_guard(tmp_path):
    seen = []
    tr = lambda p, m, msgs, mct, t, e, rf: oc.transport(p, m, msgs, mct, t, e, rf, client=fake(seen), base_url="http://x")
    r = Router(cache_dir=tmp_path / "c", ledger_path=tmp_path / "l.jsonl", transport=tr)
    resp = r.complete("qwen3:8b", [{"role": "user", "content": "hi"}], 100, "t46_test")
    assert resp.provider == "ollama" and resp.completion_tokens == 30
    import json
    rec = json.loads((tmp_path / "l.jsonl").read_text().splitlines()[-1])
    assert rec["provider"] == "ollama" and rec["model"] == "qwen3:8b"
    with pytest.raises(RequestTooLarge):
        r.complete("qwen3:8b", [{"role": "user", "content": "hi"}], 6001, "t46_test")


def test_roles():
    r = Router(transport=lambda *a: None)
    assert r.model_for("service") == "gemini-3.5-flash-lite"
    assert r.model_for("judge_for_gpt_oss") == "gemini-3.1-flash-lite"
    assert r.model_for("judge_for_gemini") == "gpt-oss-120b"  # Cerebras, decision 2026-10-09
    for role in r.cfg["roles"].values():
        assert role in r._provider_of

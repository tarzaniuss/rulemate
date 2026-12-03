import socket
from pathlib import Path

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from rulesapp.config import get_settings
from rulesapp.deps import LIMITS_SYSTEM, make_router
from rulesapp.main import create_app


def test_status_ok():
    r = TestClient(create_app()).get("/api/status")
    assert r.status_code == 200
    d = r.json()
    assert d["llm_mode"] == "fake"
    assert d["db"] == "ok" and d["qdrant"] == "ok"   # containers from docker/compose.dev.yml are running
    assert "gemini-3.5-flash-lite" in d["models"]


def test_cors_only_frontend():
    c = TestClient(create_app())
    ok = c.options("/api/status", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    bad = c.options("/api/status", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in bad.headers


def test_fake_llm_makes_no_network_calls(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise AssertionError("network call in fake mode")

    monkeypatch.setattr(socket.socket, "connect", boom)
    monkeypatch.setattr(httpx.Client, "send", boom)
    monkeypatch.setattr(get_settings(), "CACHE_DIR", tmp_path)
    router = make_router()
    router.cache_dir, router.ledger_path = tmp_path, tmp_path / "ledger.jsonl"
    r = router.complete(router.model_for("chat"),
                        [{"role": "user", "content": "[doc=d1 page=7] Each player draws 5 cards.\nQ?"}],
                        200, "test")
    import json
    d = json.loads(r.text)
    assert d["refusal"] is False
    assert d["citations"][0]["page"] == 7 and d["citations"][0]["doc"] == "d1"


def test_limits_system_chains():
    cfg = yaml.safe_load(Path(LIMITS_SYSTEM).read_text(encoding="utf-8"))
    assert "cerebras" not in cfg["providers"]
    assert cfg["max_retries"] == 1 and cfg["max_wait_s"] == 5
    prov = {m: p for p, pc in cfg["providers"].items() for m in pc["models"]}
    assert set(prov.values()) <= {"groq", "gemini", "ollama"}
    chain_models = set(cfg["roles"].values()) | set(cfg["fallbacks"]) | {m for v in cfg["fallbacks"].values() for m in v}
    assert chain_models <= set(prov), chain_models - set(prov)

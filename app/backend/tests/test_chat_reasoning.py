"""Settings.CHAT_REASONING: reasoning_effort only on the chat answer call; default None passes nothing."""
import json

from ragrules.llm.router import Router, TransportResult
from rulesapp.config import get_settings
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.qa import generation as g
from rulesapp.qa.retrieval import RetrievedChunk

CH = [RetrievedChunk("c1", "base-game", [3], None, "Each player draws three cards at the start of the turn.", 1.0, 50)]
CIT = [{"doc": "base-game", "page": 3, "quote": "draws three cards at the start of the turn"}]


def run(tmp_path):
    seen = []

    def tr(provider, model, messages, mct, temperature, effort, *a):
        seen.append((model, effort))
        return TransportResult(text=json.dumps({"answer": "Three cards.", "refusal": False, "citations": CIT}),
                               prompt_tokens=100, completion_tokens=20)

    r = Router(LIMITS_SYSTEM, tmp_path / "cache", tmp_path / "cache/ledger.jsonl", transport=tr, clock=lambda: 0.0,
               sleep=lambda s: None, mode="system")
    return g.answer(r, "How many cards?", CH, "en"), seen


def test_default_passes_nothing(tmp_path):
    assert get_settings().CHAT_REASONING is None
    res, seen = run(tmp_path)
    assert seen and all(e is None for _, e in seen) and "think" not in res.prompt_version


def test_low_passes_effort_and_versions(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "CHAT_REASONING", "low")
    res, seen = run(tmp_path)
    assert seen[0] == ("gemini-3.5-flash-lite", "low") and res.prompt_version.endswith("+think-low")

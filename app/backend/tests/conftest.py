import os

os.environ["RULESAPP_LLM"] = "fake"
os.environ["WARMUP_MODELS"] = "0"
os.environ["ROUTING_EMBED"] = "0"      # tests: word-pattern routing only (no bge-m3)
os.environ["CONTENT_PREWARM"] = "0"
os.environ["UNDERSTANDING_AUTO"] = "0"      # tests switch the understanding job on explicitly
os.environ["ANSWER_CRITIC"] = "0"           # tests switch the critic on explicitly (product default on since 2026-11-17)
os.environ["HRAG_ALL_LANGS"] = "0"
os.environ["TERM_NOTES"] = "0"              # tests switch term notes on explicitly (product default on since 2026-11-30)
os.environ["FIGDESC_INGEST"] = "0"          # tests: no figure-description step in preparation (needs the vision model)

import pytest

from rulesapp.config import get_settings


@pytest.fixture(autouse=True)
def _test_db(monkeypatch):
    """Use the test database for everything."""
    s = get_settings()
    monkeypatch.setattr(s, "DATABASE_URL", s.TEST_DATABASE_URL)
    yield


@pytest.fixture(autouse=True)
def _planner_off(monkeypatch):
    """Existing tests exercise the old path (rewrite + routing); planner tests switch it on explicitly."""
    monkeypatch.setattr(get_settings(), "QUERY_PLANNER", False)
    yield


def signed_in_client(app, name: str = "tester"):
    """A TestClient signed in as a fresh account (accounts, DECISIONS 35). Cleaned up by `cleanup_test_users`."""
    import uuid

    from fastapi.testclient import TestClient
    c = TestClient(app)
    r = c.post("/api/auth/register", json={"email": f"{name}-{uuid.uuid4().hex[:8]}@t-auto.test",
                                           "password": "test password 123"})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture(autouse=True)
def cleanup_test_users():
    yield
    from sqlalchemy import text

    from rulesapp.db import get_engine
    try:
        with get_engine().begin() as conn:
            conn.execute(text("DELETE FROM users WHERE email LIKE '%@t-auto.test'"))
    except Exception:  # noqa: BLE001  (tests without a database)
        pass

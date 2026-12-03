import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from rulesapp import models as m
from rulesapp.catalog import service
from rulesapp.config import get_settings
from rulesapp.db import Base, get_engine
from rulesapp.main import create_app

FIX = json.loads((Path(__file__).parent / "fixtures" / "api_catan.json").read_text(encoding="utf-8"))["results"]


@pytest.fixture()
def db():
    eng = get_engine()
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    Base.metadata.create_all(eng)
    with Session(eng, expire_on_commit=False) as s:
        yield s


@pytest.fixture()
def net(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "CACHE_DIR", tmp_path)
    calls = []

    def fake(q):
        calls.append(q)
        return FIX
    monkeypatch.setattr(service, "fetch_api", fake)
    return calls


@pytest.fixture()
def client(db):
    return TestClient(create_app())


def _seed(db):
    d = m.Document(id="catan", title="Catan Rulebook", status=m.DocStatus.ready)
    g = m.Game(slug="catan", title="Catan", status=m.GameStatus.ready)
    g2 = m.Game(slug="zzz-catan-fan", title="Another CATAN thing", status=m.GameStatus.new)
    db.add_all([d, g, g2])
    db.flush()
    db.add(m.GameDocument(game_id=g.id, document_id="catan", role=m.DocRole.base))
    db.commit()
    return g, g2


def test_min_two_chars_422(client, net):
    assert client.get("/api/catalog/search?q=c").status_code == 422
    assert client.get("/api/catalog/search?q=%20c%20").status_code == 422
    assert net == []


def test_games_first_and_dedup(client, db, net):
    g, g2 = _seed(db)
    r = client.get("/api/catalog/search?q=CATAN").json()
    assert [x["status"] for x in r["games"]] == ["ready", "new"]  # ready on top
    assert r["games"][0]["documents_count"] == 1
    ids = [x["api_id"] for x in r["api_results"]]
    assert "catan" not in ids  # its game is already listed
    assert len(ids) == len(FIX) - 1
    assert all(x["status"] == "new" and x["prepare_estimate_min"] == 2.0 for x in r["api_results"])
    assert r["cached"] is False


def test_api_doc_of_unlisted_game_keeps_status(client, db, net):
    g = m.Game(slug="base-game", title="Base Game", status=m.GameStatus.preparing)
    db.add_all([m.Document(id="catan", title="Settlers Rulebook", status=m.DocStatus.preparing), g])
    db.flush()
    db.add(m.GameDocument(game_id=g.id, document_id="catan"))
    db.commit()
    r = client.get("/api/catalog/search?q=catan").json()
    row = next(x for x in r["api_results"] if x["api_id"] == "catan")
    assert row["status"] == "preparing" and row["game_id"] == g.id and row["prepare_estimate_min"] is None


def test_cache_second_request_without_network(client, net, monkeypatch):
    assert client.get("/api/catalog/search?q=catan").json()["cached"] is False
    monkeypatch.setattr(service, "fetch_api", lambda q: (_ for _ in ()).throw(AssertionError("network")))
    r = client.get("/api/catalog/search?q=%20Catan").json()
    assert r["cached"] is True and len(r["api_results"]) == len(FIX)
    assert len(net) == 1


def test_cache_expires_after_24h(net):
    service.api_results_cached("catan", now=1000.0)
    assert service.api_results_cached("catan", now=1000.0 + 23 * 3600)[1] is True
    assert service.api_results_cached("catan", now=1000.0 + 25 * 3600)[1] is False
    assert len(net) == 2


def test_network_failure_returns_local_only(client, db, net, monkeypatch):
    _seed(db)

    def boom(q):
        raise RuntimeError("down")
    monkeypatch.setattr(service, "fetch_api", boom)
    r = client.get("/api/catalog/search?q=catan")
    assert r.status_code == 200 and r.json()["api_results"] == [] and len(r.json()["games"]) == 2

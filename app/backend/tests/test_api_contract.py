import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rulesapp import schemas_api as S
from rulesapp.main import create_app

client = TestClient(create_app())
SPEC = Path(__file__).resolve().parents[3] / "docs" / "system" / "SPEC.md"


def _spec_routes():
    txt = SPEC.read_text(encoding="utf-8").split("## 9. API")[1].split("## 10.")[0]
    return [(m.lower(), p) for m, p in re.findall(r"^\| (GET|POST|PATCH) \| `(/api/[^`?\s]*)", txt, re.M)]


@pytest.mark.skipif(not SPEC.exists(), reason="the working specification docs/system/SPEC.md is not in this copy")
def test_all_spec_routes_in_openapi():
    norm = lambda p: re.sub(r"\{[^}]*\}", "{}", p)  # noqa: E731  (param names may differ)
    paths = {norm(p): v for p, v in client.get("/openapi.json").json()["paths"].items()}
    routes = _spec_routes()
    assert len(routes) == 11
    for method, path in routes:
        assert norm(path) in paths and method in paths[norm(path)], (method, path)


def test_catalog_and_games(monkeypatch, tmp_path):
    from rulesapp.catalog import service
    from rulesapp.config import get_settings
    monkeypatch.setattr(get_settings(), "CACHE_DIR", tmp_path)
    monkeypatch.setattr(service, "fetch_api", lambda q: [])
    from rulesapp.db import Base, get_engine
    Base.metadata.create_all(get_engine())  # catalog reads the DB
    S.CatalogSearchResponse.model_validate(client.get("/api/catalog/search?q=catan").json())
    assert client.get("/api/catalog/search?q=c").status_code == 422


def test_games_stub_contract():
    # POST /api/games and GET /api/games/{id} are real since S1.5b (tests/test_games.py); PATCH is still a stub
    d = S.GameDocument.model_validate(client.patch("/api/documents/catan-seafarers", json={"kind": "appendix"}).json())
    assert d.kind == "appendix"
    assert client.patch("/api/documents/nope", json={}).status_code == 404


# POST /api/games/{id}/ask and /api/messages/{id}/feedback are real since S2.4c (tests/test_ask_api.py)


# overview, checklist and quiz are real since S4.2/S4.3 (tests/test_content.py, test_quiz.py)
@pytest.mark.parametrize("kind", ["profile"])
def test_content(kind):
    r = client.get(f"/api/games/1/content/{kind}?docs=catan-base&lang=uk")
    assert r.status_code == 200
    c = S.ContentResponse.model_validate(r.json())
    assert c.content.kind == kind and c.lang == "uk"


def test_content_pending_202():
    r = client.get("/api/games/1/content/profile?settings=pending")
    assert r.status_code == 202
    c = S.ContentResponse.model_validate(r.json())
    assert c.job_id and c.content is None
    assert client.get("/api/games/1/content/bogus").status_code == 422


def test_status_schema():
    S.StatusResponse.model_validate(client.get("/api/status").json())

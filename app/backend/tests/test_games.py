"""S1.5b: classify_document wrapper, POST /api/games, GET /api/games/{id}, classify job handler.
No real LLM and no network: ragrules doc_type.classify_document is mocked, the API and PDF downloads are faked."""
import json
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from ragrules.llm import router as R

from rulesapp import models as m
from rulesapp import schemas_api as S
from rulesapp.catalog import service as catalog
from rulesapp.config import get_settings
from rulesapp.db import Base, get_engine
from rulesapp.games import classify as cl
from rulesapp.games import classify_handler
from rulesapp.games import service as gs
from rulesapp.ingest import pipeline as ing
from rulesapp.jobs.worker import JobContext
from rulesapp.main import create_app

P = "t_gm_"
RAW = json.loads((Path(__file__).parent / "fixtures" / "api_catan.json").read_text(encoding="utf-8"))["results"]
API = [{**r, "id": P + r["id"], "name": "TGM " + r["name"], "link": f"http://x/{r['id']}.pdf"} for r in RAW]
BASE = P + "catan"
SEL = P + "catan-seafarers"


def _clean(s):
    s.execute(text("DELETE FROM games WHERE slug LIKE 'tgm-%'"))
    s.execute(text("DELETE FROM documents WHERE id LIKE 't\\_gm\\_%'"))
    s.commit()


@pytest.fixture()
def db():
    eng = get_engine()
    Base.metadata.create_all(eng)
    with Session(eng, expire_on_commit=False) as s:
        _clean(s)
        yield s
        s.rollback()
        _clean(s)


def res(kind="expansion", base=BASE, base_game="TGM Catan", final=None, evidence_not_found=False,
        supports=True, corrected=None, error=None, models=("openai/gpt-oss-120b",)):
    final = final or kind
    return {"document_id": "x", "kind": kind, "base_game": base_game,
            "evidence": {"page": 1, "quote": "needs the base game", "coverage": 1.0},
            "evidence_not_found": evidence_not_found,
            "check": {"supports": supports, "reason": "", "corrected_kind": corrected},
            "final_kind": final, "base_match": {"api_id": base, "title": "TGM Catan Rulebook", "how": "alias"} if base else None,
            "base_reason": "ok", "base_document_id": base, "error": error,
            "usage": {"models": list(models)}}


@pytest.fixture()
def env(monkeypatch, tmp_path):
    """Fake API, fake PDF download, mocked doc_type classifier. env.answers: doc id -> result dict."""
    s = get_settings()
    monkeypatch.setattr(s, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(s, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(catalog, "fetch_api", lambda q: API)
    d = pymupdf.open()
    d.new_page().insert_text((72, 100), "Catan: Seafarers. You need the base game to play these scenarios.", fontsize=11)
    pdf = d.tobytes()
    monkeypatch.setattr(ing, "fetch_pdf", lambda url: pdf)

    class Env:
        answers: dict = {}
        calls: list = []
    env = Env()
    env.answers, env.calls = {}, []

    def fake_classify(doc, pages, router, model, **kw):
        env.calls.append(doc["id"])
        a = env.answers.get(doc["id"])
        if isinstance(a, Exception):
            raise a
        return {**(a or res("standalone", base=None, base_game=None)), "document_id": doc["id"]}
    monkeypatch.setattr(cl.dt, "classify_document", fake_classify)
    return env


@pytest.fixture()
def client(db):
    from conftest import signed_in_client
    return signed_in_client(create_app())     # adding games needs an account (DECISIONS 35)


def _jobs(db, game_id):
    return list(db.scalars(select(m.Job).where(m.Job.game_id == game_id).order_by(m.Job.created_at, m.Job.id)))


# ---------- mapping SPEC 5.3 ----------

@pytest.mark.parametrize("r,kw,want", [
    (res(), {}, "expansion"),
    (res(error="step1: unparseable"), {}, "unknown"),
    (res(evidence_not_found=True), {}, "unknown"),
    (res(supports=False), {}, "unknown"),                                   # no correction
    (res(kind="expansion", supports=False, corrected="appendix", final="appendix"), {}, "appendix"),
    (res("standalone", base=None, base_game=None), {}, "standalone"),
    (res(base=P + "dominion"), {"base_api_id": BASE}, "other_game"),        # other base
    (res("standalone", base=None, base_game=None), {"base_api_id": BASE}, "other_game"),
    (res(), {"base_api_id": BASE}, "expansion"),
    (res(base=None, base_game="Catan (TGM Catan)"), {"base_api_id": BASE, "base_title": "TGM Catan"}, "expansion"),
    (res(base=None, base_game="Something else"), {"base_api_id": BASE, "base_title": "TGM Catan"}, "unknown"),
    (res("standalone_compatible"), {"base_api_id": BASE}, "standalone_compatible"),
])
def test_map_kind(r, kw, want):
    assert cl.map_kind(P + "doc", r, **kw).value == want


def test_map_kind_base_document_itself_stays_standalone():
    assert cl.map_kind(BASE, res("standalone", base=None), base_api_id=BASE).value == "standalone"


# ---------- classify_document wrapper ----------

def _mkdoc(db, id=SEL, **kw):
    d = m.Document(id=id, title="TGM Catan: Seafarers Rulebook", source_url="http://x/a.pdf", **kw)
    db.add(d)
    db.commit()
    return d


def test_classify_stores_result(db, env):
    d = _mkdoc(db)
    env.answers[SEL] = res()
    db.add(m.Document(id=BASE, title="TGM Catan Rulebook"))
    db.commit()
    c = cl.classify_document(db, d, object())
    assert c.kind == m.DocKind.expansion and c.persisted and c.base_api_id == BASE
    db.expire_all()
    d = db.get(m.Document, SEL)
    assert (d.kind, d.classified_by, d.evidence_ok, d.base_document_id) == (
        m.DocKind.expansion, "model:openai/gpt-oss-120b", True, BASE)
    assert d.evidence_quote == "needs the base game"
    assert d.sha256  # PDF was downloaded and its hash kept


def test_classify_evidence_not_found_is_unknown_but_remembered(db, env):
    d = _mkdoc(db)
    env.answers[SEL] = res(evidence_not_found=True)
    c = cl.classify_document(db, d, object())
    assert c.kind == m.DocKind.unknown and c.persisted and d.evidence_ok is False


def test_classify_exception_not_persisted_and_quota_flag(db, env):
    d = _mkdoc(db)
    env.answers[SEL] = R.DailyLimitExceeded("limit")
    c = cl.classify_document(db, d, object())
    assert c.kind == m.DocKind.unknown and c.quota and not c.persisted
    assert d.classified_by is None


def test_classify_download_error_makes_no_llm_call(db, env, monkeypatch):
    def boom(url):
        raise RuntimeError("down")
    monkeypatch.setattr(ing, "fetch_pdf", boom)
    c = cl.classify_document(db, _mkdoc(db), object())
    assert c.error and not c.persisted and env.calls == []


# ---------- POST /api/games ----------

def test_create_game_and_reopen_without_llm(db, env, client):
    env.answers[SEL] = res()
    r = client.post("/api/games", json={"api_id": SEL})
    assert r.status_code == 200
    out = S.CreateGameResponse.model_validate(r.json())
    assert env.calls == [SEL]
    g = db.get(m.Game, out.game_id)
    assert g.slug == "tgm-catan" and g.title == "TGM Catan" and g.base_document_id == BASE
    db.expire_all()
    roles = {gd.document_id: gd.role for gd in db.get(m.Game, g.id).game_documents}
    assert roles[BASE] == m.DocRole.base and roles[SEL] == m.DocRole.expansion
    assert roles[P + "catan-junior"] == m.DocRole.unknown          # relative, not classified yet
    assert P + "tanto-cuore-romantic-vacation" not in roles          # pre-filter
    jobs = _jobs(db, g.id)
    assert [j.type.value for j in jobs] == ["classify", "prepare_game"] and jobs[1].id == out.job_id
    pend = jobs[0].params_json["document_ids"]
    assert SEL not in pend and BASE in pend and jobs[0].params_json["base_document_id"] == BASE
    assert g.status == m.GameStatus.preparing

    # reopen: same game from the selected doc, from the base and from a relative; no LLM, no new jobs
    for api_id in (SEL, BASE, P + "catan-junior"):
        again = client.post("/api/games", json={"api_id": api_id}).json()
        assert again["game_id"] == out.game_id and again["job_id"] == out.job_id
    assert env.calls == [SEL]
    assert len(_jobs(db, g.id)) == 2


def test_relatives_prefilter_and_limit(db, env, client, monkeypatch):
    env.answers[SEL] = res()
    monkeypatch.setattr(gs, "MAX_RELATIVES", 3)
    gid = client.post("/api/games", json={"api_id": SEL}).json()["game_id"]
    ids = {gd.document_id for gd in db.get(m.Game, gid).game_documents}
    assert len(ids) == 2 + 3 and {BASE, SEL} <= ids


def test_is_relative_filter():
    from ragrules.corpus.api import GameEntry
    e = lambda i, t: GameEntry(i, t, None, None)  # noqa: E731
    assert gs.is_relative("Catan", e("x", "Catan: Seafarers Rulebook"))
    assert gs.is_relative("Catan", e("catan-seafarers", "Seefahrer"))          # by slug
    assert not gs.is_relative("Catan", e("tanto-cuore", "Tanto Cuore: Romantic Vacation"))
    assert not gs.is_relative("", e("a", "b"))


def test_standalone_selected_is_base(db, env, client):
    env.answers[BASE] = res("standalone", base=None, base_game=None)
    gid = client.post("/api/games", json={"api_id": BASE}).json()["game_id"]
    g = db.get(m.Game, gid)
    assert g.base_document_id == BASE and g.title == "TGM Catan"
    assert {gd.document_id: gd.role for gd in g.game_documents}[BASE] == m.DocRole.base
    assert len(g.game_documents) > 2     # relatives found by the base title


def test_unknown_selected_makes_game_without_relatives(db, env, client):
    env.answers[SEL] = res(evidence_not_found=True)
    gid = client.post("/api/games", json={"api_id": SEL}).json()["game_id"]
    g = db.get(m.Game, gid)
    assert g.base_document_id == SEL and len(g.game_documents) == 1     # the source document is the base
    assert g.game_documents[0].role == m.DocRole.base
    assert db.get(m.Document, SEL).kind == m.DocKind.unknown
    from rulesapp.qa import retrieval as rv
    assert rv.scope_for(db, gid, []) == [SEL]
    card = client.get(f"/api/games/{gid}").json()
    assert [d["id"] for d in card["documents"]["base"]] == [SEL] and not card["documents"]["unknown"]


def test_fix_roles_idempotent(db, env, client):
    from rulesapp import fix_roles
    env.answers[SEL] = res(evidence_not_found=True)
    gid = client.post("/api/games", json={"api_id": SEL}).json()["game_id"]
    g = db.get(m.Game, gid)
    g.base_document_id = None
    g.game_documents[0].role = m.DocRole.unknown      # state of games created before the fix
    db.commit()
    assert any(f"game {gid} " in line for line in fix_roles.fix(db))
    db.refresh(g)
    assert g.base_document_id == SEL and g.game_documents[0].role == m.DocRole.base
    assert not any(f"game {gid} " in line for line in fix_roles.fix(db))


def test_new_doc_joins_existing_game(db, env, client):
    env.answers[SEL] = res()
    gid = client.post("/api/games", json={"api_id": SEL}).json()["game_id"]
    db.add(m.Document(id=P + "catan-fan", title="TGM Catan Fan Cards", source_url="http://x/f.pdf"))
    db.commit()
    env.answers[P + "catan-fan"] = res("appendix")
    out = client.post("/api/games", json={"api_id": P + "catan-fan"}).json()
    assert out["game_id"] == gid
    db.expire_all()
    assert db.get(m.GameDocument, (gid, P + "catan-fan")).role == m.DocRole.appendix


def test_not_in_api_404(db, env, client, monkeypatch):
    monkeypatch.setattr(catalog, "fetch_api", lambda q: [])
    assert client.post("/api/games", json={"api_id": P + "nope"}).status_code == 404
    assert env.calls == []


# ---------- classify job + GET card ----------

def test_classify_handler_roles_and_card(db, env, client):
    env.answers[SEL] = res()
    gid = client.post("/api/games", json={"api_id": SEL}).json()["game_id"]
    env.calls.clear()
    env.answers[BASE] = res("standalone", base=None, base_game=None)
    env.answers[P + "catan-5-6-player-extension"] = res()
    env.answers[P + "catan-junior"] = res("standalone", base=None, base_game=None)      # other game
    env.answers[P + "catan-cities--knights"] = res("standalone_compatible")
    env.answers[P + "catan-traders--barbarians"] = res("appendix")
    job = _jobs(db, gid)[0]
    ctx = JobContext(job.id, "classify", gid, dict(job.params_json), sessionmaker(bind=get_engine(), expire_on_commit=False))
    classify_handler(ctx)
    assert SEL not in env.calls and BASE in env.calls
    n = len(env.calls)
    classify_handler(ctx)                      # idempotent: classified documents are skipped
    assert len(env.calls) == n

    card = S.GameCard.model_validate(client.get(f"/api/games/{gid}").json())
    d = card.documents
    assert [x.id for x in d.base] == [BASE]
    assert SEL in {x.id for x in d.expansion} and P + "catan-5-6-player-extension" in {x.id for x in d.expansion}
    assert [x.id for x in d.compatible] == [P + "catan-cities--knights"]
    assert P + "catan-traders--barbarians" in {x.id for x in d.appendix}
    all_ids = {x.id for grp in d.model_dump().values() for x in map(lambda y: S.GameDocument(**y), grp)}
    assert P + "catan-junior" not in all_ids                    # other_game is hidden
    assert d.base[0].classified_by == "model:openai/gpt-oss-120b" and d.base[0].evidence_ok is True
    assert card.status == "preparing" and card.job_id and card.profile is None and card.ask_ready is False


def test_classify_handler_stops_on_quota(db, env, client):
    env.answers[SEL] = res()
    gid = client.post("/api/games", json={"api_id": SEL}).json()["game_id"]
    env.answers[BASE] = R.DailyLimitExceeded("200k")
    job = _jobs(db, gid)[0]
    ctx = JobContext(job.id, "classify", gid, dict(job.params_json), sessionmaker(bind=get_engine(), expire_on_commit=False))
    env.calls.clear()
    with pytest.raises(RuntimeError, match="quota"):
        classify_handler(ctx)
    assert env.calls == [BASE]                                  # stopped at the first failure
    assert db.get(m.Document, BASE).classified_by is None       # not remembered, can be retried


def test_get_game_404(db, client):
    assert client.get("/api/games/999999").status_code == 404

"""S4.1/S4.2: content mechanism + overview. RULESAPP_LLM=fake, embed/rerank/qdrant injected, no network."""
import json

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, sessionmaker

from ragrules.llm.router import Router, TransportResult, estimate_tokens
from rulesapp import models as m
from rulesapp.content import overview, service
from rulesapp.content.common import ContentGenerationError, cache_key
from rulesapp.db import Base, get_engine
from rulesapp.deps import LIMITS_SYSTEM, get_router
from rulesapp.fake_llm import fake_transport
from rulesapp.ingest import indexer as ix
from rulesapp.jobs.worker import HANDLERS, Worker
from rulesapp.main import create_app
from test_ask_api import fake_embed, fake_rerank

P = "t_cnt_"
SLUG = "t-cnt-game"


def _clean(s):
    s.execute(text(f"DELETE FROM jobs WHERE game_id IN (SELECT id FROM games WHERE slug='{SLUG}')"))
    s.execute(text(f"DELETE FROM games WHERE slug='{SLUG}'"))
    s.execute(text(f"DELETE FROM documents WHERE id LIKE '{P}%'"))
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


@pytest.fixture()
def world(db, monkeypatch, tmp_path):
    from rulesapp.content import quality, support
    monkeypatch.setattr(quality, "TEXT_CHECKS", False)     # canned fake text is not real prose
    monkeypatch.setattr(support, "ENABLED", False)
    qd = QdrantClient(":memory:")
    g = m.Game(slug=SLUG, title="T", status=m.GameStatus.ready)
    db.add(g)
    db.flush()
    did = P + "base"
    db.add(m.Document(id=did, title="Base", kind=m.DocKind.standalone, language="en", status=m.DocStatus.ready, pages=6))
    db.flush()
    db.add(m.GameDocument(game_id=g.id, document_id=did, role=m.DocRole.base))
    sections = ["Introduction", "Objective of the game", "Components", "Turn structure", "Game end", "Appendix"]
    for n, sec in enumerate(sections):
        db.add(m.Chunk(id=f"{did}:structural:{n}", document_id=did, method="structural", pages=[n + 1],
                       section_path=sec, text=f"{sec} text about the goal, turn phases, components and end", tokens=60))
    g.base_document_id = did
    db.commit()
    ix.index_document(db, did, "structural", encode=fake_embed, client=qd)
    calls = []

    def tr(provider, model, messages, mct, temp, effort, rf):
        calls.append((provider, model, messages, mct))
        return fake_transport(provider, model, messages, mct, temp, effort, rf)

    router = Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/ledger.jsonl", transport=tr, clock=lambda: 0.0,
                    sleep=lambda s: None, mode="system")
    monkeypatch.setattr(service, "PROVIDERS", {"embed": fake_embed, "rerank": fake_rerank, "qdrant": qd,
                                               "router": router})
    app = create_app()
    app.dependency_overrides[get_router] = lambda: router
    return app, TestClient(app), g.id, calls, router


def run_jobs():
    w = Worker(handlers=HANDLERS)
    n = 0
    while w.run_one():
        n += 1
    return n


def test_cache_key_stable_and_sensitive():
    a = cache_key(1, "overview", ["b", "a"], {"x": 1}, "uk", "v1")
    assert a == cache_key(1, "overview", ["a", "b"], {"x": 1}, "uk", "v1") and len(a) == 64
    for other in (cache_key(2, "overview", ["a", "b"], {"x": 1}, "uk", "v1"),
                  cache_key(1, "quiz", ["a", "b"], {"x": 1}, "uk", "v1"),
                  cache_key(1, "overview", ["a"], {"x": 1}, "uk", "v1"),
                  cache_key(1, "overview", ["a", "b"], {"x": 2}, "uk", "v1"),
                  cache_key(1, "overview", ["a", "b"], {"x": 1}, "en", "v1"),
                  cache_key(1, "overview", ["a", "b"], {"x": 1}, "uk", "v2")):
        assert other != a


def test_202_then_200_then_cache_without_llm(world, db):
    app, c, gid, calls, _ = world
    r = c.get(f"/api/games/{gid}/content/overview?lang=uk")
    assert r.status_code == 202, r.text
    j = r.json()
    assert j["status"] == "pending" and j["job_id"] and j["content"] is None
    # same key while the job is active -> same job
    assert c.get(f"/api/games/{gid}/content/overview?lang=uk").json()["job_id"] == j["job_id"]
    assert not calls
    assert run_jobs() == 1
    assert len(calls) == 1
    job = c.get(f"/api/jobs/{j['job_id']}").json()
    assert job["status"] == "done" and job["progress"] == 100
    r = c.get(f"/api/games/{gid}/content/overview?lang=uk")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready" and body["prompt_version"] == overview.PROMPT_VERSION
    paras = body["content"]["paragraphs"]
    assert 5 <= len(paras) <= 7 and body["content"]["players"] is None
    assert all(p["sources"] and p["sources"][0]["document_id"] == P + "base" for p in paras)
    for _ in range(3):
        assert c.get(f"/api/games/{gid}/content/overview?lang=uk").status_code == 200
    assert len(calls) == 1                                           # cache: no further LLM calls
    assert c.get(f"/api/games/{gid}/content/overview?lang=en").status_code == 202   # other language = other key
    assert db.scalar(select(func.count()).select_from(m.Content).where(m.Content.game_id == gid)) == 1


def test_request_size_and_providers(world):
    _, c, gid, calls, _ = world
    c.get(f"/api/games/{gid}/content/overview")
    run_jobs()
    provider, model, messages, mct = calls[0]
    assert estimate_tokens(messages) + mct <= 16000
    assert provider in ("groq", "gemini", "ollama") and provider != "cerebras"
    assert model == "gemini-3.1-flash-lite"
    assert "ukrainian" in messages[0]["content"].lower()


def test_game_not_ready_and_unknown_docs(world, db):
    _, c, gid, *_ = world
    assert c.get("/api/games/999999/content/overview").status_code == 404
    assert c.get(f"/api/games/{gid}/content/overview?docs=nope").status_code == 422
    db.get(m.Game, gid).status = m.GameStatus.preparing
    db.commit()
    assert c.get(f"/api/games/{gid}/content/overview").status_code == 409


def _router_with(tmp_path, replies):
    seq = list(replies)
    n = []

    def tr(provider, model, messages, mct, temp, effort, rf):
        n.append(1)
        return TransportResult(text=seq.pop(0) if len(seq) > 1 else seq[0], prompt_tokens=10, completion_tokens=10)

    return Router(LIMITS_SYSTEM, tmp_path / "c2", tmp_path / "c2/l.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system"), n


GOOD = json.dumps({"paragraphs": [{"heading": "h", "text": "t", "document_id": P + "base", "page": 2}] * 5})


def test_invalid_json_retries_once_then_ok(world, db, tmp_path):
    router, n = _router_with(tmp_path, ["not json", GOOD])
    content, g, _ = overview.generate_overview(db, router, world[2], [], "uk", embed=fake_embed, rerank=fake_rerank,
                                               qdrant=service.PROVIDERS["qdrant"])
    assert len(n) == 2 and g.retried and len(content.paragraphs) == 5


def test_invalid_json_twice_fails_job_with_status(world, db, tmp_path):
    _, c, gid, _, _ = world
    router, n = _router_with(tmp_path, ["not json", '{"paragraphs": []}'])
    service.PROVIDERS["router"] = router
    j = c.get(f"/api/games/{gid}/content/overview").json()
    run_jobs()
    assert len(n) == 2
    job = c.get(f"/api/jobs/{j['job_id']}").json()
    assert job["status"] == "failed" and "invalid JSON twice" in job["error"]
    with pytest.raises(ContentGenerationError):
        overview.generate_overview(db, router, gid, [], "uk", embed=fake_embed, rerank=fake_rerank,
                                   qdrant=service.PROVIDERS["qdrant"])


def test_source_validation_marks_bad_pages(world, db, tmp_path):
    bad = json.dumps({"paragraphs": [
        {"text": "ok", "document_id": P + "base", "page": 3},
        {"text": "page out of range", "document_id": P + "base", "page": 99},
        {"text": "foreign document", "document_id": "other", "page": 1},
        {"text": "no source", "document_id": None, "page": None},
        {"text": "zero page", "document_id": P + "base", "page": 0}],
        "players": "2-4 players"})
    router, _ = _router_with(tmp_path, [bad])
    content, _, _ = overview.generate_overview(db, router, world[2], [], "uk", embed=fake_embed, rerank=fake_rerank,
                                               qdrant=service.PROVIDERS["qdrant"])
    assert [bool(p.sources) for p in content.paragraphs] == [True, False, False, False, False]
    assert content.players == "2-4 players" and content.duration is None


def test_fragment_selection_dedup_budget_anchors(world, db):
    _, _, gid, *_ = world
    chunks, scope = overview.select_fragments(db, gid, [], embed=fake_embed, rerank=fake_rerank,
                                              qdrant=service.PROVIDERS["qdrant"], budget=250)
    ids = [c.id for c in chunks]
    assert len(ids) == len(set(ids)) and sum(c.tokens for c in chunks) <= 250
    assert scope == [P + "base"]
    anchors = overview.anchor_chunks(db, [P + "base"])
    got = {c.section_path for c in anchors}
    assert {"Introduction", "Objective of the game"} <= got            # first pages + intro/objective sections
    assert ids[: len(anchors[:4])] == [a.id for a in anchors[:4]]      # anchors come first


def test_overview_prompt_trims_to_cap(world):
    big = [overview.retrieval.RetrievedChunk(f"c{i}", "d", [i + 1], None, "word " * 900, None, 900) for i in range(10)]
    msgs, used = overview.build_messages(big, "uk")
    assert estimate_tokens(msgs) + 1600 <= 6000 and 0 < len(used) < 10


# ---- S4.2 part 2: checklist ----
def _checklist_get(c, gid, players=None, lang="uk"):
    st = "" if players is None else json.dumps({"players": players})
    return c.get(f"/api/games/{gid}/content/checklist", params={"settings": st, "lang": lang})


def test_checklist_202_200_schema_and_drops_unsourced(world, db):
    from rulesapp import schemas_api as S
    from rulesapp.content import checklist
    app, c, gid, calls, _ = world
    r = _checklist_get(c, gid, 3)
    assert r.status_code == 202 and r.json()["kind"] == "checklist" and r.json()["job_id"]
    assert not calls
    assert run_jobs() == 1
    r = _checklist_get(c, gid, 3)
    assert r.status_code == 200
    body = r.json()
    assert body["prompt_version"] == checklist.PROMPT_VERSION
    cc = S.ChecklistContent.model_validate(body["content"])
    assert cc.players is None and cc.document_ids == [P + "base"]
    assert 1 <= len(cc.items) <= 20
    assert all(i.has_source and i.document_id == P + "base" and 1 <= i.page <= 6 for i in cc.items)
    assert not any("unsupported" in i.text for i in cc.items)      # page 999 was not in the fragments -> dropped
    assert all(call[1] != "llama" and call[0] != "cerebras" for call in calls)
    assert "3 players" not in calls[0][2][0]["content"] and "GENERAL" in calls[0][2][0]["content"]
    assert estimate_tokens(calls[0][2]) + calls[0][3] <= 16000
    for _ in range(2):
        assert _checklist_get(c, gid, 3).status_code == 200
    assert len(calls) == 1                                           # cache


def test_checklist_ignores_players_in_key(world, db):
    app, c, gid, calls, _ = world
    k3, _ = service.resolve(db, gid, "checklist", [], {"players": 3}, "uk")
    k4, _ = service.resolve(db, gid, "checklist", [], {"players": 4}, "uk")
    kn, _ = service.resolve(db, gid, "checklist", [], {}, "uk")
    assert k3 == k4 == kn
    assert _checklist_get(c, gid, 3).status_code == 202
    run_jobs()
    assert _checklist_get(c, gid, 3).status_code == 200
    assert _checklist_get(c, gid, 4).status_code == 200              # same cache entry
    assert len(calls) == 1


def test_checklist_validate_sources_drops_items():
    from rulesapp.content import checklist
    from rulesapp.qa.retrieval import RetrievedChunk
    sent = [RetrievedChunk("c1", "d", [2, 3], "Setup", "t", None, 10)]
    raw = checklist.LLMChecklist(items=[
        checklist.LLMItem(text="ok", document_id="d", page=3),
        checklist.LLMItem(text="wrong page", document_id="d", page=9),
        checklist.LLMItem(text="no source"),
        checklist.LLMItem(text="other doc", document_id="x", page=2)])
    out = checklist.validate_sources(raw, sent, ["d"])
    assert [i.text for i in out.items] == ["ok"] and out.players is None


def test_overview_fake_quotes_verified_or_null(world, db, tmp_path):
    """Fake LLM: paragraph 2 has an invented quote -> quote null (paragraph kept); others verified."""
    content, _, _ = overview.generate_overview(db, world[4], world[2], [], "uk", embed=fake_embed, rerank=fake_rerank,
                                               qdrant=service.PROVIDERS["qdrant"])
    qs = [p.quote for p in content.paragraphs]
    assert len(qs) == 5 and qs[1] is None and all(q for i, q in enumerate(qs) if i != 1 and content.paragraphs[i].sources)
    assert all(p.text for p in content.paragraphs)


def test_overview_validate_sources_quote_page_fixed(world, db):
    ch = [overview.retrieval.RetrievedChunk("c1", P + "base", [3, 4], "Intro", "Each player starts with two roads.",
                                           None, 10)]
    raw = overview.LLMOverview(paragraphs=[
        overview.LLMParagraph(text="a", document_id=P + "base", page=1, quote="starts with two roads"),
        overview.LLMParagraph(text="b", document_id=P + "base", page=2, quote="a made up sentence about dragons")])
    out = overview.validate_sources(db, raw, [P + "base"], ch)
    assert out.paragraphs[0].quote == "starts with two roads" and out.paragraphs[0].sources[0].page == 3
    assert out.paragraphs[1].quote is None and out.paragraphs[1].sources[0].page == 2

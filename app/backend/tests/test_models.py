import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from rulesapp import models as m
from rulesapp.config import REPO_ROOT, get_settings
from rulesapp.db import Base, get_engine

BACKEND = REPO_ROOT / "app" / "backend"
TABLES = {"games", "documents", "game_documents", "chunks", "jobs", "content",
          "conversations", "messages", "feedback", "corrections",
          "users", "user_sessions", "user_games", "user_state"}


def _alembic_cfg():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.cmd_opts = type("O", (), {"x": ["url=" + get_settings().TEST_DATABASE_URL]})()
    return cfg


def _reset(engine):
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))


@pytest.fixture(scope="module")
def engine():
    e = get_engine(get_settings().TEST_DATABASE_URL)
    _reset(e)
    command.upgrade(_alembic_cfg(), "head")
    yield e
    _reset(e)


@pytest.fixture
def s(engine):
    """Session inside an outer transaction that is rolled back after each test."""
    conn = engine.connect()
    tx = conn.begin()
    sess = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    yield sess
    sess.close()
    tx.rollback()
    conn.close()


def _doc(id, title="D", **kw):
    return m.Document(id=id, title=title, **kw)


def _game(slug="g", **kw):
    return m.Game(slug=slug, title=slug, **kw)


def test_alembic_upgrade_creates_all_tables_and_downgrade(engine):
    assert TABLES <= set(inspect(engine).get_table_names())
    assert TABLES <= set(Base.metadata.tables)
    cfg = _alembic_cfg()
    command.downgrade(cfg, "0001")
    assert not (TABLES & set(inspect(engine).get_table_names()))
    command.upgrade(cfg, "head")
    assert TABLES <= set(inspect(engine).get_table_names())


def test_game_document_defaults_and_jsonb(s):
    d = _doc("d1", evidence_ok=True, evidence_quote="q")
    g = _game(profile_json={"players": {"min": 2, "max": 4}}, base_document=d)
    s.add_all([d, g])
    s.flush()
    s.refresh(g)
    s.refresh(d)
    assert g.status == m.GameStatus.new and g.created_at is not None
    assert g.profile_json["players"]["max"] == 4
    assert d.kind == m.DocKind.unknown and d.status == m.DocStatus.new and d.is_scan is False
    assert g.base_document_id == "d1"


def test_many_to_many_intrigue_in_two_games(s):
    dom, intr = _doc("dom"), _doc("intr", kind=m.DocKind.standalone_compatible)
    g1, g2 = _game("dominion"), _game("intrigue")
    g1.game_documents = [m.GameDocument(document=dom, role=m.DocRole.base),
                         m.GameDocument(document=intr, role=m.DocRole.compatible)]
    g2.game_documents = [m.GameDocument(document=intr, role=m.DocRole.base)]
    s.add_all([g1, g2])
    s.flush()
    s.expire_all()
    assert {x.id for x in g1.documents} == {"dom", "intr"}
    assert {x.slug for x in intr.games} == {"dominion", "intrigue"}
    roles = {(gd.game_id == g1.id, gd.role) for gd in intr.game_documents}
    assert roles == {(True, m.DocRole.compatible), (False, m.DocRole.base)}


def test_game_documents_pk_unique(s):
    d, g = _doc("d"), _game()
    s.add_all([d, g, m.GameDocument(game=g, document=d, role=m.DocRole.base)])
    s.flush()
    with pytest.raises(IntegrityError):
        with s.begin_nested():
            s.add(m.GameDocument(game_id=g.id, document_id="d", role=m.DocRole.unknown))
            s.flush()


def test_chunks_and_document_cascade(s):
    d = _doc("d")
    d.chunks = [m.Chunk(id="c1", method="structural", pages=[1, 2], section_path="A > B", text="t", tokens=5)]
    d.corrections = [m.Correction(field="kind", old_value="unknown", new_value="expansion")]
    g = _game()
    g.game_documents = [m.GameDocument(document=d, role=m.DocRole.base)]
    s.add_all([d, g])
    s.flush()
    s.expire_all()
    assert s.get(m.Chunk, "c1").pages == [1, 2]
    s.delete(d)
    s.flush()
    assert s.query(m.Chunk).count() == 0 and s.query(m.Correction).count() == 0
    assert s.query(m.GameDocument).count() == 0
    assert s.query(m.Game).count() == 1


def test_game_delete_cascades_everything(s):
    d = _doc("d")
    g = _game()
    g.game_documents = [m.GameDocument(document=d, role=m.DocRole.base)]
    g.jobs = [m.Job(id="j1", type=m.JobType.prepare_game, params_json={"x": 1})]
    g.contents = [m.Content(kind=m.ContentKind.quiz, cache_key="k", lang="en", json={"q": []})]
    conv = m.Conversation(documents_key="d")
    msg = m.Message(role=m.MessageRole.assistant, text="a", answer_json={"citations": []})
    msg.feedback = [m.Feedback(value=1, comment="ok")]
    conv.messages = [m.Message(role=m.MessageRole.user, text="q"), msg]
    g.conversations = [conv]
    s.add(g)
    s.flush()
    s.expire_all()
    assert [x.role for x in conv.messages] == [m.MessageRole.user, m.MessageRole.assistant]
    j = s.get(m.Job, "j1")
    assert j.status == m.JobState.queued and j.progress == 0 and j.updated_at is not None
    assert msg.fallback_used is False
    s.delete(g)
    s.flush()
    for model in (m.GameDocument, m.Job, m.Content, m.Conversation, m.Message, m.Feedback):
        assert s.query(model).count() == 0, model
    assert s.get(m.Document, "d") is not None


def test_content_cache_key_unique(s):
    g = _game()
    s.add(g)
    s.flush()
    s.add(m.Content(game_id=g.id, kind=m.ContentKind.overview, cache_key="same", lang="en", json={}))
    s.flush()
    with pytest.raises(IntegrityError):
        with s.begin_nested():
            s.add(m.Content(game_id=g.id, kind=m.ContentKind.quiz, cache_key="same", lang="uk", json={}))
            s.flush()


def test_constraints(s):
    g = _game()
    s.add(g)
    s.flush()
    for bad in (m.Job(id="j", type=m.JobType.classify, game_id=g.id, progress=101),):
        with pytest.raises(IntegrityError):
            with s.begin_nested():
                s.add(bad)
                s.flush()
    with pytest.raises(IntegrityError):  # slug unique
        with s.begin_nested():
            s.add(_game())
            s.flush()
    with pytest.raises(IntegrityError):  # enum check constraint
        with s.begin_nested():
            s.execute(text("INSERT INTO documents (id,title,kind,is_scan,status) VALUES ('x','t','bogus',false,'new')"))
    conv = m.Conversation(game_id=g.id, documents_key="k")
    msg = m.Message(role=m.MessageRole.user, text="q")
    conv.messages = [msg]
    s.add(conv)
    s.flush()
    with pytest.raises(IntegrityError):  # feedback value must be +-1
        with s.begin_nested():
            s.add(m.Feedback(message_id=msg.id, value=0))
            s.flush()


def test_migration_0006_chunk_bbox_up_down(engine):
    cfg = _alembic_cfg()
    cols = lambda: {c["name"] for c in inspect(engine).get_columns("chunks")}  # noqa: E731
    assert "bbox" in cols()
    command.downgrade(cfg, "0005")
    assert "bbox" not in cols()
    command.upgrade(cfg, "head")
    assert "bbox" in cols()

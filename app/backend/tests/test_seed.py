import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from rulesapp import models as m
from rulesapp import seed as sd
from rulesapp.db import Base, get_engine

pytestmark = pytest.mark.skipif(not sd.REGISTRY.exists(), reason="data/registry.jsonl not available")


@pytest.fixture()
def db():
    eng = get_engine()
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    Base.metadata.create_all(eng)
    with Session(eng, expire_on_commit=False) as s:
        yield s


def test_seed_counts_and_grouping_match_registry(db):
    res = sd.seed(db)
    assert res["documents"] == 51
    assert res["games"] == 5
    rows = sd._read_jsonl(sd.REGISTRY)
    for name in sd.PILOT_GAMES:
        g = db.query(m.Game).filter_by(slug=sd.slugify(name)).one()
        assert g.status == m.GameStatus.new
        in_db = {gd.document_id for gd in g.game_documents}
        assert in_db == {r["id"] for r in rows if r["game"] == name}
        assert g.base_document_id == {gd.document_id for gd in g.game_documents if gd.role == m.DocRole.base}.pop()
    roles = {gd.document_id: gd.role for gd in db.query(m.GameDocument)}
    assert roles["dominion-intrigue"] == m.DocRole.compatible
    assert roles["dominion-seaside"] == m.DocRole.expansion
    assert roles["wingspan-automa"] == m.DocRole.appendix
    # random docs have no links and unknown kind
    assert db.get(m.Document, "troyes-dice").kind == m.DocKind.unknown
    assert not db.get(m.Document, "troyes-dice").game_documents
    d = db.get(m.Document, "catan-seafarers")
    assert d.classified_by == "seed:pilot" and d.evidence_ok is True and d.evidence_quote
    assert d.base_document_id == "catan"
    assert db.get(m.Document, "7-wonders-leaders").base_document_id is None  # base not in registry


def test_seed_idempotent_and_keeps_user_classification(db):
    first = sd.seed(db)
    doc = db.get(m.Document, "troyes-dice")
    doc.kind, doc.classified_by = m.DocKind.expansion, "user"
    db.commit()
    assert sd.seed(db) == first
    assert db.get(m.Document, "troyes-dice").kind == m.DocKind.expansion

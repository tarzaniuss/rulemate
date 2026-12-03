import pytest
from pydantic import ValidationError

from ragrules.schemas import Block, Chunk, Document, Edge, Evidence, Question, RunResult


def test_document_roundtrip():
    d = Document(id="d1", game="Wingspan", title="Rules", kind="standalone", language="en",
                 source_url="https://x", sha256="ab", pages=12)
    assert Document.model_validate_json(d.model_dump_json()) == d


def test_document_bad_kind():
    with pytest.raises(ValidationError):
        Document(id="d1", game="g", title="t", kind="dlc", language="en", source_url="u", sha256="s", pages=1)


def test_block_bbox_and_region():
    b = Block(id="b1", document_id="d1", page=1, bbox=(0, 0, 10, 10), text="Hi", region="title",
              header_level=1, parser="textlayer", order=0)
    assert b.section_path == []
    with pytest.raises(ValidationError):
        Block(id="b", document_id="d", page=1, bbox=(10, 0, 0, 10), text="", region="text", parser="p", order=0)
    with pytest.raises(ValidationError):
        Block(id="b", document_id="d", page=0, bbox=(0, 0, 1, 1), text="", region="text", parser="p", order=0)
    with pytest.raises(ValidationError):
        Block(id="b", document_id="d", page=1, bbox=(0, 0, 1, 1), text="", region="footnote", parser="p", order=0)


def test_chunk_edge_question_runresult():
    Chunk(id="c1", document_id="d1", method="fixed", block_ids=["b1"], pages=[1], text="x")
    Edge(src_chunk_id="c1", dst_chunk_id="c2", type="exception_of", source="llm", evidence="q")
    with pytest.raises(ValidationError):
        Edge(src_chunk_id="c1", dst_chunk_id="c2", type="sibling", source="rule", evidence="")
    q = Question(id="q1", game="Catan", text="?", language="uk", qtype="ukrainian",
                 evidence=[Evidence(document_id="d1", page=3, quote="abc")],
                 reference_answer="a", author="human")
    assert q.evidence[0].page == 3
    r = RunResult(run_id="r", config_hash="h", question_id="q1", retrieved_chunk_ids=[],
                  context_tokens=0, latency_s=0.1)
    assert r.created_at.tzinfo is not None


def test_question_source_url_optional():
    q = Question(id="q1", game="Catan", text="Can I trade on my first turn?", language="en",
                 qtype="fact", reference_answer="...", author="human")
    assert q.source_url is None
    q2 = q.model_copy(update={"source_url": "https://boardgamegeek.com/thread/1"})
    assert Question.model_validate(q2.model_dump()).source_url.startswith("https://")
    assert q.scope is None
    q3 = q.model_copy(update={"scope": ["catan", "catan-seafarers"]})
    assert Question.model_validate(q3.model_dump()).scope == ["catan", "catan-seafarers"]

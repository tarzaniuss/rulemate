import fitz

import pytest
from pydantic import ValidationError
from pathlib import Path

from ragrules.corpus import api, registry
from ragrules.corpus.registry import RegistryEntry, load_registry
from ragrules.schemas import Document
from ragrules.corpus.download import download_pdf, sha256_file
from ragrules.corpus.inspect import detect_language, inspect_pdf

PAYLOAD = {"results": [
    {"id": "catan", "name": "Catan Rulebook", "link": "https://cdn/x/catan.pdf", "language": "en"},
    {"id": "catan-seafarers", "name": "Seafarers", "link": "https://cdn/x/sf.pdf", "language": "en"},
    {"name": "no id"},
]}


class FakeResp:
    def __init__(self, status=200, json_data=None, content=b""):
        self.status_code, self._j, self.content = status, json_data, content

    def json(self):
        return self._j

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        return self.responses.pop(0)


def fast(monkeypatch):
    monkeypatch.setattr(api, "throttle", lambda: None)
    monkeypatch.setattr(api.time, "sleep", lambda s: None)


def test_parse_results():
    es = api.parse_results(PAYLOAD)
    assert [e.api_id for e in es] == ["catan", "catan-seafarers"]
    assert es[1].pdf_url == "https://cdn/x/sf.pdf" and es[0].api_language == "en"


def test_get_exact_id_and_retry_on_5xx(monkeypatch):
    fast(monkeypatch)
    s = FakeSession([FakeResp(503), FakeResp(200, PAYLOAD)])
    e = api.get("catan-seafarers", session=s)
    assert e.title == "Seafarers" and len(s.calls) == 2
    assert s.calls[0][1]["params"] == {"search": "catan-seafarers"}
    assert api.get("nope", session=FakeSession([FakeResp(200, PAYLOAD)])) is None


def make_pdf(path, pages):
    d = fitz.open()
    for t in pages:
        p = d.new_page()
        if t:
            p.insert_text((50, 100), t)
    d.save(path)
    d.close()


def test_download_skips_when_hash_matches(tmp_path, monkeypatch):
    fast(monkeypatch)
    src = tmp_path / "src.pdf"
    make_pdf(src, ["hello world " * 10])
    data = src.read_bytes()
    s = FakeSession([FakeResp(200, content=data)])
    pdf_dir = tmp_path / "pdfs"
    path, sha, dl = download_pdf("u", "doc", pdf_dir, None, session=s)
    assert dl and sha == sha256_file(path) and len(s.calls) == 1
    s2 = FakeSession([])
    path2, sha2, dl2 = download_pdf("u", "doc", pdf_dir, sha, session=s2)
    assert not dl2 and sha2 == sha and s2.calls == []


def test_scan_detection(tmp_path):
    text = "This is a normal page of rules text. " * 5
    make_pdf(tmp_path / "txt.pdf", [text] * 3)
    make_pdf(tmp_path / "scan.pdf", [text, "", "", ""])
    r1, r2 = inspect_pdf(tmp_path / "txt.pdf"), inspect_pdf(tmp_path / "scan.pdf")
    assert r1["pages"] == 3 and not r1["is_scan"]
    assert r2["pages"] == 4 and r2["is_scan"]


def test_language_detection():
    assert detect_language("Each player takes turns rolling the dice and collecting resources from the board.") == "en"
    assert detect_language("Кожен гравець по черзі кидає кубики і збирає ресурси з ігрового поля.") == "uk"
    assert detect_language("hi") == "unknown"


GOOD = dict(id="a", game="G", title="T", kind="standalone", language="en", source_url="u",
            sha256="abc", pages=3, group="main")
REAL_REG = Path(__file__).resolve().parents[1] / "data" / "registry.jsonl"


def test_entry_rejects_unknown_kind():
    with pytest.raises(ValidationError):
        RegistryEntry(**{**GOOD, "kind": "unknown"})


def test_entry_accepts_none_kind_and_to_document():
    e = RegistryEntry(**{**GOOD, "kind": None})
    assert e.kind is None
    with pytest.raises(ValueError):
        e.to_document()
    d = RegistryEntry(**GOOD).to_document()
    assert type(d) is Document and d.kind == "standalone" and d.pages == 3


def test_entry_error_row_without_sha():
    e = RegistryEntry(id="b", game="G", title="T", group="random", error="boom")
    assert e.sha256 == "" and e.pages == 0
    with pytest.raises(ValueError):
        RegistryEntry(**{**GOOD, "error": "boom"}).to_document()


def test_entry_no_error_requires_sha_pages_language():
    with pytest.raises(ValidationError):
        RegistryEntry(id="b", game="G", title="T", group="random", kind=None)
    with pytest.raises(ValidationError):
        RegistryEntry(**{**GOOD, "pages": 0})
    with pytest.raises(ValidationError):
        RegistryEntry(**{**GOOD, "language": ""})


def test_registry_upsert(tmp_path):
    p = tmp_path / "registry.jsonl"
    registry.upsert(p, {**GOOD, "id": "a", "pages": 1})
    registry.upsert(p, {**GOOD, "id": "b", "pages": 2, "kind": None})
    registry.upsert(p, {**GOOD, "id": "a", "pages": 9, "error": None})
    rows = registry.load(p)
    assert list(rows) == ["a", "b"] and rows["a"].pages == 9
    assert len(p.read_text(encoding="utf-8").splitlines()) == 2
    assert [e.id for e in load_registry(p)] == ["a", "b"]
    with pytest.raises(ValidationError):
        registry.upsert(p, {**GOOD, "id": "c", "kind": "unknown"})


@pytest.mark.skipif(not REAL_REG.exists(), reason="no data/registry.jsonl")
def test_real_registry_valid():
    assert len(load_registry(REAL_REG)) == 51

import importlib.util
import json
from pathlib import Path

import pymupdf
import pytest

from ragrules.eval.parse_coverage import page_coverage, summarize
from ragrules.schemas import Block

ROOT = Path(__file__).resolve().parents[1]


def blk(text, region="text", i=0):
    return Block(id=f"d:p1:b{i}", document_id="d", page=1, bbox=(0, 0, 1, 1), text=text,
                 region=region, header_level=None, section_path=[], parser="t", order=i)


def test_perfect():
    c = page_coverage("a b c d".split(), [blk("A b, c"), blk("d", i=1)])
    assert c["lost"] == 0 and c["invented"] == 0 and c["lost_pct"] == 0
    assert not c["empty_page"]


def test_repeated_words_multiset():
    # reference has "the" 3 times, blocks only 1 -> 2 lost
    c = page_coverage("the the the cat".split(), [blk("the cat")])
    assert c["lost"] == 2 and c["lost_pct"] == 50.0
    # blocks have extra "the" -> invented
    c = page_coverage("the cat".split(), [blk("the the the cat")])
    assert c["invented"] == 2 and c["lost"] == 0 and c["invented_pct"] == 100.0


def test_lost_and_invented():
    c = page_coverage("a b c d".split(), [blk("a b x y z")])
    assert c["lost"] == 2 and c["invented"] == 3
    assert c["lost_pct"] == 50.0 and c["invented_pct"] == 75.0


def test_picture_words_not_lost():
    c = page_coverage("a b c d".split(), [blk("a b"), blk("c d", "picture", 1)])
    assert c["lost"] == 0 and c["in_pictures"] == 2 and c["picture_pct"] == 50.0
    assert c["invented"] == 0
    # picture words not in reference are not invented
    c = page_coverage("a".split(), [blk("a"), blk("zzz", "picture", 1)])
    assert c["invented"] == 0 and c["in_pictures"] == 0
    # text already found in text blocks is not double counted as picture
    c = page_coverage("a b".split(), [blk("a b"), blk("a b", "picture", 1)])
    assert c["in_pictures"] == 0 and c["lost"] == 0


def test_header_footer_count():
    c = page_coverage("a b c".split(), [blk("a b c"), blk("page 3", "header_footer", 1)])
    assert c["header_footer_words"] == 2 and c["invented"] == 2


def test_empty_page():
    c = page_coverage([], [blk("x")])
    assert c["empty_page"] and c["ref_words"] == 0 and c["lost_pct"] is None
    c = page_coverage([], [])
    assert c["empty_page"]


def _row(lost_pct, ref=100, lat=1.0, empty=False, error=None, pic=0, inv=0):
    if error:
        return {"error": error, "latency_s": lat}
    if empty:
        return {"error": None, "empty_page": True, "ref_words": 0, "lost": 0, "invented": 0,
                "in_pictures": 0, "lost_pct": None, "latency_s": lat}
    return {"error": None, "empty_page": False, "ref_words": ref, "lost": lost_pct * ref / 100,
            "invented": inv, "in_pictures": pic, "lost_pct": lost_pct, "latency_s": lat}


def test_summarize():
    rows = [_row(0.0, lat=1), _row(1.0, lat=2), _row(10.0, lat=3), _row(0, empty=True, lat=0),
            _row(0, error="boom", lat=4)]
    s = summarize(rows)
    assert s["pages"] == 5 and s["failures"] == 1 and s["empty_pages"] == 1
    assert s["scored_pages"] == 3
    assert s["lost_pct_mean"] == pytest.approx(11 / 3)
    assert s["lost_pct_median"] == 1.0
    assert s["share_pages_lost_le_1pct"] == pytest.approx(2 / 3)
    assert s["share_pages_lost_le_1pct_all"] == pytest.approx(2 / 4)  # 4 = scored + failed, empty excluded
    assert s["lost_total_pct"] == pytest.approx(11 / 3)
    assert s["sec_per_page_mean"] == pytest.approx(2.0)
    assert s["sec_per_page_p95"] == pytest.approx(3.8)  # over [0,1,2,3,4]


def test_summarize_empty():
    s = summarize([])
    assert s["pages"] == 0 and s["lost_pct_mean"] is None


# ---- integration: scripts/run_parse.py ----

def _load_script():
    spec = importlib.util.spec_from_file_location("run_parse", ROOT / "scripts" / "run_parse.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def setup(tmp_path):
    pdf = tmp_path / "syn.pdf"
    doc = pymupdf.open()
    for t in ("Alpha beta gamma", "Delta epsilon zeta eta"):
        pg = doc.new_page()
        pg.insert_text((50, 80), t)
    doc.new_page()  # empty page
    doc.save(pdf)
    scan = tmp_path / "scan.pdf"
    d2 = pymupdf.open()
    d2.new_page()
    d2.save(scan)
    reg = tmp_path / "registry.jsonl"
    base = dict(game="G", title="T", kind="standalone", language="en", source_url="u", sha256="s",
                pages=1, group="main")
    rows = [{**base, "id": "syn", "local_path": str(pdf), "is_scan": False, "error": None},
            {**base, "id": "scan", "local_path": str(scan), "is_scan": True, "error": None},
            {**base, "id": "bad", "local_path": str(scan), "is_scan": False, "error": "x"}]
    reg.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return reg, tmp_path / "out"


def test_run_parse_and_resume(setup):
    rp = _load_script()
    reg, out = setup
    args = ["--parser", "textlayer", "--registry", str(reg), "--out", str(out)]
    assert rp.main(args) == 0
    lines = (out / "results.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(x) for x in lines]
    assert len(rows) == 3 and {r["document_id"] for r in rows} == {"syn"}
    assert all(r["error"] is None for r in rows)
    assert [r["empty_page"] for r in rows] == [False, False, True]
    assert all(r["lost_pct"] == 0 for r in rows[:2])
    assert (out / "blocks" / "syn.jsonl").exists()
    assert (out / "summary.md").exists() and (out / "config.yaml").exists()
    # rerun does not duplicate
    assert rp.main(args) == 0
    assert len((out / "results.jsonl").read_text(encoding="utf-8").splitlines()) == 3


def test_run_parse_resume_drops_partial(setup):
    rp = _load_script()
    reg, out = setup
    out.mkdir()
    partial = {"run_id": "x", "parser": "textlayer", "document_id": "syn", "page": 1, "error": None}
    (out / "results.jsonl").write_text(json.dumps(partial) + "\n", encoding="utf-8")
    rp.main(["--parser", "textlayer", "--registry", str(reg), "--out", str(out)])
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 3


def test_run_parse_catches_failure(setup, monkeypatch):
    rp = _load_script()
    reg, out = setup

    class Boom:
        name = "boom"

        def parse(self, pdf, doc_id, pages=None):
            raise RuntimeError("kaput")

    monkeypatch.setattr(rp, "get_parser", lambda n: Boom())
    assert rp.main(["--parser", "boom", "--registry", str(reg), "--out", str(out)]) == 0
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 3 and all("kaput" in r["error"] for r in rows)


def test_run_parse_whole_doc(setup):
    rp = _load_script()
    reg, out = setup
    assert rp.main(["--parser", "textlayer", "--registry", str(reg), "--out", str(out),
                    "--whole-doc"]) == 0
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["page"] for r in rows] == [1, 2, 3]
    assert all(r["latency_mode"] == "whole_doc_avg" and r["error"] is None for r in rows)
    assert len({r["latency_s"] for r in rows}) == 1
    assert all(r["lost_pct"] == 0 for r in rows[:2])
    assert (out / "blocks" / "syn.jsonl").exists()


def test_run_parse_whole_doc_failure(setup, monkeypatch):
    rp = _load_script()
    reg, out = setup

    class Fail:
        name = "fail"
        last_failures = [0]

        def parse(self, pdf, doc_id, pages=None):
            return []

    monkeypatch.setattr(rp, "get_parser", lambda n: Fail())
    rp.main(["--parser", "fail", "--registry", str(reg), "--out", str(out), "--whole-doc"])
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 3 and all(r["error"] for r in rows)


# ---- retry flags ----

def _two_doc_setup(tmp_path):
    out = tmp_path / "out"
    rows = []
    base = dict(game="G", title="T", kind="standalone", language="en", source_url="u", sha256="s",
                pages=1, group="main", is_scan=False, error=None)
    for name, words in (("a", ("Alpha beta", "Gamma delta")), ("b", ("Eta theta", "Iota kappa"))):
        pdf = tmp_path / f"{name}.pdf"
        doc = pymupdf.open()
        for t in words:
            doc.new_page().insert_text((50, 80), t)
        doc.save(pdf)
        rows.append({**base, "id": name, "local_path": str(pdf)})
    reg = tmp_path / "registry.jsonl"
    reg.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return reg, out


def _lines(out):
    return (out / "results.jsonl").read_text(encoding="utf-8").splitlines()


def _retry_base(tmp_path):
    rp = _load_script()
    reg, out = _two_doc_setup(tmp_path)
    args = ["--parser", "textlayer", "--registry", str(reg), "--out", str(out)]
    assert rp.main(args) == 0
    lines = _lines(out)
    assert len(lines) == 4
    new = []
    for ln in lines:
        r = json.loads(ln)
        if r["document_id"] == "a":
            if r["page"] == 2:
                r["error"] = "TypeError: boom"
            ln = json.dumps(r, ensure_ascii=False)
        new.append(ln)
    (out / "results.jsonl").write_text("\n".join(new) + "\n", encoding="utf-8")
    return rp, args, out, [ln for ln in new if json.loads(ln)["document_id"] == "b"]


def test_retry_failed(tmp_path):
    import yaml
    rp, args, out, b_lines = _retry_base(tmp_path)
    assert rp.main(args + ["--retry-failed", "--retry-reason", "fix"]) == 0
    lines = _lines(out)
    rows = [json.loads(x) for x in lines]
    assert len(rows) == 4 and all(r["error"] is None for r in rows)
    assert [ln for ln in lines if json.loads(ln)["document_id"] == "b"] == b_lines
    assert sum(r["document_id"] == "a" for r in rows) == 2
    assert (out / "results.prev.jsonl").exists()
    cfg = yaml.safe_load((out / "config.yaml").read_text(encoding="utf-8"))
    assert cfg["retries"][0]["docs"] == ["a"] and cfg["retries"][0]["reason"] == "fix"
    # nothing failed anymore: a second retry-failed is a no-op
    assert rp.main(args + ["--retry-failed"]) == 0
    assert len(_lines(out)) == 4


def test_retry_docs_and_whole_doc(tmp_path):
    rp, args, out, b_lines = _retry_base(tmp_path)
    assert rp.main(args + ["--retry-docs", "a", "--whole-doc"]) == 0
    lines = _lines(out)
    rows = [json.loads(x) for x in lines]
    assert len(rows) == 4
    assert [ln for ln in lines if json.loads(ln)["document_id"] == "b"] == b_lines
    assert {r["latency_mode"] for r in rows if r["document_id"] == "a"} == {"whole_doc_avg"}
    assert rp.main(args + ["--retry-docs", "b", "--retry-failed"]) == 0
    rows = [json.loads(x) for x in _lines(out)]
    assert len(rows) == 4 and {r["document_id"] for r in rows} == {"a", "b"}


# --- two reference variants, duplicates ---
def _blk(text, region="text"):
    from ragrules.schemas import Block
    return Block(id="x", document_id="d", page=1, bbox=(0, 0, 1, 1), text=text, region=region,
                 header_level=None, section_path=[], parser="t", order=0)


def test_duplicate_does_not_reduce_lost():
    ref = ["a", "b", "c"]
    base = page_coverage(ref, [_blk("a b")])
    dup = page_coverage(ref, [_blk("a b a a b b")])  # many copies of present words
    assert base["lost"] == dup["lost"] == 1
    assert dup["invented"] == 4 and dup["invented_dup"] == 4 and dup["invented_new"] == 0
    assert base["invented"] == 0


def test_invented_new_vs_dup():
    r = page_coverage(["a", "b"], [_blk("a a z b")])
    assert (r["invented"], r["invented_dup"], r["invented_new"]) == (2, 1, 1)
    assert r["output_words"] == 4


def test_content_reference_filters_small_and_rotated():
    from ragrules.eval.parse_coverage import content_reference_words
    d = {"blocks": [{"type": 0, "lines": [
        {"dir": (1.0, 0.0), "spans": [{"text": "Hello ", "size": 10}, {"text": "tiny", "size": 3.0}]},
        {"dir": (0.0, -1.0), "spans": [{"text": "rotated words", "size": 10}]},
        {"dir": (0.99, 0.1), "spans": [{"text": "slightly tilted", "size": 10}]},
    ]}, {"type": 1}]}
    assert content_reference_words(d) == ["hello", "slightly", "tilted"]


def test_content_reference_real_pdf_is_subset_of_full():
    import pymupdf
    from ragrules.textnorm import words
    from collections import Counter
    from ragrules.eval.parse_coverage import content_reference_words
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_text((72, 100), "Normal text here", fontsize=11)
    pg.insert_text((72, 200), "rotated bit", fontsize=11, rotate=90)
    full = Counter(words(pg.get_text("text")))
    cont = Counter(content_reference_words(pg.get_text("dict")))
    assert not (cont - full)
    assert cont["rotated"] == 0 and cont["normal"] == 1

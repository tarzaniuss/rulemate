"""Helpers of scripts/p8_explain_v2_gain.py (synthetic data)."""
import importlib.util
import sys
from pathlib import Path

from ragrules.chunking.structural import chunk_blocks
from ragrules.schemas import Block

_p = Path(__file__).resolve().parents[1] / "scripts" / "p8_explain_v2_gain.py"
_s = importlib.util.spec_from_file_location("p8_explain_v2_gain", _p)
ex = importlib.util.module_from_spec(_s)
sys.modules["p8_explain_v2_gain"] = ex
_s.loader.exec_module(ex)


def blk(page, order, text="word " * 20, region="text"):
    return Block(id=f"d:p{page}:b{order}", document_id="d", page=page, bbox=(0, 0, 1, 1), text=text.strip(),
                 region=region, parser="t", order=order)


def test_renumber_makes_chunks_single_page():
    # per-page order (restarts on every page), as in the stored v1 blocks
    bl = [blk(p, o, f"p{p}o{o} " + "w " * 40) for p in (1, 2, 3) for o in range(3)]
    raw = chunk_blocks(bl)
    fixed = chunk_blocks(ex.renumber_page_order(bl))
    # since T2.10f the chunker itself sorts by (page, order): raw and renumbered blocks give the same chunks
    assert [c.text for c in raw] == [c.text for c in fixed]
    assert max(len(c.pages) for c in fixed) <= 2        # only neighbouring pages at a boundary
    assert [b.order for b in ex.renumber_page_order(bl)] == list(range(9))


def test_apply_variant_rules():
    bl = [blk(1, 0), blk(1, 1, "Bonus cards", "picture"), blk(1, 2, "A B C", "picture")]
    dec = {bl[1].id: ("title", 2, True), bl[2].id: ("picture", None, True)}
    reg = lambda v: [b.region for b in ex.apply_variant(bl, dec, v)]  # noqa: E731
    assert reg("v1_pageorder") == ["text", "picture", "picture"]
    assert reg("pageorder+all_rules") == ["text", "title", "picture"]
    assert reg("pageorder+titles_as_text") == ["text", "text", "picture"]
    assert reg("pageorder+no_noise_filter") == ["text", "title", "text"]
    assert reg("pageorder+text_only") == ["text", "picture", "picture"]


def test_cause_and_class():
    assert ex.classify_cause(1.0, 1.0, False, 5, True) == "page_interleaving"
    assert ex.classify_cause(0.3, 0.9, False, 1, True) == "completeness"
    assert ex.classify_cause(0.9, 0.9, False, 1, True) == "structure"
    assert ex.classify_cause(0.9, 0.9, True, 1, False) == "section_path"
    assert ex.classify_cause(0.9, 0.9, True, 1, True) == "other"
    assert ex.fix_class(False, True) == "fixed" and ex.fix_class(True, False) == "broken"
    assert ex.fix_class(True, True) == "same_hit" and ex.fix_class(False, False) == "same_miss"

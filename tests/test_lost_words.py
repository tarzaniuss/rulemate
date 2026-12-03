from ragrules.eval.lost_words import locate_lost_words
from ragrules.eval.parse_coverage import page_coverage
from ragrules.schemas import Block


def blk(text, bbox, region="text"):
    return Block(id="x", document_id="d", page=1, bbox=bbox, text=text, region=region,
                 header_level=None, section_path=[], parser="t", order=0)


TOK = [("The", (0, 0, 10, 10)), ("cat,", (12, 0, 22, 10)), ("sat", (24, 0, 34, 10)),
       ("the", (0, 20, 10, 30)), ("dog", (12, 20, 22, 30)), ("--", (30, 20, 34, 30))]


def test_counts_match_page_coverage():
    blocks = [blk("the cat", (0, 0, 25, 12)), blk("dog", (0, 18, 25, 32)), blk("sat", (0, 50, 5, 60), "picture")]
    r = locate_lost_words(TOK, blocks)
    cov = page_coverage([w for t, _ in TOK for w in __import__("ragrules.textnorm", fromlist=["words"]).words(t)], blocks)
    assert r["ref_words"] == 5
    assert len(r["lost"]) == cov["lost"] == 1
    assert len(r["in_pictures"]) == cov["in_pictures"] == 1
    assert r["lost"] == [(0, 20, 10, 30)]  # second "the" has no unit left (the first one is taken by the upper block)


def test_position_preferred_and_nothing_lost():
    blocks = [blk("the cat sat", (0, 0, 40, 12)), blk("the dog", (0, 18, 40, 32))]
    r = locate_lost_words(TOK, blocks)
    assert r["lost"] == [] and len(r["found"]) == 5


def test_no_blocks_everything_lost():
    r = locate_lost_words(TOK, [])
    assert len(r["lost"]) == 5

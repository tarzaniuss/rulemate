from ragrules.chunking.fixed import fixed_chunks
from ragrules.chunking.structural import est_tokens
from ragrules.schemas import Block


def blk(page, i, n, start, region="text"):
    return Block(id=f"d:x:p{page}:b{i}", document_id="d", page=page, bbox=(0, 0, 1, 1),
                 text=" ".join(f"w{start + k}" for k in range(n)), region=region, header_level=None,
                 section_path=["S"], parser="x", order=page * 10 + i)


def test_size_overlap_pages():
    blocks = [blk(1, 0, 400, 0), blk(2, 0, 400, 400), blk(2, 1, 5, 800, "header_footer")]
    ch = fixed_chunks(blocks, 500, 50)
    assert est_tokens(ch[0].text) == 500                       # 375 words
    w0, w1 = ch[0].text.split(), ch[1].text.split()
    assert len(w0) == 375
    assert w0[-38:] == w1[:38]                                  # overlap 50 tokens = 38 words
    assert ch[0].pages == [1] and ch[1].pages == [1, 2]         # second chunk crosses the page border
    assert ch[0].block_ids == ["d:x:p1:b0"] and ch[1].block_ids == ["d:x:p1:b0", "d:x:p2:b0"]
    assert all(c.section_path == [] for c in ch)
    assert "w800" not in " ".join(c.text for c in ch)           # header_footer skipped
    assert ch[-1].text.split()[-1] == "w799"                    # tail covered, no empty tail chunk
    assert len(ch) == 3


def test_deterministic_ids():
    blocks = [blk(1, 0, 900, 0)]
    a, b = fixed_chunks(blocks), fixed_chunks(blocks)
    assert [c.id for c in a] == [c.id for c in b] == [f"d:fixed500:{i}" for i in range(len(a))]
    assert fixed_chunks([]) == []

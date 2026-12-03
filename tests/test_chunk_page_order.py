from ragrules.chunking.fixed import fixed_chunks
from ragrules.chunking.structural import chunk_blocks, pages_span_warnings, sort_blocks
from ragrules.schemas import Block


def _blocks(per_page_order=True, pages=6, per=4):
    out, n = [], 0
    for p in range(1, pages + 1):
        for j in range(per):
            out.append(Block(id=f"d:{n}", document_id="d", page=p, bbox=(0, 0, 1, 1),
                             text=" ".join(f"w{p}x{j}y{k}" for k in range(60)) + ".", region="text",
                             section_path=[], parser="t", order=j if per_page_order else n))
            n += 1
    return out


def test_sort_blocks_page_then_order_stable():
    bl = _blocks()
    assert [(b.page, b.order) for b in sort_blocks(bl)] == [(b.page, b.order) for b in bl]


def test_structural_no_page_mixing_with_restarting_order():
    chunks = chunk_blocks(_blocks(True))
    assert all(max(c.pages) - min(c.pages) <= 1 for c in chunks)
    assert not pages_span_warnings(chunks)


def test_fixed_no_page_mixing_with_restarting_order():
    chunks = fixed_chunks(_blocks(True), 100, 10)
    assert all(max(c.pages) - min(c.pages) <= 1 for c in chunks)


def test_global_and_restarting_order_give_same_chunks():
    a, b = _blocks(True), _blocks(False)
    for f in (chunk_blocks, lambda x: fixed_chunks(x, 100, 10)):
        ca, cb = f(a), f(b)
        assert [(c.id, c.block_ids, c.text) for c in ca] == [(c.id, c.block_ids, c.text) for c in cb]


def test_span_warning_detects_wide_chunk():
    from ragrules.schemas import Chunk
    c = Chunk(id="x", document_id="d", method="m", block_ids=[], pages=[1, 5], section_path=[], text="t")
    assert pages_span_warnings([c]) == [c]

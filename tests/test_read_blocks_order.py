from ragrules.parsing.base import normalize_order, read_blocks_jsonl, write_blocks_jsonl
from ragrules.schemas import Block


def B(i, page, order):
    return Block(id=f"d:p{page}:b{i}", document_id="d", page=page, bbox=(0, 0, 1, 1), text=f"t{i}",
                 region="text", header_level=None, section_path=[], parser="t", order=order)


def test_per_page_order_sorted_and_renumbered(tmp_path):
    bl = [B(0, 2, 1), B(1, 1, 1), B(2, 1, 0), B(3, 2, 0), B(4, 1, 1)]   # per-page order with a tie
    p = tmp_path / "b.jsonl"
    write_blocks_jsonl(bl, p)
    out = read_blocks_jsonl(p)
    assert [b.id for b in out] == ["d:p1:b2", "d:p1:b1", "d:p1:b4", "d:p2:b3", "d:p2:b0"]   # ties keep file order
    assert [b.order for b in out] == [0, 1, 2, 3, 4]
    assert "order\":0" in p.read_text(encoding="utf-8").splitlines()[2].replace(" ", "")  # file untouched


def test_unique_global_order_unchanged():
    bl = [B(i, 1 + i // 2, i) for i in range(6)]
    assert normalize_order(bl) == bl

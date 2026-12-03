"""Fixed-size chunking (control for the chunking method): sliding window over the document's words.

Size and overlap are in est. tokens (0.75 words per token, same estimate as structural.est_tokens),
i.e. 500/50 tokens = 375/38 words. Blocks are taken in reading order (sorted by (page, order)) (header_footer, picture and empty
blocks skipped, as in structural chunking). A chunk keeps the ids of all blocks it touches and all
pages it spans; section_path is empty on purpose (control: no structure). Ids are deterministic:
<doc>:fixed<size>:<index>.
"""
from __future__ import annotations

from ragrules.chunking.structural import SKIP_REGIONS, sort_blocks
from ragrules.schemas import Block, Chunk


def fixed_chunks(blocks: list[Block], size: int = 500, overlap: int = 50, method: str | None = None) -> list[Chunk]:
    if overlap >= size:
        raise ValueError("overlap must be < size")
    method = method or f"fixed{size}"
    blocks = sort_blocks(blocks)   # (page, order), stable: robust to per-page `order`
    toks: list[tuple[str, Block]] = []
    for b in blocks:
        if b.region in SKIP_REGIONS or not b.text.strip():
            continue
        toks += [(w, b) for w in b.text.split()]
    if not toks:
        return []
    doc = blocks[0].document_id
    win = max(1, int(round(size * 0.75)))
    step = max(1, win - int(round(overlap * 0.75)))
    chunks: list[Chunk] = []
    i = 0
    while i < len(toks):
        part = toks[i:i + win]
        ids: list[str] = []
        pages: set[int] = set()
        for _, b in part:
            if b.id not in ids:
                ids.append(b.id)
            pages.add(b.page)
        chunks.append(Chunk(id=f"{doc}:{method}:{len(chunks)}", document_id=doc, method=method, block_ids=ids,
                            pages=sorted(pages), section_path=[], text=" ".join(w for w, _ in part)))
        if i + win >= len(toks):
            break
        i += step
    return chunks

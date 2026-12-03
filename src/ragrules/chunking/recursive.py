"""Recursive chunking: paragraphs (blocks) -> sentences -> words, packed up to max_tokens (default 400).

Pieces are packed greedily in reading order (sorted by (page, order)); a block longer than the limit is split
at sentence ends, a sentence longer than the limit at word boundaries. No heading logic and no section_path
(control for the structural method). Packing to the maximum gives chunks mostly in 200-400 est. tokens;
a remainder before an oversize piece may be smaller (only a tiny final tail < min_tokens/2 is merged back).
Token estimate: structural.est_tokens (0.75 words per token). Ids: <doc>:recursive:<i>.
"""
from __future__ import annotations

from ragrules.chunking.sentences import split_sentences
from ragrules.chunking.structural import SKIP_REGIONS, est_tokens, sort_blocks
from ragrules.schemas import Block, Chunk


def _pieces(text: str, limit: int) -> list[str]:
    """Split one block into pieces each <= limit tokens (sentences, then words)."""
    if est_tokens(text) <= limit:
        return [text]
    out: list[str] = []
    for s in split_sentences(text):
        if est_tokens(s) <= limit:
            out.append(s)
        else:
            w = s.split()
            step = max(1, int(limit * 0.75))
            out += [" ".join(w[i:i + step]) for i in range(0, len(w), step)]
    return out


def recursive_chunks(blocks: list[Block], max_tokens: int = 400, min_tokens: int = 200,
                     method: str = "recursive") -> list[Chunk]:
    blocks = sort_blocks(blocks)
    if not blocks:
        return []
    doc = blocks[0].document_id
    units: list[tuple[str, Block]] = []
    for b in blocks:
        if b.region in SKIP_REGIONS or not b.text.strip():
            continue
        for p in _pieces(" ".join(b.text.split()), max_tokens):
            units.append((p, b))
    chunks: list[Chunk] = []
    cur: list[tuple[str, Block]] = []

    def flush():
        nonlocal cur
        if not cur:
            return
        ids: list[str] = []
        pages: set[int] = set()
        for _, b in cur:
            if b.id not in ids:
                ids.append(b.id)
            pages.add(b.page)
        chunks.append(Chunk(id=f"{doc}:{method}:{len(chunks)}", document_id=doc, method=method, block_ids=ids,
                            pages=sorted(pages), section_path=[], text="\n".join(t for t, _ in cur)))
        cur = []

    for t, b in units:
        if cur and est_tokens(" ".join(x for x, _ in cur) + " " + t) > max_tokens:
            flush()
        cur.append((t, b))
    flush()
    if len(chunks) >= 2 and est_tokens(chunks[-1].text) < min_tokens // 2 \
            and est_tokens(chunks[-2].text + " " + chunks[-1].text) <= max_tokens:
        z = chunks.pop()
        a = chunks[-1]
        chunks[-1] = a.model_copy(update={"text": a.text + "\n" + z.text,
                                          "block_ids": a.block_ids + [i for i in z.block_ids if i not in a.block_ids],
                                          "pages": sorted(set(a.pages) | set(z.pages))})
    return chunks

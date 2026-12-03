"""Parent-section expansion within a token budget (no LLM, no graph).

Core = the first `core_k` ranked chunks (whole). Then, for every core chunk in rank order, neighbouring chunks of the
SAME document and SAME first-level section (section_path[0]; chunks with an empty path have no siblings) are added,
nearest (by chunk index in the document) first, alternating between the core chunks, while they fit into the budget. Remaining budget is filled with the
next ranked chunks (rank order, stop at the first that does not fit). Chunks are never cut or duplicated."""
from __future__ import annotations

from ragrules.retrieve.budget import tok
from ragrules.schemas import Chunk


def expand_parent(ranked: list[Chunk], doc_chunks: dict[str, list[Chunk]], budget: int,
                  core_k: int = 2) -> tuple[list[Chunk], int]:
    sel: list[Chunk] = []
    seen: set[str] = set()
    total = 0

    def add(c: Chunk) -> bool:
        nonlocal total
        if c.id in seen:
            return True
        t = tok(c)
        if total + t > budget and sel:
            return False
        sel.append(c)
        seen.add(c.id)
        total += t
        return True

    core = ranked[:core_k]
    for c in core:
        if not add(c):
            break
    cand = []
    for r, c in enumerate(core):
        if c.id not in seen or not c.section_path:
            continue
        sibs = doc_chunks.get(c.document_id, [])
        pos = next((i for i, x in enumerate(sibs) if x.id == c.id), None)
        if pos is None:
            continue
        cand += [(abs(i - pos), r, i, x) for i, x in enumerate(sibs)
                 if x.id != c.id and x.section_path and x.section_path[0] == c.section_path[0]]
    for _, _, _, x in sorted(cand, key=lambda t: t[:3]):   # nearest first, core chunks alternate (round-robin)
        if not add(x):
            break
    for c in ranked[core_k:]:
        if c.id in seen:
            continue
        if not add(c):
            break
    return sel, total

"""Four chunking methods behind one interface: chunk_document(blocks, method, **params) -> list[Chunk].

Methods: "fixed" (500 tokens / overlap 50), "recursive" (<=400 tokens), "semantic" (embedding breakpoints),
"structural" (headings + blocks). All sort blocks by (page, order), skip picture/header_footer blocks, and
give deterministic ids <doc>:<method>:<i> and Chunk.method == method.
"""
from __future__ import annotations

from ragrules.chunking.fixed import fixed_chunks
from ragrules.chunking.recursive import recursive_chunks
from ragrules.chunking.semantic import semantic_chunks
from ragrules.chunking.structural import chunk_blocks
from ragrules.schemas import Block, Chunk

METHODS = ("fixed", "recursive", "semantic", "structural")
# T3.4: structural + rules (clean heading noise, every heading starts a new chunk). Not part of METHODS, so existing
# runs/scripts keep their method list and chunk ids; request it explicitly.
STRUCTURAL_V2 = {"clean_headings": True, "heading_flush_level": 9}


def chunk_document(blocks: list[Block], method: str, **params) -> list[Chunk]:
    if method == "fixed":
        size = params.pop("size", 500)
        overlap = params.pop("overlap", 50)
        return fixed_chunks(blocks, size, overlap, method="fixed")
    if method == "recursive":
        return recursive_chunks(blocks, method="recursive", **params)
    if method == "semantic":
        return semantic_chunks(blocks, method="semantic", **params)
    if method == "structural":
        return chunk_blocks(blocks, method="structural", **params)
    if method == "structural_v2":
        return chunk_blocks(blocks, method="structural_v2", **{**STRUCTURAL_V2, **params})
    raise ValueError(f"unknown chunking method {method!r}; expected one of {METHODS}")

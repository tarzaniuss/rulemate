"""Sentence segmentation over the reading-order block stream (shared by recursive/semantic chunking and
the P3 evaluation).

Rules: blocks are sorted by (page, order); picture/header_footer/empty blocks are skipped. Each block is split
at . ! ? ... followed by whitespace and a capital letter / digit / opening quote / bullet. A title block (short
heading) is always its own sentence. If a block ends without terminal punctuation and the next block (not a
title) starts with a lowercase letter or , ; the two are one sentence (text continued in another
column/page), as in prototype/continuity.py.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ragrules.chunking.structural import MAX_HEADING_WORDS, SKIP_REGIONS, sort_blocks
from ragrules.schemas import Block

_SPLIT = re.compile(
    "(?<=[.!?…])[\"'”’)\\]]*\\s+"
    "(?=[A-Z0-9\"“‘(\\[•À-ÝА-ЯІЇЄҐ])")
_END = re.compile("[.!?:)»\"”…]\\s*$")


@dataclass
class Sentence:
    text: str
    blocks: list[Block] = field(default_factory=list)

    @property
    def block_ids(self) -> list[str]:
        return [b.id for b in self.blocks]


def split_sentences(text: str) -> list[str]:
    return [p for p in _SPLIT.split(" ".join(text.split())) if p.strip()]


def _is_heading(b: Block) -> bool:
    return b.region == "title" and 0 < len(b.text.split()) <= MAX_HEADING_WORDS


def block_sentences(blocks: list[Block]) -> list[Sentence]:
    out: list[Sentence] = []
    prev_open: Sentence | None = None   # last sentence of the previous block, if it may continue
    for b in sort_blocks(blocks):
        if b.region in SKIP_REGIONS or not b.text.strip():
            continue
        text = " ".join(b.text.split())
        if _is_heading(b):
            out.append(Sentence(text, [b]))
            prev_open = None
            continue
        parts = split_sentences(text)
        if prev_open is not None and parts and (parts[0][0].islower() or parts[0][0] in ",;"):
            prev_open.text += " " + parts[0]
            prev_open.blocks.append(b)
            parts = parts[1:]
        for p in parts:
            out.append(Sentence(p, [b]))
        prev_open = out[-1] if out and not _END.search(out[-1].text) else None
    return out

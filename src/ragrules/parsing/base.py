"""Common parser interface and registry."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol, runtime_checkable

from ragrules.schemas import Block


@runtime_checkable
class Parser(Protocol):
    name: str

    def parse(self, pdf_path: str | Path, document_id: str,
              pages: list[int] | None = None) -> list[Block]:
        """Parse a PDF into blocks. `pages` are 1-based; None means all pages."""
        ...


PARSERS: dict[str, type] = {}


def register(cls):
    PARSERS[cls.name] = cls
    return cls


def get_parser(name: str) -> Parser:
    if name not in PARSERS:
        import ragrules.parsing.textlayer  # noqa: F401  (ensures built-ins are registered)
        import ragrules.parsing.pymupdf_layout  # noqa: F401
        import ragrules.parsing.hybrid  # noqa: F401
        import ragrules.parsing.pymupdf_layout2  # noqa: F401
        import ragrules.parsing.hybrid2  # noqa: F401
        import ragrules.parsing.docling_adapter  # noqa: F401
        import ragrules.parsing.mineru_adapter  # noqa: F401
    if name not in PARSERS:
        raise KeyError(f"unknown parser {name!r}; known: {sorted(PARSERS)}")
    return PARSERS[name]()


def write_blocks_jsonl(blocks: list[Block], path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="\n") as f:
        for b in blocks:
            f.write(b.model_dump_json() + "\n")


def normalize_order(blocks: list[Block]) -> list[Block]:
    """Stable sort by (page, order); renumber `order` 0..n-1 over the whole document (in memory only).
    Protects every reader from parsers whose `order` restarts on each page or has ties."""
    srt = sorted(blocks, key=lambda b: (b.page, b.order))
    return [b if b.order == i else b.model_copy(update={"order": i}) for i, b in enumerate(srt)]


def read_blocks_jsonl(path: str | Path) -> list[Block]:
    """Read blocks sorted by (page, order) with `order` renumbered globally; files are not rewritten."""
    with Path(path).open(encoding="utf-8") as f:
        return normalize_order([Block.model_validate(json.loads(line)) for line in f if line.strip()])

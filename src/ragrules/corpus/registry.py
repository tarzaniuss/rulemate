"""data/registry.jsonl: one row per document, upsert by id.

Row = Document fields plus: group, is_scan, api_language, local_path, error.
`kind` is None until known (random-group documents are labelled by the classifier in P5);
such rows are valid registry entries but cannot be converted to `Document` yet.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator

from ragrules.schemas import Document, DocKind


class RegistryEntry(Document):
    kind: DocKind | None = None
    # may be absent when the download failed (only allowed together with `error`)
    source_url: str = ""
    sha256: str = ""
    pages: int = 0
    language: str = "unknown"
    group: Literal["main", "addon_test", "random"]
    is_scan: bool = False
    api_language: str | None = None
    local_path: str | None = None
    error: str | None = None

    @field_validator("is_scan", mode="before")
    @classmethod
    def _scan_none(cls, v):
        return False if v is None else v

    @model_validator(mode="after")
    def _complete_unless_error(self):
        if self.error is None:
            if not self.sha256:
                raise ValueError("sha256 must be non-empty when error is None")
            if self.pages < 1:
                raise ValueError("pages must be >= 1 when error is None")
            if not self.language:
                raise ValueError("language must be non-empty when error is None")
        return self

    def to_document(self) -> Document:
        if self.kind is None:
            raise ValueError(f"{self.id}: kind is not determined yet")
        if self.error is not None:
            raise ValueError(f"{self.id}: entry has error: {self.error}")
        return Document(**{k: getattr(self, k) for k in Document.model_fields})


def load_registry(path: Path) -> list[RegistryEntry]:
    path = Path(path)
    out: list[RegistryEntry] = []
    if path.exists():
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                try:
                    out.append(RegistryEntry.model_validate(json.loads(line)))
                except Exception as ex:
                    raise ValueError(f"{path}:{n}: {ex}") from ex
    return out


def load(path: Path) -> dict[str, RegistryEntry]:
    return {e.id: e for e in load_registry(path)}


def write_registry(path: Path, entries) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(e.model_dump_json() + "\n" for e in entries), encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def upsert(path: Path, row: dict | RegistryEntry) -> None:
    entry = row if isinstance(row, RegistryEntry) else RegistryEntry.model_validate(row)
    rows = load(path)
    rows[entry.id] = entry
    write_registry(path, rows.values())

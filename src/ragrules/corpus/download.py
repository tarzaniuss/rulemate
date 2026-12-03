"""PDF download into data/pdfs/<id>.pdf with sha256; skip when already present and matching."""
from __future__ import annotations

import hashlib
from pathlib import Path

from .api import request_with_retry


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_pdf(url: str, doc_id: str, pdf_dir: Path, known_sha256: str | None = None,
                 session=None) -> tuple[Path, str, bool]:
    """Return (path, sha256, downloaded). Does not re-download if the file exists and its hash
    equals known_sha256 (from the registry)."""
    pdf_dir.mkdir(parents=True, exist_ok=True)
    path = pdf_dir / f"{doc_id}.pdf"
    if path.exists() and known_sha256:
        sha = sha256_file(path)
        if sha == known_sha256:
            return path, sha, False
    kw = {"session": session} if session is not None else {}
    r = request_with_retry(url, **kw)
    r.raise_for_status()
    if r.content[:5] != b"%PDF-":
        raise ValueError("response is not a PDF")
    tmp = path.with_suffix(".part")
    tmp.write_bytes(r.content)
    tmp.replace(path)
    return path, sha256_file(path), True

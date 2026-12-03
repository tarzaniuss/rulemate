"""Own game covers and renaming (library card menu).

`games.cover`: None = automatic (the BGG cover; an uploaded game without one shows page 1 of its PDF);
"page:N" = page N of the base PDF; "upload:<file>" = an image the user uploaded, re-encoded to JPEG and stored in
DATA_DIR/covers/<game_id>/. A BGG match is never changed here: an own cover is shown instead of it only while
`games.cover` is set, and resetting brings the BGG cover back.
"""
from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path

from sqlalchemy.orm import Session

from .. import models as m
from ..config import get_settings
from ..users import service as users

COVER_SCALE = 0.8              # ~490 px wide for a letter page: enough for the largest card (2x screens)
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_SIDE = 1200          # uploaded images are scaled down to this and re-encoded (metadata dropped)
MAX_PIXELS = 40_000_000        # refuse decompression bombs before decoding
TITLE_MAX = 120
_PAGE = re.compile(r"^page:(\d{1,5})$")
_UPLOAD = re.compile(r"^upload:([0-9a-f]{16}\.jpg)$")


class CoverError(Exception):
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status, self.msg = status, msg


def is_custom(game: m.Game) -> bool:
    from .library import is_custom as _c
    return _c(game)


def can_edit(db: Session, user: m.User | None, game: m.Game) -> bool:
    """Administrator: any game. A user: their own private uploaded game (a private game from the catalogue is shared
    by everybody who added it, so its name and cover stay as they are)."""
    if user is None:
        return False
    if user.is_admin:
        return True
    return not game.is_public and is_custom(game) and users.on_shelf(db, user, game.id)


def cover_dir(game_id: int) -> Path:
    return get_settings().DATA_DIR / "covers" / str(int(game_id))


def effective(game: m.Game, has_bgg_cover: bool, custom: bool) -> str | None:
    """The own cover to show: the chosen one, else page 1 of an uploaded game that has no BGG cover."""
    if game.cover:
        return game.cover
    if custom and not has_bgg_cover and game.base_document_id:
        return "page:1"
    return None


def cover_url(game_id: int, cover: str) -> str:
    """Versioned link: a new choice gives a new URL, so browsers may cache each one for long."""
    v = hashlib.sha1(cover.encode()).hexdigest()[:10]
    return f"/api/games/{game_id}/cover?v={v}"


def apply(facts: dict, game: m.Game, custom: bool) -> dict:
    """ExternalFacts kwargs with the own cover (if any) in place of the BGG one; `cover_source` says which."""
    out = dict(facts)
    has_bgg = bool(out.get("cover_url") or out.get("cover_thumb_url"))
    own = effective(game, has_bgg, custom)
    if own:
        url = cover_url(game.id, own)
        out.update(cover_url=url, cover_thumb_url=url, cover_source="upload" if own.startswith("upload:") else "pdf")
    elif has_bgg:
        out["cover_source"] = "bgg"
    return out


def page_count(game: m.Game) -> int:
    from ..pdf.api import pdf_path
    from fastapi import HTTPException
    doc = game.base_document
    if doc is None:
        return 0
    if doc.pages:
        return int(doc.pages)
    try:
        path = pdf_path(doc.id)
    except HTTPException:
        return 0
    import pymupdf
    from ..pdf.fitz_lock import FITZ_LOCK
    with FITZ_LOCK, pymupdf.open(str(path)) as pdf:
        return pdf.page_count


def set_page(db: Session, game: m.Game, page: int) -> None:
    if game.base_document_id is None:
        raise CoverError(409, "the game has no rule book")
    n = page_count(game)
    if not 1 <= page <= max(n, 0):
        raise CoverError(422, f"page must be 1..{n}")
    _replace(db, game, f"page:{page}")


def set_image(db: Session, game: m.Game, data: bytes) -> None:
    jpeg = normalize_image(data)
    name = hashlib.sha256(jpeg).hexdigest()[:16] + ".jpg"
    d = cover_dir(game.id)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f"{name}.tmp"
    tmp.write_bytes(jpeg)
    tmp.replace(d / name)
    _replace(db, game, f"upload:{name}")


def reset(db: Session, game: m.Game) -> None:
    _replace(db, game, None)


def _replace(db: Session, game: m.Game, value: str | None) -> None:
    game.cover = value
    db.commit()
    keep = value.split(":", 1)[1] if value and value.startswith("upload:") else None
    d = cover_dir(game.id)
    if d.is_dir():                       # old uploaded images are not needed any more
        for f in d.iterdir():
            if f.name != keep:
                f.unlink(missing_ok=True)


def delete_files(game_id: int) -> None:
    d = cover_dir(game_id)
    if d.is_dir():
        for f in d.iterdir():
            f.unlink(missing_ok=True)
        d.rmdir()


def sniff(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def normalize_image(data: bytes) -> bytes:
    """Checks a jpg/png/webp by its bytes (not the name), decodes it, scales it down and re-encodes it as JPEG."""
    if not data:
        raise CoverError(400, "the file is empty")
    if len(data) > MAX_IMAGE_BYTES:
        raise CoverError(413, f"image is larger than {MAX_IMAGE_BYTES // (1 << 20)} MB")
    kind = sniff(data)
    if kind is None:
        raise CoverError(415, "only JPG, PNG or WEBP images are accepted")
    from PIL import Image, ImageOps
    try:
        with Image.open(io.BytesIO(data)) as im:
            if (im.format or "").lower() not in {"jpeg", "png", "webp"}:
                raise CoverError(415, "only JPG, PNG or WEBP images are accepted")
            w, h = im.size
            if w < 16 or h < 16 or w * h > MAX_PIXELS:
                raise CoverError(422, "image size is not supported")
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                bg = Image.new("RGB", im.size, (255, 255, 255))
                bg.paste(im, mask=im.getchannel("A"))
                im = bg
            else:
                im = im.convert("RGB")
            im.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=85, optimize=True)
            return out.getvalue()
    except CoverError:
        raise
    except Exception:  # noqa: BLE001  broken or truncated image
        raise CoverError(422, "the image cannot be read") from None


def image_path(db: Session, game: m.Game) -> Path | None:
    """File of the own cover to serve (a PDF page is rendered once and cached), or None when there is none."""
    from ..bgg.service import facts_for
    has_bgg = bool(facts_for(db, [game.id]).get(game.id, {}).get("cover_url"))
    own = effective(game, has_bgg, is_custom(game))
    if own is None:
        return None
    up = _UPLOAD.match(own)
    if up:
        p = cover_dir(game.id) / up.group(1)
        return p if p.is_file() else None
    pg = _PAGE.match(own)
    if not pg or not game.base_document_id:
        return None
    from fastapi import HTTPException
    from ..pdf.api import _lock_for, _render, pdf_path
    try:
        pdf = pdf_path(game.base_document_id)
    except HTTPException:
        return None
    page = int(pg.group(1))
    out = get_settings().DATA_DIR / "page_cache" / game.base_document_id / f"{page}@cover.jpg"
    if not out.is_file():
        with _lock_for(str(out)):
            if not out.is_file() and not _render(pdf, page, COVER_SCALE, out):
                return None
    return out


def rename(db: Session, game: m.Game, title: str) -> str:
    t = " ".join((title or "").split())
    if not 1 <= len(t) <= TITLE_MAX:
        raise CoverError(422, f"title must be 1..{TITLE_MAX} characters")
    game.title = t
    db.commit()
    return t

"""POST /api/games, GET /api/games/{id} (SPEC section 9)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas_api as S
from ..db import get_session
from ..deps import current_user, game_access, get_router, require_user
from ..users import service as users
from . import covers, library, service

router = APIRouter(prefix="/api", tags=["games"])


@router.post("/games", response_model=S.CreateGameResponse)
def create_game(body: S.CreateGameRequest, db: Session = Depends(get_session), llm=Depends(get_router),
                user=Depends(require_user)):
    """Signed-in users only. A new game is private to its user; an existing game opens (a private one joins the
    user's shelf: the preparation is shared)."""
    last = db.scalar(select(func.max(m.Game.id))) or 0
    try:
        game_id, job_id = service.create_game(db, llm, body.api_id, body.lang)
    except service.ApiEntryNotFound:
        raise HTTPException(404, f"document {body.api_id!r} not found in rule-book.org") from None
    users.add_to_shelf(db, user, db.get(m.Game, game_id), new=game_id > last)
    return S.CreateGameResponse(game_id=game_id, job_id=job_id)


@router.get("/games/{game_id}", dependencies=[Depends(game_access)], response_model=S.GameCard)
def get_game(game_id: int, db: Session = Depends(get_session), user=Depends(current_user)):
    game = db.get(m.Game, game_id)
    if game is None:
        raise HTTPException(404, "game not found")
    return service.build_card(db, game, user)


@router.get("/games", response_model=list[S.GameListItem])
def list_games(db: Session = Depends(get_session), user=Depends(current_user)):
    return library.list_games(db, users.visible_filter(user), user)


@router.post("/games/upload", response_model=S.UploadGameResponse)
def upload_game(file: UploadFile = File(...), title: str | None = Form(None),
                lang: Literal["uk", "en"] = Form("uk"), db: Session = Depends(get_session), user=Depends(require_user)):
    try:
        game_id, job_id = library.upload_game(db, file.filename, file.file, title, lang)
    except library.UploadError as e:
        raise HTTPException(e.status, e.msg) from None
    users.add_to_shelf(db, user, db.get(m.Game, game_id), new=True)
    return S.UploadGameResponse(game_id=game_id, job_id=job_id)


@router.delete("/games/{game_id}", dependencies=[Depends(game_access)], status_code=204)
def delete_game(game_id: int, db: Session = Depends(get_session), user=Depends(require_user)):
    """A private game leaves the user's shelf (an uploaded one is deleted when nobody has it any more); a game of the
    common library: administrator only, and only an uploaded one."""
    game = db.get(m.Game, game_id)
    if game is None:
        raise HTTPException(404, "game not found")
    if not game.is_public and users.on_shelf(db, user, game_id):
        db.delete(db.get(m.UserGame, (user.id, game_id)))
        db.commit()
        left = db.scalar(select(func.count()).select_from(m.UserGame).where(m.UserGame.game_id == game_id))
        if left or not library.is_custom(game):
            return Response(status_code=204)     # prepared data stays: someone else has it or it can be re-added
    elif not user.is_admin:
        raise HTTPException(403, "only an administrator can remove a game of the common library")
    elif not library.is_custom(game):
        raise HTTPException(403, "only uploaded (custom) games can be deleted")
    try:
        library.delete_custom_game(db, game)
    except Exception as e:  # noqa: BLE001
        db.rollback()
        raise HTTPException(502, f"cannot delete index points: {e}") from None
    return Response(status_code=204)


# ---------- name and cover (library card menu) ----------

def _editable(db: Session, game_id: int, user) -> m.Game:
    game = db.get(m.Game, game_id)
    if game is None:
        raise HTTPException(404, "game not found")
    if not covers.can_edit(db, user, game):
        raise HTTPException(403, "only the owner of a private uploaded game or an administrator can change it")
    return game


def _cover_info(db: Session, game: m.Game) -> S.CoverInfo:
    from ..bgg.service import facts_for
    f = covers.apply(facts_for(db, [game.id]).get(game.id, {}), game, covers.is_custom(game))
    return S.CoverInfo(game_id=game.id, cover_url=f.get("cover_url"), cover_source=f.get("cover_source"))


@router.patch("/games/{game_id}", dependencies=[Depends(game_access)], response_model=S.RenameResponse)
def rename_game(game_id: int, body: S.RenameRequest, db: Session = Depends(get_session), user=Depends(require_user)):
    """Rename a game: the owner of a private uploaded game or an administrator. Trimmed, 1-120 characters."""
    game = _editable(db, game_id, user)
    try:
        title = covers.rename(db, game, body.title)
    except covers.CoverError as e:
        raise HTTPException(e.status, e.msg) from None
    return S.RenameResponse(game_id=game.id, title=title)


@router.get("/games/{game_id}/cover", dependencies=[Depends(game_access)],
            responses={200: {"content": {"image/jpeg": {}}}, 404: {"description": "no own cover"}})
def get_cover(request: Request, game_id: int, db: Session = Depends(get_session)):
    """The game's own cover (a chosen PDF page or an uploaded image; page 1 of an uploaded game without a BGG
    cover). 404 when the game shows its BGG cover or none."""
    game = db.get(m.Game, game_id)
    if game is None:
        raise HTTPException(404, "game not found")
    path = covers.image_path(db, game)
    if path is None:
        raise HTTPException(404, "no own cover")
    st = path.stat()
    etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
    # private: a private game's cover must not sit in shared caches; the URL is versioned (?v=) so it may live long
    headers = {"ETag": etag, "Cache-Control": "private, max-age=604800"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(path.read_bytes(), media_type="image/jpeg", headers=headers)


@router.put("/games/{game_id}/cover", dependencies=[Depends(game_access)], response_model=S.CoverInfo)
def set_cover_page(game_id: int, body: S.CoverPageRequest, db: Session = Depends(get_session),
                   user=Depends(require_user)):
    """Use a page of the base PDF as the cover."""
    game = _editable(db, game_id, user)
    try:
        covers.set_page(db, game, body.page)
    except covers.CoverError as e:
        raise HTTPException(e.status, e.msg) from None
    return _cover_info(db, game)


@router.post("/games/{game_id}/cover/image", dependencies=[Depends(game_access)], response_model=S.CoverInfo)
def upload_cover(game_id: int, file: UploadFile = File(...), db: Session = Depends(get_session),
                 user=Depends(require_user)):
    """Upload a JPG/PNG/WEBP image (up to 5 MB) as the cover; it is checked by its bytes and re-encoded."""
    game = _editable(db, game_id, user)
    data = file.file.read(covers.MAX_IMAGE_BYTES + 1)
    try:
        covers.set_image(db, game, data)
    except covers.CoverError as e:
        raise HTTPException(e.status, e.msg) from None
    return _cover_info(db, game)


@router.delete("/games/{game_id}/cover", dependencies=[Depends(game_access)], response_model=S.CoverInfo)
def reset_cover(game_id: int, db: Session = Depends(get_session), user=Depends(require_user)):
    """Back to the automatic cover (BGG; page 1 for an uploaded game without one)."""
    game = _editable(db, game_id, user)
    covers.reset(db, game)
    return _cover_info(db, game)

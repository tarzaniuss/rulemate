from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import schemas_api as S
from ..db import get_session
from ..deps import current_user
from ..users.service import visible_filter
from . import service

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/catalog/search", response_model=S.CatalogSearchResponse)
def catalog_search(q: str = Query(min_length=2), db: Session = Depends(get_session), user=Depends(current_user)):
    """q shorter than 2 characters (also after trimming) -> 422."""
    if len(q.strip()) < 2:
        from fastapi import HTTPException
        raise HTTPException(422, "q must be at least 2 characters")
    return service.search(db, q.strip(), visible_filter(user))

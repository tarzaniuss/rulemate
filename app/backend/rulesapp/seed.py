"""LLM-free seed (SPEC 5.1 p.6): pilot registry + P5 results -> documents / games / game_documents.

Idempotent: rows are upserted by key (document id, game slug, (game, document)). Documents already
classified by something other than `seed:pilot` (model or user) are not overwritten.
Run: python -m rulesapp.seed
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from sqlalchemy.orm import Session

from . import models as m
from .config import REPO_ROOT

REGISTRY = REPO_ROOT / "data" / "registry.jsonl"
P5_RESULTS = REPO_ROOT / "runs" / "2026-10-08_doctype_120b" / "results.jsonl"
PILOT_GAMES = ("Catan", "Dominion", "Pandemic", "Carcassonne", "Wingspan")
SEED_TAG = "seed:pilot"

# pilot kind (schemas.DocKind) -> DB kind (SPEC 5.3); the names coincide
KIND_MAP = {
    "standalone": m.DocKind.standalone,
    "expansion": m.DocKind.expansion,
    "appendix": m.DocKind.appendix,
    "standalone_compatible": m.DocKind.standalone_compatible,
}
ROLE_BY_KIND = {
    "expansion": m.DocRole.expansion,
    "appendix": m.DocRole.appendix,
    "standalone_compatible": m.DocRole.compatible,
}


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def seed(session: Session, registry: Path = REGISTRY, p5: Path = P5_RESULTS) -> dict:
    rows = _read_jsonl(registry)
    p5_by_id = {r["document_id"]: r for r in _read_jsonl(p5)} if Path(p5).exists() else {}
    ids = {r["id"] for r in rows}

    # --- documents
    for r in rows:
        ev = p5_by_id.get(r["id"])
        kind_s = r.get("kind") or (ev or {}).get("final_kind")
        kind = KIND_MAP.get(kind_s, m.DocKind.unknown)
        lang = r.get("language")
        vals = dict(
            title=r["title"], kind=kind,
            language=None if lang in (None, "", "unknown") else lang,
            source_url=r.get("source_url") or None, sha256=r.get("sha256") or None,
            pages=r.get("pages") or None, is_scan=bool(r.get("is_scan")),
            classified_by=SEED_TAG,
            evidence_ok=ev.get("evidence_ok") if ev else None,
            evidence_quote=((ev.get("evidence") or {}).get("quote")) if ev else None,
        )
        doc = session.get(m.Document, r["id"])
        if doc is None:
            session.add(m.Document(id=r["id"], status=m.DocStatus.new, **vals))
        elif doc.classified_by in (None, SEED_TAG):
            for k, v in vals.items():
                setattr(doc, k, v)
    session.flush()
    # base_document_id only when the base is itself in the registry (FK); else NULL
    for r in rows:
        doc = session.get(m.Document, r["id"])
        if doc.classified_by == SEED_TAG:
            b = r.get("base_document_id")
            doc.base_document_id = b if b in ids else None

    # --- games + game_documents (only documents of the 5 pilot games)
    for name in PILOT_GAMES:
        slug = slugify(name)
        base_id = next((r["id"] for r in rows if r["game"] == name and r["group"] == "main"
                        and r["kind"] == "standalone"), None)
        game = session.query(m.Game).filter_by(slug=slug).one_or_none()
        if game is None:
            game = m.Game(slug=slug, title=name, status=m.GameStatus.new, base_document_id=base_id)
            session.add(game)
            session.flush()
        else:
            game.base_document_id = base_id
        for r in rows:
            if r["game"] != name:
                continue
            role = (m.DocRole.base if r["id"] == base_id
                    else ROLE_BY_KIND.get(r["kind"], m.DocRole.unknown))
            gd = session.get(m.GameDocument, (game.id, r["id"]))
            if gd is None:
                session.add(m.GameDocument(game_id=game.id, document_id=r["id"], role=role))
            else:
                gd.role = role
    session.commit()
    return summary(session)


def summary(session: Session) -> dict:
    return {
        "documents": session.query(m.Document).count(),
        "games": session.query(m.Game).count(),
        "game_documents": session.query(m.GameDocument).count(),
        "documents_without_game": session.query(m.Document).filter(~m.Document.game_documents.any()).count(),
        "with_evidence": session.query(m.Document).filter(m.Document.evidence_ok.isnot(None)).count(),
    }


def main() -> None:
    from .db import get_engine
    with Session(get_engine(), expire_on_commit=False) as s:
        res = seed(s)
    print("seed done: " + ", ".join(f"{k}={v}" for k, v in res.items()))


if __name__ == "__main__":
    main()

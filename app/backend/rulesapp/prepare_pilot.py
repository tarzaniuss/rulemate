"""First-run preparation of the main DB with the 5 pilot games (no LLM needed).

  python -m rulesapp.prepare_pilot [--game catan] [--method structural] [--skip-migrate]

Steps: alembic upgrade head -> seed -> per game: ingest (parse+chunk) + index (bge-m3 -> Qdrant) of every
document of the game that has a local PDF, via the same functions as the `prepare_game` job -> games.status.
Idempotent: finished documents are skipped quickly. PDFs live in DATA_DIR/pdfs (outside git); the registry
`local_path` files (data/seed_pdfs/*) are copied there.
"""
from __future__ import annotations

import argparse
import shutil
import time

from sqlalchemy.orm import Session

from . import models as m
from .config import REPO_ROOT, get_settings
from .db import get_engine
from .ingest import indexer, pipeline
from .seed import PILOT_GAMES, REGISTRY, _read_jsonl, seed, slugify


def migrate() -> None:
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(REPO_ROOT / "app" / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "app" / "backend" / "alembic"))
    command.upgrade(cfg, "head")


def place_local_pdfs() -> int:
    """Copy registry `local_path` PDFs that are missing in DATA_DIR/pdfs; returns the number copied."""
    n = 0
    for r in _read_jsonl(REGISTRY):
        lp = r.get("local_path")
        if not lp:
            continue
        dst = pipeline.pdf_path(r["id"])
        src = REPO_ROOT / lp
        if not dst.exists() and src.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            n += 1
    return n


def prepare_game(session: Session, game: m.Game, method: str) -> dict:
    ids = pipeline.prepare_game_documents(session, game.id)
    pipeline.set_game_status(session, game.id, m.GameStatus.preparing)
    stats = {"docs": len(ids), "failed": [], "scans": []}
    for i, d in enumerate(ids, 1):
        t0 = time.time()
        doc = session.get(m.Document, d)
        if not pipeline.pdf_path(d).exists():
            print(f"  [{i}/{len(ids)}] {d}: SKIP (no local PDF)", flush=True)
            doc.status = m.DocStatus.failed
            session.commit()
            stats["failed"].append(d)
            continue
        if doc.source_url and doc.source_url.startswith("local:"):
            doc.sha256 = pipeline.sha256_file(pipeline.pdf_path(d))   # local file: no network fallback
            session.commit()
        try:
            res = pipeline.ingest_document(session, d, method)
            if res["status"] == "unsupported_scan":
                stats["scans"].append(d)
                print(f"  [{i}/{len(ids)}] {d}: scan, unsupported", flush=True)
                continue
            ix = pipeline.index_stage(session, d, method)
            print(f"  [{i}/{len(ids)}] {d}: chunks={res['chunks']} skipped={res['skipped']} "
                  f"encoded={ix['encoded']} {time.time() - t0:.1f}s", flush=True)
        except Exception as e:  # noqa: BLE001
            session.rollback()
            stats["failed"].append(d)
            print(f"  [{i}/{len(ids)}] {d}: FAILED {type(e).__name__}: {e}", flush=True)
    pipeline.set_game_status(session, game.id)
    return stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", help="slug, e.g. catan (default: all 5)")
    ap.add_argument("--method", default=None)
    ap.add_argument("--skip-migrate", action="store_true")
    a = ap.parse_args()
    t_all = time.time()
    method = a.method or pipeline.default_method()
    print(f"DB: {get_settings().DATABASE_URL.split('@')[-1]}  method={method}", flush=True)
    if not a.skip_migrate:
        print("alembic upgrade head ...", flush=True)
        migrate()
    print(f"local PDFs copied: {place_local_pdfs()}", flush=True)
    with Session(get_engine(), expire_on_commit=False) as s:
        print("seed:", seed(s), flush=True)
        slugs = [slugify(n) for n in PILOT_GAMES]
        if a.game:
            if a.game not in slugs:
                raise SystemExit(f"unknown game {a.game!r}; choose from {slugs}")
            slugs = [a.game]
        for slug in slugs:
            g = s.query(m.Game).filter_by(slug=slug).one()
            t0 = time.time()
            print(f"== {slug} (id={g.id})", flush=True)
            st = prepare_game(s, g, method)
            s.refresh(g)
            print(f"== {slug}: status={g.status.value} docs={st['docs']} failed={st['failed']} "
                  f"scans={st['scans']} {time.time() - t0:.0f}s", flush=True)
    print(f"total {time.time() - t_all:.0f}s", flush=True)


if __name__ == "__main__":
    main()

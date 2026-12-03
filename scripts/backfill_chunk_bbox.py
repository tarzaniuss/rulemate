"""Fill chunks.bbox for existing chunks WITHOUT touching text/ids/vectors.

Re-parses each library PDF (data/pdfs/<doc>.pdf, pymupdf_layout; it has no on-disk parse cache, it is fast),
re-runs the same chunking method, matches chunks by id to DB rows and writes ONLY `bbox`. A chunk is updated only
when its text equals the DB row's text; otherwise it is reported as a mismatch and left alone (re-ingest instead).
Resumable: rows that already have bbox are skipped (use --force to recompute). Refuses to run if the column is
missing (apply `alembic upgrade head` first; this script never migrates).

  python scripts/backfill_chunk_bbox.py --dry-run [--games catan,ark-nova] [--force]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend"))
sys.path.insert(0, str(ROOT / "src"))

from sqlalchemy import inspect, select, update  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from rulesapp.config import get_settings  # noqa: E402
from rulesapp.db import get_engine  # noqa: E402
from rulesapp.ingest.pipeline import chunk_bboxes, parse_blocks_and_chunk  # noqa: E402
from rulesapp.models import Chunk, Game, GameDocument  # noqa: E402


def _same(a: str, b: str) -> bool:
    return a.strip() == b.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--games", help="comma-separated game slugs (default: all)")
    ap.add_argument("--force", action="store_true", help="recompute chunks that already have bbox")
    a = ap.parse_args()
    eng = get_engine()
    if "bbox" not in {c["name"] for c in inspect(eng).get_columns("chunks")}:
        print("REFUSING: column chunks.bbox does not exist. Run the migration first: "
              "cd app/backend && alembic upgrade head   (this script never migrates)")
        return 2
    pdfs = get_settings().DATA_DIR / "pdfs"
    tot = {"docs": 0, "updated": 0, "skipped_have": 0, "mismatch": 0, "missing_in_db": 0, "no_pdf": 0}
    with Session(eng) as db:
        q = select(Chunk.document_id, Chunk.method).distinct()
        if a.games:
            slugs = [s.strip() for s in a.games.split(",") if s.strip()]
            q = q.join(GameDocument, GameDocument.document_id == Chunk.document_id).join(
                Game, Game.id == GameDocument.game_id).where(Game.slug.in_(slugs))
        for doc_id, method in sorted(db.execute(q).all()):
            rows = {r.id: r for r in db.scalars(select(Chunk).where(Chunk.document_id == doc_id, Chunk.method == method))}
            todo = [r for r in rows.values() if a.force or r.bbox is None]
            tot["skipped_have"] += len(rows) - len(todo)
            if not todo:
                continue
            path = pdfs / f"{doc_id}.pdf"
            if not path.is_file():
                print(f"{doc_id}: no PDF, skipped ({len(todo)} chunks)")
                tot["no_pdf"] += 1
                continue
            chunks, blocks = parse_blocks_and_chunk(path, doc_id, method)
            boxes = chunk_bboxes(chunks, blocks)
            by_id = {c.id: c for c in chunks}
            upd = bad = 0
            for r in todo:
                c = by_id.get(r.id)
                if c is None:
                    tot["missing_in_db"] += 1
                    bad += 1
                    continue
                if not _same(c.text, r.text):
                    tot["mismatch"] += 1
                    bad += 1
                    print(f"  MISMATCH {r.id}: re-chunked text differs from DB (left unchanged)")
                    continue
                if not a.dry_run:
                    db.execute(update(Chunk).where(Chunk.id == r.id).values(bbox=boxes.get(r.id) or None))
                upd += 1
            if not a.dry_run:
                db.commit()                      # per document: safe to interrupt and re-run
            tot["docs"] += 1
            tot["updated"] += upd
            print(f"{doc_id} [{method}]: {'would update' if a.dry_run else 'updated'} {upd}, not matched {bad}, of {len(todo)}")
    print("TOTAL", tot, "(dry run)" if a.dry_run else "")
    return 1 if tot["mismatch"] or tot["missing_in_db"] else 0


if __name__ == "__main__":
    sys.exit(main())

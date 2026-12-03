"""Insert the EXISTING figure descriptions (runs/2026-11-17_figdesc/results.jsonl, variant B2 filter) of the named games into the live
DB (chunks, method "figdesc") and the Qdrant text collection (payload kind="figure"), embedded with bge-m3. No vision / LLM call.
Idempotent: a second run adds nothing and re-encodes nothing. Other games are never touched.

  python scripts/system_figdesc_add.py --games ark-nova,pandemic [--dry-run]

Also writes DATA_DIR/figdesc/<document_id>.json (the pipeline state: a later re-preparation of the game reuses the descriptions).
Back up the DB first (data/backups/*.sql)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]

RESULTS = ROOT / "runs" / "2026-11-17_figdesc" / "results.jsonl"


def load_rows(doc_id: str) -> list[dict]:
    """Last non-error row per region id of the document; k parsed from the id (<doc>:figdesc:p<N>r<K>)."""
    import re
    last: dict[str, dict] = {}
    for line in RESULTS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("document_id") != doc_id or r.get("error"):
            continue
        last[r["id"]] = r
    out = []
    for r in last.values():
        mt = re.search(r":figdesc:p(\d+)r(\d+)$", r["id"])
        r["k"] = int(mt.group(2)) if mt else 0
        out.append(r)
    return out


def counts(db, client, doc_id: str) -> dict:
    from qdrant_client import models
    from sqlalchemy import func, select

    from rulesapp import models as m
    from rulesapp.ingest import indexer
    n_text = db.scalar(select(func.count()).select_from(m.Chunk).where(m.Chunk.document_id == doc_id, m.Chunk.method == "structural"))
    n_fig = db.scalar(select(func.count()).select_from(m.Chunk).where(m.Chunk.document_id == doc_id, m.Chunk.method == "figdesc"))
    name = indexer.collection_name("structural")
    pts = client.count(name, count_filter=models.Filter(must=[models.FieldCondition(
        key="document_id", match=models.MatchValue(value=doc_id))]), exact=True).count if client.collection_exists(name) else 0
    return {"db_structural": n_text, "db_figdesc": n_fig, "qdrant_points": pts}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", required=True, help="comma-separated game slugs (documents of the same name)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.figdesc import describe as F
    from rulesapp.figdesc import pipeline as P
    from rulesapp.figdesc import store
    from rulesapp.ingest import indexer

    client = indexer.get_client()
    with Session(get_engine()) as db:
        for slug in [s for s in a.games.split(",") if s]:
            game = db.scalar(select(m.Game).where(m.Game.slug == slug))
            if game is None or not game.base_document_id:
                print(slug, "-> no such game / base document, skipped")
                continue
            doc_id = game.base_document_id
            rows = load_rows(doc_id)
            kept = store.keep_rows(rows)
            print(f"{slug} (game {game.id}, document {doc_id}): described regions {len(rows)}, kept by the B2 filter {len(kept)}")
            print("  before:", counts(db, client, doc_id))
            if a.dry_run:
                continue
            doc = db.get(m.Document, doc_id)
            st = {"status": "ok", "sha256": doc.sha256, "prompt_version": F.PROMPT_VERSION, "regions": len(rows),
                  "rows": rows, "source": str(RESULTS.relative_to(ROOT)), "updated": "2026-11-18"}
            P.save_state(doc_id, st)
            res = P.store_state(db, doc_id, st)
            print("  stored:", res)
            print("  after: ", counts(db, client, doc_id))


if __name__ == "__main__":
    main()

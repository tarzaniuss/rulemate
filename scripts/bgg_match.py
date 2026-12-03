"""Match library games to BoardGameGeek (cover + facts) and write annotations/bgg_review.md.

Run: python scripts/bgg_match.py [--game ID] [--force] [--max-requests 60] [--sheet-only]
DB: DATABASE_URL env / default settings (the DB must have migration 0005). BGG token: env BGG_API_TOKEN (.env).
Confirmed/rejected rows are never re-matched (--force only refreshes metadata of confirmed rows);
auto/review rows are re-evaluated on every run (cached HTTP).
Network: >= 5 s between requests, responses cached in cache/bgg, daily budget counted in cache/bgg/requests_count.json."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
os.environ.setdefault("RULESAPP_LLM", "fake")

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from rulesapp import models as m  # noqa: E402
from rulesapp.bgg import service  # noqa: E402
from rulesapp.bgg.client import BggFetcher  # noqa: E402
from rulesapp.config import get_settings  # noqa: E402
from rulesapp.db import get_engine  # noqa: E402

SHEET = ROOT / "annotations" / "bgg_review.md"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", type=int)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--max-requests", type=int, default=60)
    ap.add_argument("--sheet-only", action="store_true", help="rebuild the review sheet from the DB, no requests")
    a = ap.parse_args()
    with Session(get_engine(get_settings().DATABASE_URL)) as db:
        if not a.sheet_only:
            fetcher = BggFetcher(max_requests_per_day=a.max_requests)
            q = select(m.Game).order_by(m.Game.id)
            if a.game:
                q = q.where(m.Game.id == a.game)
            for g in db.scalars(q).all():
                has = db.scalars(select(m.GameExternal).where(m.GameExternal.game_id == g.id)).first()
                if has is not None and has.status in (m.ExternalStatus.confirmed, m.ExternalStatus.rejected) and not a.force:
                    print(f"[{g.id}] {g.title}: skip ({has.status.value})")
                    continue
                r = service.match_game(db, g, fetcher, force=a.force)
                sig = r.signals or {}
                print(f"[{g.id}] {g.title} -> {r.status.value}: {r.bgg_name} ({r.year}) id={r.bgg_id} "
                      f"agreed={sig.get('agreed')} contradicted={sig.get('contradicted')} "
                      f"name={sig.get('name_match')} reason={sig.get('reason')}")
            print(f"network requests this run: {fetcher.http.n_network}, cached: {fetcher.http.n_cached}")
        SHEET.parent.mkdir(parents=True, exist_ok=True)
        SHEET.write_text(service.review_sheet(db), encoding="utf-8")
        print("review sheet:", SHEET)
    return 0


if __name__ == "__main__":
    sys.exit(main())

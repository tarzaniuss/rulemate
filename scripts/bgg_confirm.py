"""Human decision on a BGG match. Usage:
  python scripts/bgg_confirm.py GAME_ID BGG_ID     -> status confirmed (metadata of BGG_ID fetched, 1 request)
  python scripts/bgg_confirm.py --reject GAME_ID   -> status rejected (cover/facts hidden)"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
os.environ.setdefault("RULESAPP_LLM", "fake")

from sqlalchemy.orm import Session  # noqa: E402

from rulesapp import models as m  # noqa: E402
from rulesapp.bgg import service  # noqa: E402
from rulesapp.bgg.client import BggFetcher  # noqa: E402
from rulesapp.config import get_settings  # noqa: E402
from rulesapp.db import get_engine  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("game_id", type=int)
    ap.add_argument("bgg_id", type=int, nargs="?")
    ap.add_argument("--reject", action="store_true")
    a = ap.parse_args()
    if not a.reject and a.bgg_id is None:
        ap.error("BGG_ID is required unless --reject")
    with Session(get_engine(get_settings().DATABASE_URL)) as db:
        if db.get(m.Game, a.game_id) is None:
            print("no such game")
            return 1
        if a.reject:
            r = service.reject(db, a.game_id)
        else:
            r = service.confirm(db, a.game_id, a.bgg_id, BggFetcher())
        print(f"game {a.game_id}: {r.status.value} {r.bgg_name or ''} {r.bgg_id or ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

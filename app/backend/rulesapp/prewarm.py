"""Manual content pre-generation: python -m rulesapp.prewarm --game <id> [--game <id> ...] [--max N]
Only queues jobs (overview + quiz, one language, base documents); the backend worker executes them."""
from __future__ import annotations

import argparse

from sqlalchemy.orm import Session

from .db import get_engine


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", type=int, action="append", required=True, help="game id (repeatable)")
    ap.add_argument("--max", type=int, default=None, help="cap on prewarm jobs per game")
    ap.add_argument("--lang", choices=["uk", "en"], default="uk", help="content language (default uk)")
    a = ap.parse_args(argv)
    from .content import service
    rc = 0
    with Session(get_engine()) as db:
        for gid in a.game:
            try:
                ids = service.enqueue_prewarm(db, gid, langs=(a.lang,), max_jobs=a.max)
                print(f"game {gid}: queued {len(ids)} job(s) {ids}")
            except (service.GameNotFound, service.GameNotReady) as e:
                print(f"game {gid}: skipped ({type(e).__name__})")
                rc = 1
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

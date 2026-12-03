"""Queue (re)generation of overview / checklist / quiz content for games after a PROMPT_VERSION bump.

It only creates `content` jobs (the same ones the API creates); the running backend worker executes them through the
router (limits_system.yaml, no cerebras), one after another. Idempotent and resumable: a key that is already cached or
already queued/running is skipped, so rerunning after an interruption or a quota reset continues where it stopped.

  python scripts/system_regen_content.py --games all --kinds overview,checklist --lang uk [--dry-run] [--wait]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app" / "backend"), str(ROOT / "src")]

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

KINDS = ("overview", "checklist", "quiz")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", default="all", help="comma-separated game ids or slugs, or 'all' (ready games)")
    ap.add_argument("--kinds", default="overview,checklist", help="comma-separated: overview,checklist,quiz")
    ap.add_argument("--lang", choices=["uk", "en"], default="uk")
    ap.add_argument("--dry-run", action="store_true", help="only list what would be queued")
    ap.add_argument("--incomplete-only", action="store_true",
                    help="regenerate only rows that fail the quality gate (overview >= 4 sections incl. goal+end+turn/"
                         "setup, checklist >= 6 items, quiz >= 5 questions) and rows missing for the current prompt "
                         "version; complete rows are skipped. Rows without `quality` are evaluated by counting.")
    ap.add_argument("--wait", action="store_true", help="poll until the queued jobs finish (Ctrl+C is safe)")
    a = ap.parse_args(argv)
    kinds = [k.strip() for k in a.kinds.split(",") if k.strip()]
    if any(k not in KINDS for k in kinds):
        ap.error(f"kinds must be among {KINDS}")

    import rulesapp.jobs  # noqa: F401  (import order avoids a circular import)
    from rulesapp import models as m
    from rulesapp.content import service
    from rulesapp.db import get_engine

    queued: list[str] = []
    with Session(get_engine()) as db:
        games = list(db.scalars(select(m.Game).where(m.Game.status == m.GameStatus.ready).order_by(m.Game.id)))
        if a.games != "all":
            want = {x.strip() for x in a.games.split(",") if x.strip()}
            games = [g for g in games if str(g.id) in want or g.slug in want]
        for g in games:
            for kind in kinds:
                key, _ = service.resolve(db, g.id, kind, [], {}, a.lang)
                row = service.get_cached(db, key)
                replace = False
                if row is not None:
                    complete, n, attempts = service.quality_of(row)
                    info = f"{'complete' if complete else 'INCOMPLETE'}, {n} {'items' if kind != 'overview' else 'sections'}, {row.model}"
                    if complete or not a.incomplete_only:
                        print(f"{g.slug:30s} {kind:10s} cached (current prompt version; {info}) - skip")
                        continue
                    replace = True
                    if a.dry_run:
                        print(f"{g.slug:30s} {kind:10s} would REGENERATE ({info})")
                        continue
                elif a.dry_run:
                    print(f"{g.slug:30s} {kind:10s} would queue (no row for the current prompt version)")
                    continue
                j = service.find_or_create_job(db, g.id, kind, [], {}, a.lang, key, prewarm=False, replace=replace)
                queued.append(j.id)
                print(f"{g.slug:30s} {kind:10s} job {j.id}")
        print(f"games: {len(games)}, queued/active jobs: {len(queued)}")
        if a.wait and queued:
            try:
                while True:
                    db.rollback()
                    left = [j for j in db.scalars(select(m.Job).where(m.Job.id.in_(queued)))
                            if j.status in (m.JobState.queued, m.JobState.running)]
                    print(f"  waiting: {len(left)} job(s) left", flush=True)
                    if not left:
                        break
                    time.sleep(30)
            except KeyboardInterrupt:
                print("interrupted; rerun to continue")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

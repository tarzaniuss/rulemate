"""Regenerate specific content rows in-process (current code, current PROMPT_VERSIONS), through the content service and the
router (mode=system). Does NOT touch other rows.   python scripts/system_card_regen_rows.py --rows ark-nova:overview,wingspan:checklist"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app" / "backend"), str(ROOT / "src")]

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True, help="comma-separated slug:kind")
    ap.add_argument("--lang", default="uk")
    a = ap.parse_args()
    import rulesapp.jobs  # noqa: F401
    from rulesapp import models as m
    from rulesapp.content import service
    from rulesapp.db import get_engine
    from rulesapp.deps import get_router
    router = get_router()
    with Session(get_engine()) as db:
        for spec in a.rows.split(","):
            slug, kind = spec.strip().split(":")
            g = db.scalar(select(m.Game).where(m.Game.slug == slug))
            key, _ = service.resolve(db, g.id, kind, [], {}, a.lang)
            row = service.run_generation(db, router, g.id, kind, [], a.lang, key)
            print(spec, "->", row.id, row.model, row.prompt_version, (row.json or {}).get("quality"),
                  ((row.json or {}).get("support")), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Queue (re)generation of the understanding layer (contextual chunks + game model) for games.

Default: only creates `content` jobs with params.kind = "understanding" (the same ones the upload pipeline creates); the
running backend worker executes them through the router (limits_system.yaml, no cerebras). Idempotent and resumable: a game whose
current-version artefacts are complete, or that already has a queued/running job, is skipped; contexts are stored batch by batch,
so a rerun continues with the chunks that still have none.

  python scripts/system_regen_understanding.py --games all [--dry-run] [--wait]
  python scripts/system_regen_understanding.py --games 1 --inline --max-calls 30     # run in THIS process (no backend worker)

--games: comma-separated ids / slugs, or 'all' (ready games with a base document). --force queues even when the current version is
complete (the stored complete rows are only replaced by better ones). --dry-run prints the state of every game and the number of
requests a run would need (no LLM, no embeddings, nothing written). --inline: run the job here, stop before exceeding
--max-calls real LLM calls (a quota error also stops cleanly; rerun later).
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


def estimate_calls(db, game) -> dict:
    """Requests a full run would need for the missing parts (no LLM): context batches + map batches + 2 reduce (+ repairs)."""
    from rulesapp.understanding import contexts as ctxmod
    from rulesapp.understanding import gamemodel as gmmod
    from rulesapp.understanding import store
    from ragrules.llm.router import estimate_tokens
    rows = store.structural_chunks(db, game.base_document_id)
    have = set(store.context_rows(db, game.base_document_id, store.LANG))
    items = [it for it in ctxmod.make_items([{"id": c.id, "section_path": c.section_path, "pages": list(c.pages or []),
                                              "text": c.text} for c in rows]) if it.chunk_id not in have]
    ctx_batches = len(ctxmod.make_batches(items, ctxmod.outline(ctxmod.make_items(
        [{"id": c.id, "section_path": c.section_path, "pages": list(c.pages or []), "text": c.text} for c in rows])),
        estimate_tokens)) if items else 0
    cur = store.game_model_row(db, game.id, game.base_document_id, store.LANG)
    gm_calls = 0
    if rows and not (cur is not None and cur.status == "complete"):
        secs = gmmod.build_sections(rows, gmmod.CFG_DEFAULT)
        gm_calls = len(gmmod.make_batches(secs, gmmod.CFG_DEFAULT["batch_chunk_tokens"])) + 2
    return {"chunks": len(rows), "missing_contexts": len(items), "context_calls": ctx_batches, "game_model_calls": gm_calls}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", default="all", help="comma-separated game ids or slugs, or 'all' (ready games)")
    ap.add_argument("--dry-run", action="store_true", help="only list the state of every game and the estimated calls")
    ap.add_argument("--force", action="store_true", help="queue even if the current version is already complete")
    ap.add_argument("--wait", action="store_true", help="poll until the queued jobs finish (Ctrl+C is safe)")
    ap.add_argument("--inline", action="store_true", help="run the jobs in this process instead of the backend worker")
    ap.add_argument("--max-calls", type=int, default=0, help="--inline: stop before more real LLM calls than this (0 = no cap)")
    a = ap.parse_args(argv)

    import rulesapp.jobs  # noqa: F401  (import order avoids a circular import)
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.understanding import service, store

    queued: list[str] = []
    rc = 0
    with Session(get_engine()) as db:
        games = list(db.scalars(select(m.Game).where(m.Game.status == m.GameStatus.ready,
                                                     m.Game.base_document_id.is_not(None)).order_by(m.Game.id)))
        if a.games != "all":
            want = {x.strip() for x in a.games.split(",") if x.strip()}
            games = [g for g in games if str(g.id) in want or g.slug in want]
        total_calls = 0
        for g in games:
            st = store.status(db, g.id)
            label = ("current-complete" if st.get("current") else "complete(older version)" if st.get("complete") else "MISSING")
            if a.dry_run:
                est = estimate_calls(db, g)
                total_calls += 0 if st.get("current") and not a.force else est["context_calls"] + est["game_model_calls"]
                print(f"{g.id:3d} {g.slug:32s} {label:24s} contexts {st['contexts']['n']}/{st['contexts']['total']} "
                      f"game_model {st['game_model']['current_version_status']}  would need ~{est['context_calls']}+"
                      f"{est['game_model_calls']} calls")
                continue
            if a.inline:
                if st.get("current") and not a.force:
                    print(f"{g.id:3d} {g.slug:32s} {label} - skip")
                    continue
                rc |= run_inline(db, g, a.max_calls)
                continue
            jid = service.enqueue(db, g.id, force=a.force)
            if jid is None:
                print(f"{g.id:3d} {g.slug:32s} {label} - skip (complete or already queued)")
                continue
            queued.append(jid)
            print(f"{g.id:3d} {g.slug:32s} {label} job {jid}")
        if a.dry_run:
            print(f"games: {len(games)}, estimated LLM calls for the missing parts: ~{total_calls} (repairs not counted)")
            return 0
        print(f"games: {len(games)}, queued jobs: {len(queued)}")
        if a.wait and queued:
            try:
                while True:
                    db.rollback()
                    jobs = list(db.scalars(select(m.Job).where(m.Job.id.in_(queued))))
                    left = [j for j in jobs if j.status in (m.JobState.queued, m.JobState.running)]
                    print(f"  waiting: {len(left)} job(s) left; failed so far: "
                          f"{sum(1 for j in jobs if j.status == m.JobState.failed)}", flush=True)
                    if not left:
                        break
                    time.sleep(30)
                for j in jobs:
                    if j.status == m.JobState.failed:
                        print(f"  job {j.id} (game {j.game_id}) FAILED: {(j.error or '')[:200]}")
                        rc = 1
            except KeyboardInterrupt:
                print("interrupted; rerun to continue")
    return rc


class CapReached(BaseException):
    pass


def run_inline(db, game, max_calls: int) -> int:
    """Run the understanding job for one game in this process (real router, system mode)."""
    from rulesapp.deps import make_router
    from rulesapp.understanding import service
    router = make_router()
    if max_calls:
        real = router.complete

        state = {"n": 0}

        def capped(*args, **kw):
            if state["n"] >= max_calls:
                raise CapReached()
            state["n"] += 1
            return real(*args, **kw)
        router.complete = capped
    print(f"{game.id} {game.slug}: running inline", flush=True)
    try:
        out = service.run(db, router, game.id, log_fn=lambda s: print(s, flush=True))
    except CapReached:
        print(f"  stopped: --max-calls {max_calls} reached (rerun to continue)")
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"  stopped: {type(e).__name__}: {str(e)[:200]} (rerun to continue)")
        return 1
    print({k: out.get(k) for k in ("contexts", "game_model", "llm_calls", "prompt_tokens", "completion_tokens",
                                   "max_request_tokens", "models", "seconds")}, flush=True)
    print("  after:", out["after"], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

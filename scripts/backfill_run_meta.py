"""Add a `meta` section (backfilled: true) to config.yaml of already finished runs.

git.commit = last commit BEFORE the run start (first results.jsonl created_at, else mtime).
Packages/hardware are the CURRENT ones (packages_as_of_backfill: true). Idempotent.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ragrules.runmeta import hardware_info, package_versions  # noqa: E402

RUNS = ["2026-10-07_parse_textlayer", "2026-10-07_parse_pymupdf_layout", "2026-10-08_parse_docling",
        "2026-10-08_parse_mineru", "2026-10-08_parse_gold", "2026-10-07_parse_docling",
        "2026-10-08_parse_mineru_vlm", "2026-10-08_parse_layout_residual",
        "2026-10-08_parse_layout_residual_geom"]


def start_time(run: Path) -> str:
    rp = run / "results.jsonl"
    if rp.exists():
        with rp.open(encoding="utf-8") as f:
            for ln in f:
                if ln.strip():
                    try:
                        t = json.loads(ln).get("created_at")
                    except ValueError:
                        t = None
                    if t:
                        return t
                    break
        return dt.datetime.fromtimestamp(rp.stat().st_mtime, dt.timezone.utc).isoformat()
    return dt.datetime.fromtimestamp(run.stat().st_mtime, dt.timezone.utc).isoformat()


def git(*args) -> str | None:
    try:
        r = subprocess.run(["git", *args], capture_output=True, text=True, cwd=ROOT, timeout=20)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    pk, hw = package_versions(), hardware_info()
    for name in RUNS:
        run = ROOT / "runs" / name
        t = start_time(run)
        commit = git("log", f"--before={t}", "-1", "--format=%H") or None
        cp = run / "config.yaml"
        cfg = (yaml.safe_load(cp.read_text(encoding="utf-8")) or {}) if cp.exists() else {}
        if cfg.get("meta", {}).get("backfilled") is not True and cfg.get("meta"):
            print(f"{name}: has real meta, skipped")
            continue
        cfg["meta"] = {"backfilled": True, "run_started_at": t,
                       "git": {"commit": commit, "branch": None, "dirty": None, "dirty_files": None},
                       "packages": pk, "packages_as_of_backfill": True, "hardware": hw,
                       "python": sys.version.split()[0], "seed": None,
                       "created_at": dt.datetime.now(dt.timezone.utc).isoformat()}
        cp.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        print(f"{name}: start {t} commit {commit}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

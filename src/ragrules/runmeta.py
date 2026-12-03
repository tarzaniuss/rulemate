"""Run metadata for reproducibility: git state, package versions, hardware, seed.

Used by scripts to write `config.yaml` (args + `meta`). Never raises: anything
unavailable is recorded as null.
"""
from __future__ import annotations

import datetime as dt
import importlib.metadata as md
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]

PACKAGES = ["pymupdf", "pymupdf4llm", "pymupdf_layout", "docling", "torch", "torchvision",
            "transformers", "sentence-transformers", "qdrant-client", "litellm", "bm25s",
            "pydantic", "numpy"]


def _run(cmd: list[str], timeout: int, cwd: Path | None = None) -> str | None:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd,
                           encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return None
    if r.returncode != 0:
        return None
    return r.stdout.strip()


def git_info(cwd: Path | None = None) -> dict | None:
    cwd = cwd or ROOT
    commit = _run(["git", "rev-parse", "HEAD"], 10, cwd)
    if not commit:
        return None
    branch = _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], 10, cwd)
    status = _run(["git", "status", "--porcelain"], 20, cwd) or ""
    files = [ln[3:] for ln in status.splitlines() if ln.strip()]
    return {"commit": commit, "branch": branch, "dirty": bool(files), "dirty_files": files[:20]}


def package_versions(extra: list[str] | tuple = ()) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for name in [*PACKAGES, *extra]:
        try:
            out[name] = md.version(name)
        except Exception:  # noqa: BLE001
            out[name] = None
    out["mineru"] = mineru_version()
    return out


def mineru_version() -> str | None:
    py = os.environ.get("MINERU_PYTHON")
    if not py:
        py = str(Path.home() / "anaconda3" / "envs" / "mineru" / "python.exe")
    if not Path(py).exists():
        return None
    return _run([py, "-c", "import importlib.metadata as m; print(m.version('mineru'))"], 30)


def gpu_info() -> list[dict] | None:
    out = _run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits"], 10)
    if not out:
        return None
    gpus = []
    for ln in out.splitlines():
        parts = [p.strip() for p in ln.split(",")]
        if len(parts) < 3:
            continue
        try:
            vram = round(float(parts[1]) / 1024, 1)
        except ValueError:
            vram = None
        gpus.append({"name": parts[0], "vram_gb": vram, "driver": parts[2]})
    return gpus or None


def hardware_info() -> dict:
    cpu = platform.processor() or None
    ram = None
    try:
        import psutil
        ram = round(psutil.virtual_memory().total / 1024**3, 1)
    except Exception:  # noqa: BLE001
        pass
    cuda = None
    try:
        import torch
        cuda = bool(torch.cuda.is_available())
    except Exception:  # noqa: BLE001
        pass
    return {"cpu": cpu, "cores_logical": os.cpu_count(), "ram_gb": ram,
            "gpu": gpu_info(), "cuda_available": cuda}


def run_metadata(seed: int | None = None, extra_packages: list[str] | tuple = ()) -> dict:
    return {
        "git": git_info(),
        "packages": package_versions(extra_packages),
        "hardware": hardware_info(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "seed": seed,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }


def write_config(out_dir, args: dict, **kw) -> dict:
    """Write out_dir/config.yaml = {existing keys, args..., meta}. Keys already in the file
    (e.g. `retries`) are kept. With keep_meta=True an existing `meta` is not replaced."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "config.yaml"
    old: dict[str, Any] = {}
    if path.exists():
        try:
            old = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            old = {}
    cfg = {**old, **args}
    keep_meta = kw.pop("keep_meta", False)
    if not (keep_meta and old.get("meta")):
        cfg["meta"] = run_metadata(**kw)
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return cfg

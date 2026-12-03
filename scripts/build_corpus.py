"""Build the pilot corpus registry (T1.1).

Run: python scripts/build_corpus.py --config experiments/corpus.yaml [--groups main,addon_test,random] [--dry-run]
Resumable: documents already in the registry with a PDF and no error are skipped.
--dry-run: only checks via the API whether a PDF link exists; downloads nothing, writes nothing.
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.corpus import api, registry  # noqa: E402
from ragrules.corpus.download import download_pdf, sha256_file  # noqa: E402
from ragrules.corpus.inspect import inspect_pdf  # noqa: E402

REG = ROOT / "data" / "registry.jsonl"
PDF_DIR = ROOT / "data" / "pdfs"


def explicit_items(cfg, groups):
    seen = set()
    for g in groups:
        for it in cfg["groups"].get(g, []):
            key = it.get("id") or it["api_id"]
            if key in seen:
                continue
            seen.add(key)
            yield g, it


def random_candidates(cfg, taken):
    rc = cfg["random"]
    pool: dict[str, api.GameEntry] = {}
    for q in rc["queries"]:
        try:
            for e in api.search(q):
                if e.pdf_url and e.api_id not in taken:
                    pool[e.api_id] = e
        except Exception as ex:
            print(f"[random] search {q!r} failed: {ex}")
    ids = sorted(pool)
    random.Random(rc["seed"]).shuffle(ids)
    return [pool[i] for i in ids[: rc["n"]]]


def process(row_base, pdf_url, local_path, dry):
    doc_id = row_base["id"]
    existing = registry.load(REG).get(doc_id)
    if existing and not existing.error and existing.sha256 and (
            ROOT / (existing.local_path or "__none__")).exists():
        print(f"[skip] {doc_id}: already in registry")
        return
    if dry:
        return
    row = dict(row_base)
    try:
        if local_path:
            path = ROOT / local_path
            sha = sha256_file(path)
        else:
            path, sha, dl = download_pdf(pdf_url, doc_id, PDF_DIR, existing.sha256 if existing else None)
            print(f"[{'download' if dl else 'cached'}] {doc_id}")
        info = inspect_pdf(path)
        row.update(sha256=sha, pages=info["pages"], language=info["language"], is_scan=info["is_scan"],
                   local_path=str(path.relative_to(ROOT)).replace("\\", "/"), error=None)
        print(f"[ok] {doc_id}: {info['pages']} p, lang={info['language']}, scan={info['is_scan']}")
    except Exception as ex:
        row.update(error=f"{type(ex).__name__}: {ex}")
        print(f"[ERROR] {doc_id}: {row['error']}")
    registry.upsert(REG, row)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--groups", default="main,addon_test,random")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8"))
    groups = a.groups.split(",")
    found = missing = 0
    missing_ids = []
    taken: set[str] = set()
    for g, it in explicit_items(cfg, [x for x in groups if x != "random"]):
        doc_id = it.get("id") or it["api_id"]
        taken.add(doc_id)
        base = dict(id=doc_id, game=it["game"], kind=it["kind"], base_document_id=it.get("base"), group=g,
                    title=it["game"], language="unknown", source_url="", sha256="", pages=0, is_scan=None,
                    api_language=None, local_path=None, error=None)
        if it.get("local"):
            ok = (ROOT / it["local"]).exists()
            print(f"[{g}] {doc_id}: local {it['local']} {'FOUND' if ok else 'MISSING'}")
            found, missing = found + ok, missing + (not ok)
            if not ok:
                missing_ids.append(doc_id)
                continue
            base.update(source_url=f"local:{it['local']}")
            process(base, None, it["local"], a.dry_run)
            continue
        try:
            e = api.get(it["api_id"])
        except Exception as ex:
            e = None
            print(f"[{g}] {doc_id}: API error {ex}")
        if e and e.pdf_url:
            found += 1
            print(f"[{g}] {doc_id}: FOUND {e.pdf_url}")
            base.update(title=e.title, source_url=e.pdf_url, api_language=e.api_language)
            process(base, e.pdf_url, None, a.dry_run)
        else:
            missing += 1
            missing_ids.append(doc_id)
            print(f"[{g}] {doc_id}: NOT FOUND")
            if not a.dry_run:
                base.update(error="not found in API")
                registry.upsert(REG, base)
    if "random" in groups:
        cands = random_candidates(cfg, taken)
        for e in cands:
            print(f"[random] {e.api_id}: FOUND {e.pdf_url}")
            base = dict(id=e.api_id, game=e.title, title=e.title, kind=None, base_document_id=None,
                        group="random", language="unknown", source_url=e.pdf_url, sha256="", pages=0,
                        is_scan=None, api_language=e.api_language, local_path=None, error=None)
            process(base, e.pdf_url, None, a.dry_run)
        print(f"[random] selected {len(cands)} of n={cfg['random']['n']}")
    print(f"SUMMARY explicit: found={found} missing={missing} {missing_ids}")


if __name__ == "__main__":
    main()

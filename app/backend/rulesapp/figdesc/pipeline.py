"""Index-time step of game preparation: detect figure regions of a document, describe them (vision model through the router,
role content), keep the checked ones as figdesc chunks (figdesc/store.py). Never fails the preparation: quota / model errors
leave a status file and (partial) results, the next run resumes. Settings.FIGDESC_INGEST switches it off.

State lives in DATA_DIR/figdesc/<document_id>.json: {status, reason, sha256, prompt_version, regions: n, rows: [...]}."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from ..config import get_settings
from . import describe as F
from . import store

log = logging.getLogger("rulesapp.figdesc")
MAX_REGIONS = 250        # a rulebook with more regions than this is described only up to the limit (quota guard)


def state_path(doc_id: str) -> Path:
    return get_settings().DATA_DIR / "figdesc" / f"{doc_id}.json"


def load_state(doc_id: str) -> dict:
    p = state_path(doc_id)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except Exception:  # noqa: BLE001
        return {}


def save_state(doc_id: str, st: dict) -> None:
    p = state_path(doc_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def detect_regions(pdf: Path) -> list:
    """[(k, Region with context, crop png, page text)] of the whole document (no LLM)."""
    import pymupdf
    from ragrules.parsing.pymupdf_layout import PyMuPDFLayoutParser, is_label_cluster
    from . import detect as D
    out = []
    with pymupdf.open(str(pdf)) as doc:
        lay = PyMuPDFLayoutParser()._layout_pages(pdf, list(range(1, doc.page_count + 1)))
        for pno in range(1, doc.page_count + 1):
            page = doc[pno - 1]
            boxes = lay.get(pno, [])
            lb = [(b["x0"], b["y0"], b["x1"], b["y1"]) for b in boxes
                  if b["boxclass"] == "text" and is_label_cluster(b.get("textlines") or [])]
            regs, _ = D.detect_page(page, pno, boxes, lb)
            titles = [(b["y1"], " ".join(s["text"].strip() for ln in (b.get("textlines") or []) for s in ln.get("spans", []))
                       .strip()) for b in boxes if b["boxclass"] in ("title", "section-header")]
            for i, r in enumerate(regs):
                D.attach_context(page, r, titles)
                out.append((i, r, D.render_crop(page, r.bbox), page.get_text()))
    return out


def describe_document(db, router, doc_id: str, pdf: Path, sha256: str | None = None, *, max_wait_s: float = 90,
                      encode=None, client=None) -> dict:
    """Detect + describe (resumes from the state file) + store + index. Returns the final state (also saved)."""
    st = load_state(doc_id)
    if st.get("sha256") != sha256 or st.get("prompt_version") != F.PROMPT_VERSION:
        st = {}
    st.update(sha256=sha256, prompt_version=F.PROMPT_VERSION)
    rows: dict[str, dict] = {r["id"]: r for r in st.get("rows", [])}
    try:
        regions = detect_regions(pdf)[:MAX_REGIONS]
        st["regions"] = len(regions)
        model = router.model_for("content")
        stop = None
        for k, r, png, ptext in regions:
            rid = store.chunk_id(doc_id, r.page, k)
            if rid in rows and not rows[rid].get("error"):
                continue
            row = {"id": rid, "page": r.page, "k": k, "bbox": list(r.bbox), "title": r.title}
            try:
                resp = router.complete(model, F.build_messages(png, r), F.MAX_COMPLETION, "figdesc", temperature=0,
                                       use_cache=True, allow_fallback=False, max_wait_s=max_wait_s)
                d = F.parse_reply(resp.text)
                row.update({"parse_failed": True} if d is None else F.check_description(d, ptext, r.context))
                row["model"] = resp.model
            except Exception as e:  # noqa: BLE001  quota / model error: keep what we have, stop, mark partial
                row["error"] = f"{type(e).__name__}: {str(e)[:160]}"
                stop = row["error"]
            rows[rid] = row
            if stop:
                break
        st["status"] = "partial" if stop else "ok"
        if stop:
            st["reason"] = stop
    except Exception as e:  # noqa: BLE001
        st["status"], st["reason"] = "error", f"{type(e).__name__}: {str(e)[:160]}"
        log.exception("figdesc detect/describe failed for %s", doc_id)
    st["rows"] = list(rows.values())
    st["updated"] = time.strftime("%Y-%m-%d")
    save_state(doc_id, st)
    st["stored"] = store_state(db, doc_id, st, encode, client)
    return st


def store_state(db, doc_id: str, st: dict, encode=None, client=None) -> dict:
    kept = store.keep_rows(st.get("rows", []))
    res = store.upsert_chunks(db, doc_id, kept)
    res.update(index=store.index_chunks(db, doc_id, encode, client), kept=len(kept))
    return res


def figdesc_stage(factory, doc_id: str, router=None) -> dict | None:
    """Hook of prepare_game_handler (after the text index of the document is ready). None when switched off / not applicable.
    Never raises."""
    s = get_settings()
    if not s.FIGDESC_INGEST or s.RULESAPP_LLM == "fake":
        return None
    try:
        from ..ingest.pipeline import download_document
        from ..models import Document
        with factory() as db:
            doc = db.get(Document, doc_id)
            if doc is None or doc.is_scan:
                return None
            pdf, sha, _ = download_document(doc)
            if router is None:
                from ..deps import get_router
                router = get_router()
            st = describe_document(db, router, doc_id, pdf, sha)
        log.info("figdesc %s: status=%s regions=%s stored=%s", doc_id, st.get("status"), st.get("regions"), st.get("stored"))
        return {k: st.get(k) for k in ("status", "reason", "regions", "stored")}
    except Exception:  # noqa: BLE001
        log.exception("figdesc stage failed for %s (skipped)", doc_id)
        return None

"""MinerU adapter: runs MinerU (separate conda env) as a subprocess -> Block.

Backends: parser `mineru` = `pipeline` with `-m txt`; parser `mineru_vlm` = MinerU2.5 VLM (`vlm-auto-engine`).
Every call runs MinerU on the WHOLE document; output cached in cache/mineru/<sha256>_<backend>/
(with meta.json: wall_s, pages, s_per_page) and filtered to `pages`. Pipeline: `-m txt` (layout model + text layer, no OCR). MinerU is
installed in its own conda env (`mineru`, version pinned 2.7.6, because 3.x/4.x
changed the CLI to markdown-only output). Python of that env comes from the
MINERU_PYTHON env var (default: <user>/anaconda3/envs/mineru/python.exe).

MinerU block type -> Block.region (read from `*_middle.json`, `para_blocks`)
    title                                   -> title (header_level = text_level from
                                               `*_content_list.json` matched by page+text, else 1)
    text, list, index, interline_equation,
    ref_text, page_footnote, code_body,
    image_footnote, table_footnote, other   -> text
    image_caption, table_caption,
    code_caption                            -> caption
    table_body                              -> table (HTML flattened to plain text, cells
                                               separated by spaces)
    image_body                              -> picture (text empty in txt mode -> dropped)
    aside_text                              -> sidebar
    header, footer, page_number, and every
    block from `discarded_blocks`           -> header_footer
Container blocks (image, table, code) are flattened: each child becomes a Block.
Block order = MinerU reading order, then the page's discarded blocks.

Coordinates: MinerU bboxes are in PDF points, top-left origin (same as PyMuPDF);
they are rescaled by (pdf page size / MinerU page_size) to be safe. On failure the error is logged, requested pages go into `self.last_failures`,
and [] is returned.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from ragrules.parsing.base import register
from ragrules.schemas import Block
from ragrules.textnorm import normalize

log = logging.getLogger(__name__)

DEFAULT_PYTHON = r"python"
CACHE_DIR = Path(__file__).resolve().parents[3] / "cache" / "mineru"
BACKEND = "pipeline"

TYPE_TO_REGION = {
    "title": "title",
    "text": "text", "list": "text", "index": "text", "interline_equation": "text",
    "ref_text": "text", "page_footnote": "text", "code_body": "text",
    "image_footnote": "text", "table_footnote": "text",
    "image_caption": "caption", "table_caption": "caption", "code_caption": "caption",
    "table_body": "table", "image_body": "picture",
    "aside_text": "sidebar",
    "header": "header_footer", "footer": "header_footer", "page_number": "header_footer",
    "discarded": "header_footer",
}
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def _span_text(span: dict) -> str:
    if span.get("type") == "table":
        html = span.get("html") or span.get("content") or ""
        return _WS.sub(" ", _TAG.sub(" ", html)).strip()
    return span.get("content") or ""


def _lines_text(lines: list[dict]) -> str:
    out = []
    for ln in lines:
        t = "".join(_span_text(s) for s in ln.get("spans", [])).strip()
        if t:
            out.append(t)
    return " ".join(out).strip()


def _leaves(block: dict):
    """Yield (type, bbox, text) for the leaf blocks of a (possibly nested) MinerU block."""
    if "blocks" in block:
        for ch in block["blocks"]:
            yield from _leaves(ch)
    else:
        yield block.get("type", "text"), block.get("bbox"), _lines_text(block.get("lines", []))


def map_middle(middle: dict, document_id: str, name: str, content_list: list | None = None,
               page_offset: int = 0, page_sizes: dict[int, tuple[float, float]] | None = None,
               ) -> list[Block]:
    """Map a MinerU middle.json dict to Blocks (page = page_idx + page_offset + 1)."""
    levels: dict[tuple[int, str], list[int]] = defaultdict(list)
    for it in content_list or []:
        if it.get("text_level"):
            levels[(it.get("page_idx", 0), normalize(it.get("text", "")))].append(int(it["text_level"]))
    blocks: list[Block] = []
    idx_on_page: dict[int, int] = defaultdict(int)
    for pi in middle.get("pdf_info", []):
        pidx = pi.get("page_idx", 0)
        page = pidx + page_offset + 1
        pw, ph = pi.get("page_size") or (None, None)
        real = (page_sizes or {}).get(page)
        sx = real[0] / pw if real and pw else 1.0
        sy = real[1] / ph if real and ph else 1.0
        items = list(pi.get("para_blocks", [])) + [
            dict(b, type="discarded") for b in pi.get("discarded_blocks", [])]
        for blk in items:
            for typ, bbox, text in _leaves(blk):
                if not text or not bbox:
                    continue
                region = TYPE_TO_REGION.get(typ, "text")
                hl = None
                if region == "title":
                    q = levels.get((pidx, normalize(text)))
                    hl = q.pop(0) if q else 1
                x0, y0, x1, y1 = bbox
                box = (float(x0 * sx), float(y0 * sy), float(x1 * sx), float(y1 * sy))
                i = idx_on_page[page]
                idx_on_page[page] += 1
                blocks.append(Block(
                    id=f"{document_id}:{name}:p{page}:b{i}", document_id=document_id, page=page,
                    bbox=box, text=text, region=region, header_level=hl,
                    section_path=[], parser=name, order=len(blocks)))
    return blocks


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class MinerUParser:
    """Parser `mineru` (pipeline backend, txt). Subclass below swaps the backend."""
    name = "mineru"
    backend = "pipeline"

    def __init__(self):
        self.last_failures: list[int] = []
        self.python = os.environ.get("MINERU_PYTHON", DEFAULT_PYTHON)
        self.last_meta: dict = {}

    def _run(self, pdf: Path, out_dir: Path) -> float:
        """Run MinerU on the whole document; return wall time in seconds."""
        with tempfile.TemporaryDirectory(prefix="mineru_") as tmp:
            cmd = [self.python, "-c", "from mineru.cli.client import main; main()",
                   "-p", str(pdf), "-o", tmp, "-b", self.backend]
            if self.backend == "pipeline":
                cmd += ["-m", "txt", "-l", "en"]
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            t0 = time.perf_counter()
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", env=env, timeout=7200)
            secs = time.perf_counter() - t0
            found = list(Path(tmp).rglob("*_middle.json"))
            if proc.returncode != 0 or not found:
                raise RuntimeError(f"mineru exit {proc.returncode}: {(proc.stderr or '')[-500:]}")
            mid = found[0]
            out_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy(mid, out_dir / "middle.json")
            cl = mid.with_name(mid.name.replace("_middle.json", "_content_list.json"))
            if cl.exists():
                shutil.copy(cl, out_dir / "content_list.json")
            return secs

    def parse(self, pdf_path, document_id, pages=None) -> list[Block]:
        """Always runs MinerU on the whole document (cached); filters to `pages` if given."""
        import pymupdf
        self.last_failures = []
        pdf = Path(pdf_path)
        wanted = sorted(set(pages)) if pages is not None else None
        out_dir = CACHE_DIR / f"{_sha256(pdf)}_{self.backend}"
        try:
            with pymupdf.open(str(pdf)) as d:
                sizes = {i + 1: (p.rect.width, p.rect.height) for i, p in enumerate(d)}
            if not (out_dir / "middle.json").exists():
                secs = self._run(pdf, out_dir)
                meta = {"backend": self.backend, "pages": len(sizes), "wall_s": round(secs, 2),
                        "s_per_page": round(secs / max(1, len(sizes)), 3)}
                (out_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
            meta_p = out_dir / "meta.json"
            self.last_meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}
            middle = json.loads((out_dir / "middle.json").read_text(encoding="utf-8"))
            cl_path = out_dir / "content_list.json"
            cl = json.loads(cl_path.read_text(encoding="utf-8")) if cl_path.exists() else None
            blocks = map_middle(middle, document_id, self.name, cl, page_sizes=sizes)
        except Exception as e:  # noqa: BLE001
            log.warning("%s failed on %s: %s", self.name, pdf, e)
            self.last_failures = list(wanted) if wanted else [0]
            return []
        if wanted is not None:
            keep = set(wanted)
            blocks = [b for b in blocks if b.page in keep]
            for o, b in enumerate(blocks):
                b.order = o
            reported = {pi.get("page_idx", 0) + 1 for pi in middle.get("pdf_info", [])}
            self.last_failures = [p for p in wanted if p not in reported]
        return blocks


register(MinerUParser)


@register
class MinerUVlmParser(MinerUParser):
    """MinerU2.5 vision-language model (vlm-auto-engine -> transformers on Windows)."""
    name = "mineru_vlm"
    backend = "vlm-auto-engine"

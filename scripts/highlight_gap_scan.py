"""How much of each cited quote is really inside the highlight rects returned by the API logic? No LLM, no DB.
Replicates app/backend/rulesapp/pdf/api.py::highlight (cited page, then page+1/page-1 if kind none; the DB-based
chunk-region level is not replicated -> such cases count as 'none', share 0).
Usage: python scripts/highlight_gap_scan.py [runs/*/results.jsonl ...]  -> reports/system/highlight_gap_scan.md"""
import glob
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend"))
sys.path.insert(0, str(ROOT / "src"))
import pymupdf as fitz  # noqa: E402

from ragrules.textnorm import normalize  # noqa: E402
from rulesapp.pdf.fitz_lock import FITZ_LOCK  # noqa: E402
from rulesapp.pdf.highlight import clean_quote, find_quote  # noqa: E402

OUT = ROOT / "reports" / "system" / "highlight_gap_scan.md"


def api_highlight(doc, page_no, quote):
    """Same flow as the endpoint. -> (Found, shown_page)"""
    f = find_quote(doc[page_no - 1], quote)
    shown = page_no
    if f.kind == "none":
        alts = [(n, find_quote(doc[n - 1], quote)) for n in (page_no + 1, page_no - 1) if 1 <= n <= doc.page_count]
        alts = [(n, r) for n, r in alts if r.rects]
        ok = [(n, r) for n, r in alts if r.kind == "exact"] or \
             [(n, r) for n, r in sorted(alts, key=lambda a: -(a[1].coverage or 0)) if (r.coverage or 0) >= 0.6][:1]
        if ok:
            shown, f = ok[0]
    return f, shown


def page_tokens(page):
    """[(token, centre_x, centre_y, bbox, raw)] for every normalized token on the page."""
    out = []
    for w in page.get_text("words"):
        r = fitz.Rect(w[:4])
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        for t in normalize(w[4]).split():
            out.append((t, cx, cy, r, w[4]))
    return out


def inside(cx, cy, rects):
    return any(r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1 for r in rects)


def span_info(page):
    spans = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            for s in ln["spans"]:
                spans.append((fitz.Rect(s["bbox"]), s["size"], bool(s["flags"] & 16), len(ln["spans"]), len(b["lines"])))
    med = statistics.median([s[1] for s in spans]) if spans else 10
    return spans, med


def classify_missing(tok, rects, spans, med):
    t, cx, cy, r, raw = tok
    if t.isdigit() or (any(ch.isdigit() for ch in raw) and len(raw) <= 4):
        return "number"
    if len(t) == 1:
        return "icon glyph / 1-letter"
    if "-" in raw or "­" in raw or "‐" in raw or "‑" in raw:
        return "hyphenated word"
    sp = next((s for s in spans if s[0].x0 - 1 <= cx <= s[0].x1 + 1 and s[0].y0 - 1 <= cy <= s[0].y1 + 1), None)
    if sp and (sp[1] > med * 1.15 or (sp[2] and sp[4] <= 2)):
        return "heading / large or bold text"
    if rects:
        ux0, ux1 = min(x.x0 for x in rects), max(x.x1 for x in rects)
        uy0, uy1 = min(x.y0 for x in rects), max(x.y1 for x in rects)
        if cx < ux0 - 2 or cx > ux1 + 2:
            return "other column / outside rect x-range"
        if cy < uy0 or cy > uy1:
            return "outside rect y-range (continues beyond/before)"
        return "inside rect span but not covered (gap between rects)"
    return "other"


def load(files):
    seen, cites = set(), []
    for f in files:
        for ln in open(f, encoding="utf8"):
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            for c in d.get("citations") or []:
                if not isinstance(c, dict) or not c.get("verified") or not c.get("quote") or not c.get("page"):
                    continue
                doc = c.get("document_id") or c.get("doc")
                if not doc:
                    continue
                key = (doc, c["page"], c["quote"])
                if key not in seen:
                    seen.add(key)
                    cites.append((doc, c["page"], c["quote"], Path(f).parent.name))
    return cites


def main(files):
    cites = load(files)
    docs = {}
    rows, skipped = [], Counter()
    for doc, page, quote, run in cites:
        p = ROOT / "data" / "pdfs" / f"{doc}.pdf"
        if not p.is_file():
            skipped["missing_pdf"] += 1
            continue
        with FITZ_LOCK:
            d = docs.get(doc) or docs.setdefault(doc, fitz.open(p))
            if not 1 <= page <= d.page_count:
                skipped["bad_page"] += 1
                continue
            qw = normalize(clean_quote(quote)).split()
            if not qw:
                skipped["empty_quote"] += 1
                continue
            f, shown = api_highlight(d, page, quote)
            toks = page_tokens(d[shown - 1])
            hl = Counter(t[0] for t in toks if inside(t[1], t[2], f.rects))
            qc = Counter(qw)
            got = sum(min(n, hl[w]) for w, n in qc.items())
            share = got / len(qw)
            miss = []
            for w, n in qc.items():
                miss += [w] * max(0, n - hl[w])
            onpage = Counter(t[0] for t in toks)
            miss_here = [w for w in miss if onpage[w] > 0]
            miss_off = [w for w in miss if onpage[w] == 0]
            cross = None
            if miss_off:
                adj = []
                for n in (shown + 1, shown - 1):
                    if 1 <= n <= d.page_count:
                        at = Counter(t[0] for t in page_tokens(d[n - 1]))
                        adj.append((n, sum(1 for w in miss_off if at[w] > 0)))
                best = max(adj, key=lambda a: a[1], default=None)
                if best and best[1] >= max(2, 0.5 * len(miss_off)):
                    cross = best[0]
            causes = []
            if miss_here:
                spans, med = span_info(d[shown - 1])
                by_word = defaultdict(list)
                for t in toks:
                    by_word[t[0]].append(t)
                for w in miss_here:
                    occ = [t for t in by_word[w] if not inside(t[1], t[2], f.rects)] or by_word[w]
                    causes.append((w, classify_missing(occ[0], f.rects, spans, med)))
            cls = "FULL" if share >= 0.98 else "PARTIAL" if share >= 0.6 else "TINY"
            rows.append(dict(doc=doc, page=page, shown=shown, quote=quote, run=run, kind=f.kind, cov=f.coverage,
                             share=share, cls=cls, n=len(qw), miss_here=miss_here, miss_off=miss_off, cross=cross,
                             causes=causes))
    write(rows, skipped, len(cites))


def cause_of(r):
    """Main probable cause of a case."""
    if r["cls"] == "FULL" and not r["causes"] and not r["miss_off"]:
        return "-"
    if r["kind"] == "none":
        return "no match at all (kind none; chunk fallback not measured)"
    if r["cross"]:
        return "cross-page quote (continues on adjacent page)"
    c = Counter(x[1] for x in r["causes"])
    if r["miss_off"] and not r["causes"]:
        return "quote words not in page text (paraphrase / OCR / ligature)"
    return c.most_common(1)[0][0] if c else "other"


def write(rows, skipped, total):
    n = len(rows)
    cls = Counter(r["cls"] for r in rows)
    L = ["# Highlight gap scan", "",
         "Script: `scripts/highlight_gap_scan.py` (no LLM, no DB). Source: verified citations of `runs/*/results.jsonl`, "
         "deduped by (document, page, quote). Share = quote words (normalized) whose PDF-word centre lies inside a returned rect. "
         "Flow replicates the API (cited page, then page+1/page-1 if kind none); the DB chunk-region level is NOT replicated.", "",
         f"Unique citations: {total}; scanned: {n}; skipped: {dict(skipped) or 0}", "", "## Counts per class", "",
         "| class | n | share |", "|---|---|---|"]
    for k in ("FULL", "PARTIAL", "TINY"):
        L.append(f"| {k} | {cls[k]} | {cls[k] / n:.0%} |")
    L += ["", "FULL >= 0.98, PARTIAL 0.6-0.98, TINY < 0.6.", "", "## API kind x class", "",
          "| kind | FULL | PARTIAL | TINY |", "|---|---|---|---|"]
    for k in ("exact", "approx", "none"):
        L.append(f"| {k} | " + " | ".join(str(sum(1 for r in rows if r["kind"] == k and r["cls"] == c))
                                           for c in ("FULL", "PARTIAL", "TINY")) + " |")
    ex = [r for r in rows if r["kind"] == "exact"]
    L += [""]
    if ex:
        L.append(f"Kind `exact` but share < 0.98: {sum(1 for r in ex if r['cls'] != 'FULL')} of {len(ex)}; "
                 f"mean share of kind exact: {statistics.mean(r['share'] for r in ex):.3f}")
    L += [f"Pages corrected by API: {sum(1 for r in rows if r['shown'] != r['page'])}",
          f"(a) cross-page quotes (words missing on shown page, found on adjacent page): {sum(1 for r in rows if r['cross'])}",
          f"(b) citations with gaps (quote words on shown page not highlighted): {sum(1 for r in rows if r['miss_here'])}",
          f"Citations with words absent from the shown page text altogether: {sum(1 for r in rows if r['miss_off'])}", ""]
    worst = sorted(rows, key=lambda r: r["share"])[:15]
    L += ["## Worst 15", "",
          "| game | page (shown) | quote start | class | share | kind/cov | missing (first 3) | probable cause |",
          "|---|---|---|---|---|---|---|---|"]
    for r in worst:
        mw = (r["miss_here"] + r["miss_off"])[:3]
        q = r["quote"][:50].replace("|", "/").replace("\n", " ")
        L.append(f"| {r['doc']} | {r['page']}({r['shown']}) | {q} | {r['cls']} | {r['share']:.2f} | "
                 f"{r['kind']}/{r['cov']} | {', '.join(mw)} | {cause_of(r)} |")
    L += ["", "## Causes ranked by frequency (per non-FULL citation, main cause)", "", "| cause | citations |", "|---|---|"]
    for k, v in Counter(cause_of(r) for r in rows if r["cls"] != "FULL").most_common():
        L.append(f"| {k} | {v} |")
    L += ["", "## Word-level causes (missing words present on the shown page, all citations)", "",
          "| cause | words | citations affected |", "|---|---|---|"]
    wc, wcit = Counter(), defaultdict(set)
    for i, r in enumerate(rows):
        for _, c in r["causes"]:
            wc[c] += 1
            wcit[c].add(i)
    for k, v in wc.most_common():
        L.append(f"| {k} | {v} | {len(wcit[k])} |")
    L += ["", f"Words absent from the page text altogether (not classified further): {sum(len(r['miss_off']) for r in rows)}", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(L), encoding="utf8")
    print("\n".join(L))


if __name__ == "__main__":
    args = sys.argv[1:] or [str(ROOT / "runs" / "*" / "results.jsonl")]
    main([x for a in args for x in sorted(glob.glob(a))])

"""Count evidence quotes that fail strict (contiguous) matching with legacy normalisation but pass with the new one."""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.eval import evidence_check as ec  # noqa: E402
from ragrules.textnorm import words  # noqa: E402


def legacy_contiguous(quote: str, page_text: str) -> bool:
    for t in {page_text, ec._dehyphenate(page_text)}:
        tw = words(t)
        for q in {quote, ec._dehyphenate(quote)}:
            qw = words(q)
            n = len(qw)
            if n and any(tw[i:i + n] == qw for i in range(len(tw) - n + 1)):
                return True
    return False


def main() -> None:
    reg = ROOT / "data/registry.jsonl"
    rows, tot = [], {}
    for f in sorted((ROOT / "annotations/questions").glob("*.jsonl")):
        n = old_ok = new_ok = missing = 0
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            q = json.loads(line)
            for e in q.get("evidence", []):
                pdf = ec._resolve_pdf(reg, e["document_id"])
                n += 1
                if pdf is None:
                    missing += 1
                    continue
                pages = ec._pages_text(str(pdf))
                if not 1 <= e["page"] <= len(pages):
                    continue
                pt = pages[e["page"] - 1]
                o, nw = legacy_contiguous(e["quote"], pt), ec.quote_is_contiguous(e["quote"], pt)
                old_ok += o
                new_ok += nw
                if nw and not o:
                    rows.append((f.name, q["id"], e["document_id"], e["page"]))
        tot[f.name] = (n, missing, old_ok, new_ok)
    out = ROOT / "reports/tables/p2_quote_norm.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "evidence_total", "doc_missing", "strict_pass_old", "strict_pass_new", "rescued"])
        for k, (n, m, o, nw) in tot.items():
            w.writerow([k, n, m, o, nw, nw - o])
        S = [sum(v[i] for v in tot.values()) for i in range(4)]
        w.writerow(["TOTAL", S[0], S[1], S[2], S[3], S[3] - S[2]])
    print(tot, "rescued:", rows)


if __name__ == "__main__":
    main()

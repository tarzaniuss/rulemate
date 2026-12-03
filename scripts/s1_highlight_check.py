"""S1.6 acceptance: share of evidence quotes (annotations/questions/*.jsonl) that get highlight rects."""
import json, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend")); sys.path.insert(0, str(ROOT / "src"))
from rulesapp.pdf.highlight import highlight_pdf  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
seen, items = set(), []
for f in sorted((ROOT / "annotations" / "questions").glob("*.jsonl")):
    if f.stem.startswith("dev_"):
        continue
    for line in f.read_text(encoding="utf-8").splitlines():
        for e in json.loads(line).get("evidence", []):
            k = (e["document_id"], e["page"], e["quote"])
            if k not in seen and (ROOT / "data" / "pdfs" / f"{e['document_id']}.pdf").exists():
                seen.add(k); items.append(k)
random.Random(0).shuffle(items)
ok = 0
lines = []
for d, p, q in items[:N]:
    res = highlight_pdf(ROOT / "data" / "pdfs" / f"{d}.pdf", p, q)
    n = len(res[0]) if res else 0
    ok += n > 0
    lines.append(f"- {'OK  ' if n else 'MISS'} {d} p.{p} rects={n} :: {q[:110]!r}")
print(f"{ok}/{min(N, len(items))}"); print("\n".join(lines))

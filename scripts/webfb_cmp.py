"""Side-by-side compact view of several webfb runs (executor reading aid): python scripts/webfb_cmp.py runA runB ... [--n 230]"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
runs = [a for a in sys.argv[1:] if not a.startswith("--")]
n = 230
if "--n" in sys.argv:
    n = int(sys.argv[sys.argv.index("--n") + 1]); runs = [r for r in runs if r != str(n)]
qs = {json.loads(l)["id"]: json.loads(l) for l in (ROOT / "annotations/questions/webfb.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
data = {}
for r in runs:
    data[r] = {json.loads(l)["question_id"]: json.loads(l) for l in (ROOT / "cache/webfb/state" / f"{r}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
ids = [i for i in data[runs[0]]]
for i in ids:
    print(f"=== {i} [{qs[i]['qtype']}] {qs[i]['text'][:100]}")
    for r in runs:
        rec = data[r].get(i)
        if not rec:
            continue
        if "old" in rec:
            print(f"  {r[-14:]}: OLD refusal={rec['old']['refusal']} {rec['old']['answer'][:n]!r}"); continue
        res = rec["result"]; a = res["answer"]
        doms = ",".join(f"{d}:{s}" for d, s in res.get("selected", [])[:4])
        txt = (a.get("answer") or a.get("gate", "")).replace("\n", " ")[:n]
        print(f"  {r.split('_', 2)[2][:14]:14} {a['status'][:7]:7} v{a['verified']}/{a['claimed']} q={rec['queries']} sel={doms}\n      {txt}")

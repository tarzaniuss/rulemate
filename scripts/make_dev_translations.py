"""Build annotations/questions/dev_uk.jsonl and dev_pl.jsonl from agent.jsonl + bgg.jsonl (dev = 66 EN + 10 UK).
Usage: python scripts/make_dev_translations.py <dir with tr_data.py>
Texts come from tr_data.py (hand translations); evidence/scope/qtype/difficulty fields are copied from the EN original.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from tr_data import PL, UK  # noqa: E402

root = Path(__file__).resolve().parents[1]
qd = root / "annotations" / "questions"
orig = {}
for f in ("agent", "bgg"):
    for line in (qd / f"{f}.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            orig[r["id"]] = r

paired = {r["paired_with"] for r in orig.values() if r.get("paired_with")}
todo = sorted(i for i, r in orig.items() if r["language"] == "en" and i not in paired)
assert set(todo) == set(UK), (set(todo) ^ set(UK))


def make(table, lang, suffix, ids):
    out = []
    for i in ids:
        r = dict(orig[i])
        text, ans = table[i]
        r.update(id=i + suffix, text=text, reference_answer=ans, language=lang, paired_with=i)
        out.append(r)
    return out


def dump(rows, name):
    with (qd / name).open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


dump(make(UK, "uk", "_uk", todo), "dev_uk.jsonl")
pl_ids = sorted(i for i, r in orig.items() if r["language"] == "en")[:10]
assert set(pl_ids) == set(PL)
dump(make(PL, "pl", "_pl", pl_ids), "dev_pl.jsonl")
print(len(todo), len(pl_ids))

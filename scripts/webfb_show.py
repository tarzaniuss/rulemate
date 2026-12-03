"""Compact reader of a webfb state file (executor reading aid): python scripts/webfb_show.py <run-name> [id ...] [--full]"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
args = [a for a in sys.argv[1:] if not a.startswith("--")]
full = "--full" in sys.argv
run, ids = args[0], set(args[1:])
qs = {json.loads(l)["id"]: json.loads(l) for l in (ROOT / "annotations/questions/webfb.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
for l in (ROOT / "cache/webfb/state" / f"{run}.jsonl").read_text(encoding="utf-8").splitlines():
    r = json.loads(l)
    if ids and r["question_id"] not in ids:
        continue
    q = qs.get(r["question_id"], {})
    print(f"=== {r['question_id']} [{q.get('qtype')}] {q.get('text')}")
    if "old" in r:
        o = r["old"]
        print(f"  OLD refusal={o['refusal']} web={r['web_urls']}\n  {o['answer'][: (3000 if full else 700)]}")
        continue
    res = r["result"]; a = res["answer"]
    print(f"  q: {r['queries']} attempts={[(x['status'], x['verified'], x['n_selected']) for x in r['attempts']]} credits={r.get('credits')}")
    print(f"  domains={res.get('domains')} dropped_off={res.get('dropped_off_game')} enriched={res.get('enriched')}")
    print(f"  sel={res.get('selected')} status={a['status']} verified={a['verified']}/{a['claimed']}")
    print("  ANSWER:", (a.get('final_text') or a.get('answer') or a.get('gate', ''))[: (3000 if full else 800)].replace("\n", "\n   "))
    for s in a["sources"]:
        print(f"   - [{s['n']}] {s['domain']} v={s['verified']} «{s['quote'][:110]}»")
    if full:
        for c in a.get("context", []):
            print(f"   CTX{c['n']} {c['domain']} {c['score']}: {c['text'][:400]}")

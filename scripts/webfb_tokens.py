"""LLM token totals per webfb state file (executor accounting aid)."""
import json, glob, os
tot = 0
for f in sorted(glob.glob("cache/webfb/state/*.jsonl")):
    n = p = c = 0
    for l in open(f, encoding="utf-8"):
        r = json.loads(l)
        if "old" in r:
            t = r["old"]["tokens"]; p += t["prompt"]; c += t["completion"]
        else:
            t = r["result"]["answer"].get("tokens") or {}; p += t.get("prompt", 0); c += t.get("completion", 0)
            for k in ("expand_tokens",):
                p += r[k]["prompt"]; c += r[k]["completion"]
        p += r["rewrite_tokens"]["prompt"]; c += r["rewrite_tokens"]["completion"]
        n += 1
    print(f"{os.path.basename(f)[:48]:48} q={n:3} prompt={p:7} completion={c:6}")
    tot += p + c
print("TOTAL (answers of the last attempt + rewrites; retries inside a question not fully counted):", tot)

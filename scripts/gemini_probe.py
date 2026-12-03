"""Probe of Gemini 3.6/3.7/3.8 Flash availability and quality (not an LLM call for `models`; `probe` goes via the router,
mode=experiment, limits file experiments/gemini_probe_limits.yaml).

  python scripts/gemini_probe.py models            # models.list -> runs/2026-10-21_gemini_probe/models.json
  python scripts/gemini_probe.py probe MODEL [..]  # 2 prompts per model (max 2 router calls, 2 attempts each)
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "runs" / "2026-10-21_gemini_probe"
LIMITS = ROOT / "experiments" / "gemini_probe_limits.yaml"
EXCERPT = ("Each player receives 8 action cubes of one color. Keep up to 5 bird cards and discard the others; "
           "for each card you keep, discard 1 food token.")
P_A = ("From this English rulebook excerpt write a 3-sentence explanation in plain Ukrainian for a newcomer. "
       "Do not copy word for word.\n\nExcerpt:\n" + EXCERPT)
P_B = ("Answer the question using ONLY the excerpt (page 2). Return JSON only, no markdown: "
       '{"answer": "...", "citations": [{"quote": "...", "page": 2}]}. The quote must be copied VERBATIM from the excerpt.\n\n'
       "Question: what do I keep at the start?\n\nExcerpt (page 2):\n" + EXCERPT)
PATTERN = re.compile(r"3\.[5678]")


def list_models() -> None:
    import requests
    from dotenv import load_dotenv

    load_dotenv()
    key = os.environ["GEMINI_API_KEY"]
    rows, token = [], None
    while True:
        params = {"pageSize": 1000}
        if token:
            params["pageToken"] = token
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                         params=params, headers={"x-goog-api-key": key}, timeout=60)
        r.raise_for_status()
        d = r.json()
        rows += d.get("models", [])
        token = d.get("nextPageToken")
        if not token:
            break
    sel = [{"name": m["name"].removeprefix("models/"), "displayName": m.get("displayName"),
            "methods": m.get("supportedGenerationMethods"), "inputTokenLimit": m.get("inputTokenLimit"),
            "outputTokenLimit": m.get("outputTokenLimit"), "thinking": m.get("thinking")}
           for m in rows if PATTERN.search(m["name"])]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "models.json").write_text(json.dumps({"total": len(rows), "matching": sel}, indent=1), encoding="utf-8")
    print(len(rows), "models;", len(sel), "match")
    for m in sel:
        print(m["name"], ",".join(m["methods"] or []), m["inputTokenLimit"], m["outputTokenLimit"])


def parse_json(text: str):
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t), True
    except Exception:  # noqa: BLE001
        return None, False


def probe(models: list[str]) -> None:
    from ragrules.eval.citation_parse import verify_quote
    from ragrules.llm.router import Router

    r = Router(limits_path=LIMITS, mode="experiment", ledger_path=str(OUT / "ledger.jsonl"))
    OUT.mkdir(parents=True, exist_ok=True)
    res_path = OUT / "results.jsonl"
    done = set()
    if res_path.exists():
        recs = [json.loads(l) for l in res_path.read_text(encoding="utf-8").splitlines() if l]
        done = {(x["model"], x["prompt"]) for x in recs if "error_class" not in x}   # failed prompts may be retried
    only = os.environ.get("PROBE_ONLY")   # e.g. a_uk_explain: run just that prompt (quota economy)
    for model in models:
        for pid, prompt in (("a_uk_explain", P_A), ("b_json_cite", P_B)):
            if (model, pid) in done or (only and pid != only):
                print("skip", model, pid)
                continue
            rec = {"model_requested": model, "model": model, "prompt": pid}
            try:
                resp = r.complete(model, [{"role": "user", "content": prompt}], 5500, f"gemini_probe_{pid}")
                rec.update(model_used=resp.model, latency_s=round(resp.latency_s, 2), prompt_tokens=resp.prompt_tokens,
                           completion_tokens=resp.completion_tokens, reasoning_tokens=resp.reasoning_tokens,
                           finish_reason=resp.finish_reason, cached=resp.cached, text=resp.text)
                if pid == "b_json_cite":
                    obj, ok = parse_json(resp.text)
                    rec["json_valid"] = ok
                    qs = []
                    if ok and isinstance(obj, dict):
                        for c in obj.get("citations") or []:
                            q = verify_quote(c.get("quote", ""), [{"text": EXCERPT}])
                            qs.append({"quote": c.get("quote"), "page": c.get("page"), "verified": q.verified
                                       if hasattr(q, "verified") else q.ok, "coverage": q.coverage})
                    rec["quotes"] = qs
            except Exception as e:  # noqa: BLE001
                rec["error_class"] = type(e).__name__
                rec["error"] = str(e)[:600]
            with res_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(model, pid, rec.get("error_class") or f"ok {rec['latency_s']}s")
            if rec.get("error_class"):
                break   # do not burn the remaining quota of a model that fails


if __name__ == "__main__":
    if sys.argv[1] == "models":
        list_models()
    else:
        probe(sys.argv[2:])

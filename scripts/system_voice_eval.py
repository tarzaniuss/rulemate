"""Voice check (experiments/voice.yaml). Recordings come from the app with VOICE_SAVE_RECORDINGS on (cache/voice/eval).

  python scripts/system_voice_eval.py list                 -> recordings per game, matched to annotations/voice_questions.md
  python scripts/system_voice_eval.py asr [--drop STEM ...] -> both variants (plain / terms) on every matched recording:
                                                              runs/2026-11-30_voice/{results.jsonl,config.yaml,summary.md}
  python scripts/system_voice_eval.py answers              -> ask the typed and the recognised (terms) question through the
                                                              running backend (127.0.0.1:8000), blind pair sheet
                                                              annotations/voice_answers_check.md (+ key in the run folder)
Recognition needs no LLM; `answers` makes 2 normal ask calls per question."""
from __future__ import annotations

import json
import random
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

REC = ROOT / "cache" / "voice" / "eval"
QUESTIONS = ROOT / "annotations" / "voice_questions.md"
OUT = ROOT / "runs" / "2026-11-30_voice"
CFG = ROOT / "experiments" / "voice.yaml"
SHEET = ROOT / "annotations" / "voice_answers_check.md"
API = "http://127.0.0.1:8000"


def questions() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for ln in QUESTIONS.read_text(encoding="utf-8").splitlines():
        parts = [p.strip() for p in ln.split("|")]
        if len(parts) == 3 and parts[0] and not ln.startswith(("#", "Format")):
            out[parts[0]].append({"question": parts[1], "key_terms": [t.strip() for t in parts[2].split(";") if t.strip()]})
    return out


def recordings(drop: set[str]) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = defaultdict(list)
    for j in sorted(REC.glob("*.json")):
        if j.stem in drop:
            continue
        meta = json.loads(j.read_text(encoding="utf-8"))
        by[meta["slug"]].append({"stem": j.stem, **meta})
    return by


def matched(drop: set[str]) -> list[dict]:
    qs, recs = questions(), recordings(drop)
    rows = []
    for slug, items in recs.items():
        for i, r in enumerate(items):
            q = qs.get(slug, [])
            rows.append({**r, "n": i + 1, **(q[i] if i < len(q) else {"question": None, "key_terms": []})})
    return rows


def wer(ref: str, hyp: str) -> tuple[int, int]:
    from ragrules.textnorm import normalize
    r, h = normalize(ref).split(), normalize(hyp).split()
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)], len(r)


def term_hits(terms: list[str], hyp: str) -> int:
    from ragrules.textnorm import normalize
    h = f" {normalize(hyp)} "
    return sum(f" {normalize(t)} " in h for t in terms)


def cmd_list(drop: set[str]) -> None:
    for r in matched(drop):
        print(f"{r['stem']} {r['slug']} #{r['n']}: said? {r['question']!r}\n    heard: {r['text']!r}")


def cmd_asr(drop: set[str]) -> None:
    from sqlalchemy.orm import Session

    from ragrules import runmeta
    from rulesapp import models as m
    from rulesapp.config import get_settings
    from rulesapp.db import get_engine
    from rulesapp.voice import asr, hints
    rows = [r for r in matched(drop) if r["question"]]
    eng = asr.get_engine()
    OUT.mkdir(parents=True, exist_ok=True)
    runmeta.write_config(OUT, {"experiment": "voice", "config_file": str(CFG.relative_to(ROOT)),
                               "asr_model": get_settings().VOICE_ASR_MODEL, "max_hint_tokens": hints.MAX_TOKENS,
                               "dropped": sorted(drop), "recordings": len(rows)})
    res = []
    with Session(get_engine()) as db:
        for r in rows:
            audio = asr.decode_wav((REC / f"{r['stem']}.wav").read_bytes(), 600)
            game = db.get(m.Game, r["game_id"])
            hint = hints.build_hint(game.title, hints.game_terms(db, game, r["lang"]), r["lang"], eng.count_tokens)
            rec = {k: r[k] for k in ("stem", "slug", "n", "question", "key_terms", "lang")}
            rec["seconds"] = round(len(audio) / asr.SR, 2)
            for name, h in (("plain", None), ("terms", hint)):
                t = time.time()
                text = eng.transcribe(audio, r["lang"], h)
                e, n = wer(r["question"], text)
                rec[name] = {"text": text, "errors": e, "words": n, "term_hits": term_hits(r["key_terms"], text),
                             "ms": round((time.time() - t) * 1000)}
            rec["hint"] = hint
            res.append(rec)
            print(f"{r['slug']} #{r['n']}: plain {rec['plain']['errors']}/{rec['plain']['words']} "
                  f"terms {rec['terms']['errors']}/{rec['terms']['words']} | {rec['terms']['text']}")
    (OUT / "results.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in res) + "\n", encoding="utf-8")
    nt = sum(len(x["key_terms"]) for x in res)
    L = ["# Voice check: speech recognition", "", f"Protocol: experiments/voice.yaml. Recordings: {len(res)}, "
         f"words: {sum(x['plain']['words'] for x in res)}, terms to recognise: {nt}.", "",
         "| variant | WER | term hits | questions without errors | median time, ms |", "|---|---|---|---|---|"]
    for v in ("plain", "terms"):
        e = sum(x[v]["errors"] for x in res)
        w = sum(x[v]["words"] for x in res)
        th = sum(x[v]["term_hits"] for x in res)
        ok = sum(x[v]["errors"] == 0 for x in res)
        ms = sorted(x[v]["ms"] for x in res)[len(res) // 2] if res else 0
        L.append(f"| {v} | {e / max(w, 1):.1%} ({e}/{w}) | {th}/{nt} | {ok}/{len(res)} | {ms} |")
    L += ["", "| game | # | said | plain | terms |", "|---|---|---|---|---|"]
    L += [f"| {x['slug']} | {x['n']} | {x['question']} | {x['plain']['text']} | {x['terms']['text']} |" for x in res]
    (OUT / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:8]))


def ask(game_id: int, q: str) -> dict:
    req = urllib.request.Request(f"{API}/api/games/{game_id}/ask", json.dumps({"question": q}).encode("utf-8"),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


def cmd_answers() -> None:
    res = [json.loads(x) for x in (OUT / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    gid = {r["stem"]: r["game_id"] for r in matched(set())}
    pairs = []
    for r in res:
        typed, heard = r["question"], r["terms"]["text"]
        a = ask(gid[r["stem"]], typed)
        b = a if heard.strip() == typed.strip() else ask(gid[r["stem"]], heard)
        pairs.append({"stem": r["stem"], "slug": r["slug"], "typed": typed, "heard": heard, "same_text": heard.strip() == typed.strip(),
                      "typed_answer": a.get("answer"), "heard_answer": b.get("answer"),
                      "typed_refusal": a.get("refusal"), "heard_refusal": b.get("refusal")})
        print(r["slug"], r["n"], "same text" if pairs[-1]["same_text"] else "asked both")
    (OUT / "answers.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in pairs) + "\n", encoding="utf-8")
    rnd = random.Random(11)
    S, key = ["# Voice check: are the two answers the same rule facts? same / partial / different", ""], []
    for i, p in enumerate([p for p in pairs if not p["same_text"]], 1):
        first, second = [("typed", p["typed_answer"]), ("heard", p["heard_answer"])][::rnd.choice((1, -1))]
        key.append({"item": i, "stem": p["stem"], "A": first[0], "B": second[0]})
        S += [f"## {i} ({p['slug']})", f"**A:** {first[1]}", "", f"**B:** {second[1]}", "", "verdict: ", ""]
    SHEET.write_text("\n".join(S), encoding="utf-8")
    (OUT / "answers_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    args = sys.argv[1:]
    drop = set(args[args.index("--drop") + 1:]) if "--drop" in args else set()
    {"list": lambda: cmd_list(drop), "asr": lambda: cmd_asr(drop), "answers": cmd_answers}[args[0]]()

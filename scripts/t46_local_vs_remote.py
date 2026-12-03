"""T4.6(c): local Qwen3 (Ollama) vs gpt-oss-120b (Groq, reasoning low) on the SAME prompts.

Task 1: add-on detection on the 20 PDFs of the research plan (truth = experiments/corpus.yaml): kind + base game.
Task 2: block typing of 20 blocks from different games (NO ground truth: only agreement with 120b is measured).
Prompts come from ragrules.llm.probe builders (same as the Groq probes). All calls go through Router; ollama via
ragrules.llm.ollama_client (think off, temperature 0, JSON mode). Results are resumable (cache) and written to
runs/2026-10-08_limits_v2/ (section local_*), reports/tables/p4_local_vs_remote.csv.

python scripts/t46_local_vs_remote.py --local-model qwen3:8b
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.llm import ollama_client as oc  # noqa: E402
from ragrules.llm.probe import BLOCKS_DIR, truncate_tokens, _sys  # noqa: E402
from ragrules.llm.router import Router  # noqa: E402
from ragrules.schemas import Block  # noqa: E402

OUT = ROOT / "runs/2026-10-08_limits_v2"
REMOTE = "openai/gpt-oss-120b"
LABELS = ["rule", "exception", "example", "sidebar", "setup", "scoring", "end_game", "reference"]
ALIASES = {"catan": {"catan", "thesettlersofcatan", "settlersofcatan"}, "7-wonders-babel": {"babel", "7wondersbabel"}}


# ------------------------------------------------------------------ pure helpers (tested)
def norm_name(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def base_matches(model_base: str | None, truth_base: str | None) -> bool:
    """None/empty on both sides = match. Otherwise equal after normalisation or a known alias."""
    if not truth_base:
        return not norm_name(model_base) or norm_name(model_base) in ("none", "null", "na")
    acc = {norm_name(truth_base)} | ALIASES.get(truth_base, set())
    return norm_name(model_base) in acc


def parse_json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
        return d if isinstance(d, dict) else None
    except Exception:  # noqa: BLE001
        return None


def agreement(a: dict, b: dict) -> tuple[float, Counter]:
    """share of keys where labels are equal; Counter of (a_label, b_label) pairs."""
    keys = [k for k in a if k in b]
    pairs = Counter((a[k], b[k]) for k in keys)
    same = sum(v for (x, y), v in pairs.items() if x == y)
    return (same / len(keys) if keys else 0.0), pairs


def load_truth() -> dict:
    d = yaml.safe_load((ROOT / "experiments/corpus.yaml").read_text(encoding="utf-8"))
    entries = {}
    for grp in d["groups"].values():
        for e in grp:
            entries[e.get("api_id") or e.get("id")] = e
    return {i: {"kind": entries[i]["kind"], "base": entries[i].get("base")} for i in d["addon_test_ids"]}


# ------------------------------------------------------------------ prompts
def load_blocks(doc: str) -> list[Block]:
    return [Block(**json.loads(l)) for l in (ROOT / BLOCKS_DIR / f"{doc}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def doc_type_messages(doc: str) -> list[dict]:
    first = "\n".join(b.text for b in load_blocks(doc) if b.page <= 2 and b.text.strip())
    return [_sys("Classify a board game rulebook. Answer JSON only: "
                 '{"kind": "standalone|expansion|appendix|standalone_compatible", "base_game": str|null, '
                 '"evidence": "exact quote"}.'),
            {"role": "user", "content": "First pages of the PDF:\n" + truncate_tokens(first, 2500)}]


TYPING_SYS = ("Label each numbered block as one of: rule, exception, example, sidebar, setup, scoring, "
              'end_game, reference. Answer JSON: {"labels": {"0": "rule", ...}}.')


def pick_blocks(n_games: int = 10, per_game: int = 2) -> list[tuple[str, Block]]:
    """Deterministic: first n_games docs (sorted, excluding single-sheet docs) with >=2 qualifying blocks;
    blocks taken at 1/3 and 2/3 of the qualifying list."""
    out = []
    for p in sorted((ROOT / BLOCKS_DIR).glob("*.jsonl")):
        bl = [b for b in load_blocks(p.stem) if b.page >= 3 and b.region in ("text", "sidebar", "caption") and len(b.text) > 120]
        if len(bl) < 12:
            continue
        step = len(bl) // (per_game + 1)
        out += [(p.stem, bl[step * (k + 1)]) for k in range(per_game)]
        if len(out) >= n_games * per_game:
            break
    return out


def typing_messages(blocks: list[Block]) -> list[dict]:
    body = "\n\n".join(f"[{i}] {truncate_tokens(b.text, 250)}" for i, b in enumerate(blocks))
    return [_sys(TYPING_SYS), {"role": "user", "content": body}]


# ------------------------------------------------------------------ run
class Vram(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.peak, self.base, self.stop = 0, None, False

    def run(self):
        while not self.stop:
            try:
                v = int(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], text=True).split()[0])
                self.base = v if self.base is None else self.base
                self.peak = max(self.peak, v)
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.5)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--local-model", default="qwen3:8b")
    a = ap.parse_args(argv)
    LOCAL = a.local_model
    last = {}

    def ollama_tr(p, m, msgs, mct, t, e, rf):
        r = oc.transport(p, m, msgs, mct, t, e, rf)
        last["usage"] = r.usage_raw
        return r
    # one router per provider so the right transport is used
    rl = Router(transport=ollama_tr)
    rr = Router()                       # real Groq transport via litellm
    results = OUT / "results.jsonl"
    OUT.mkdir(parents=True, exist_ok=True)

    def rec(section, **kw):
        kw.update(section=section, created_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        with results.open("a", encoding="utf-8") as f:
            f.write(json.dumps(kw, ensure_ascii=False) + "\n")

    truth = load_truth()
    ids = list(truth)
    # ---- warm-up (model load) - excluded from timing
    t0 = time.monotonic()
    rl.complete(LOCAL, [{"role": "user", "content": "OK?"}], 8, "t46_warmup", use_cache=False)
    rec("local_warmup", model=LOCAL, load_s=round(time.monotonic() - t0, 2))
    vr = Vram()
    vr.start()
    time.sleep(1)
    rows = []   # for csv
    # ---- task 1
    t1 = {}
    for doc in ids:
        msgs = doc_type_messages(doc)
        out = {}
        for name, router, model, kw in (("local", rl, LOCAL, dict(use_cache=False, response_format={"type": "json_object"})),
                                        ("remote", rr, REMOTE, dict(reasoning_effort="low"))):
            r = router.complete(model, msgs, 400, "t46_doc_type", **kw)
            d = parse_json(r.text) or {}
            o = {"kind": d.get("kind"), "base": d.get("base_game"), "finish": r.finish_reason,
                 "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens, "latency_s": round(r.latency_s, 2),
                 "reasoning_tokens": r.reasoning_tokens}
            if name == "local":
                o.update(oc.timings(last["usage"]))
            out[name] = o
        t1[doc] = out
        rec("local_doc_type", doc=doc, truth=truth[doc], **{k: v for k, v in out.items()})
        print(doc, truth[doc]["kind"], "| local", out["local"]["kind"], out["local"]["base"], "| 120b", out["remote"]["kind"], out["remote"]["base"], flush=True)
    # ---- task 2
    picks = pick_blocks()
    batches = [picks[i:i + 10] for i in range(0, len(picks), 10)]
    lab = {"local": {}, "remote": {}}
    t2speed = []
    for bi, batch in enumerate(batches):
        msgs = typing_messages([b for _, b in batch])
        for name, router, model, kw in (("local", rl, LOCAL, dict(use_cache=False, response_format={"type": "json_object"})),
                                        ("remote", rr, REMOTE, dict(reasoning_effort="low"))):
            r = router.complete(model, msgs, 600, "t46_block_typing", **kw)
            d = (parse_json(r.text) or {}).get("labels", {})
            for i, (doc, b) in enumerate(batch):
                lab[name][b.id] = str(d.get(str(i), "")).lower().strip()
            if name == "local":
                t2speed.append({**oc.timings(last["usage"]), "completion_tokens": r.completion_tokens, "latency_s": round(r.latency_s, 2)})
            rec("local_block_typing_call", batch=bi, which=name, model=model, prompt_tokens=r.prompt_tokens,
                completion_tokens=r.completion_tokens, finish=r.finish_reason, latency_s=round(r.latency_s, 2))
    vr.stop = True
    time.sleep(1)

    agree, pairs = agreement(lab["local"], lab["remote"])
    ids_b = [b.id for _, b in picks]
    for (doc, b) in picks:
        rec("local_block_label", block_id=b.id, doc=doc, page=b.page, local=lab["local"][b.id], remote=lab["remote"][b.id],
            snippet=re.sub(r"\s+", " ", b.text)[:80])

    # ---- metrics
    def kind_ok(x, t):
        return x["kind"] == t["kind"]
    s = {}
    for name in ("local", "remote"):
        k = sum(kind_ok(t1[d][name], truth[d]) for d in ids)
        bs = sum(base_matches(t1[d][name]["base"], truth[d]["base"]) for d in ids)
        s[name] = {"kind_ok": k, "base_ok": bs, "both_ok": sum(kind_ok(t1[d][name], truth[d]) and base_matches(t1[d][name]["base"], truth[d]["base"]) for d in ids),
                   "wrong": [d for d in ids if not kind_ok(t1[d][name], truth[d]) or not base_matches(t1[d][name]["base"], truth[d]["base"])]}
    loc = [t1[d]["local"] for d in ids]
    spd = {"gen_tps_mean": round(sum(x["gen_tps"] or 0 for x in loc) / len(loc), 1),
           "latency_s_mean": round(sum(x["latency_s"] for x in loc) / len(loc), 2),
           "latency_s_mean_typing": round(sum(x["latency_s"] for x in t2speed) / len(t2speed), 2),
           "gen_tps_mean_typing": round(sum(x["gen_tps"] or 0 for x in t2speed) / len(t2speed), 1),
           "prompt_tps_mean": round(sum(x["prompt_tps"] or 0 for x in loc) / len(loc), 1),
           "vram_peak_mib": vr.peak, "vram_before_mib": vr.base, "vram_model_mib": (vr.peak - vr.base) if vr.base else None}
    rem = [t1[d]["remote"] for d in ids]
    spd["remote_latency_s_mean"] = round(sum(x["latency_s"] for x in rem) / len(rem), 2)
    spd["remote_completion_tokens_mean"] = round(sum(x["completion_tokens"] for x in rem) / len(rem), 1)
    spd["local_completion_tokens_mean"] = round(sum(x["completion_tokens"] for x in loc) / len(loc), 1)
    spd["local_finish_length"] = sum(1 for x in loc if x["finish"] == "length")
    res = {"model": LOCAL, "task1": s, "agreement": round(agree, 3), "n_blocks": len(ids_b),
           "n_labels_missing_local": sum(1 for b in ids_b if lab["local"][b] not in LABELS),
           "n_labels_missing_remote": sum(1 for b in ids_b if lab["remote"][b] not in LABELS),
           "pairs": {f"{x}->{y}": v for (x, y), v in pairs.items()}, "speed": spd,
           "label_dist_local": dict(Counter(lab["local"].values())), "label_dist_remote": dict(Counter(lab["remote"].values()))}
    rec("local_summary", **res)

    out_csv = ROOT / "reports/tables/p4_local_vs_remote.csv"
    out_csv.parent.mkdir(exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["task", "metric", "qwen_local", "gpt_oss_120b_low", "note"])
        w.writerow(["doc_type", "kind correct /20 (truth: corpus.yaml)", s["local"]["kind_ok"], s["remote"]["kind_ok"], LOCAL])
        w.writerow(["doc_type", "base matched /20", s["local"]["base_ok"], s["remote"]["base_ok"], "aliases applied"])
        w.writerow(["doc_type", "kind and base both correct /20", s["local"]["both_ok"], s["remote"]["both_ok"], ""])
        w.writerow(["block_typing", "agreement local vs 120b (NOT accuracy)", round(agree, 3), "", f"{len(ids_b)} blocks, no ground truth"])
        w.writerow(["speed", "latency per request, s (doc_type)", spd["latency_s_mean"], spd["remote_latency_s_mean"], "includes network for Groq"])
        w.writerow(["speed", "generation tokens/s (ollama counters)", spd["gen_tps_mean"], "", ""])
        w.writerow(["speed", "mean completion tokens (doc_type)", spd["local_completion_tokens_mean"], spd["remote_completion_tokens_mean"], "120b includes reasoning"])
        w.writerow(["vram", "model VRAM, MiB (peak minus before)", spd["vram_model_mib"], "", "nvidia-smi"])
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

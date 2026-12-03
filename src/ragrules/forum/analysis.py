"""Analysis of the forum experiment: ratings by Vadym + hidden key + run state -> shares with Wilson CIs, decision.

Decision rule (experiments/forum.yaml, fixed before the run): per source (bgg_only, se_only, both), over triggered
questions that were rated:  PASS if the lower CI bound of `useful` >= useful_min and the upper CI bound of `harmful`
<= harmful_max; FAIL if the upper CI bound of `useful` < useful_min or the lower CI bound of `harmful` > harmful_max;
otherwise BORDERLINE (add about 20 questions). n < min_n -> INSUFFICIENT."""
from __future__ import annotations

import math


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    """(share, lo, hi); n == 0 -> nan."""
    if n <= 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def classify(useful: tuple, harmful: tuple, n: int, rule: dict) -> str:
    if n < rule.get("min_n", 20):
        return "INSUFFICIENT"
    umin, hmax = rule["useful_min"], rule["harmful_max"]
    if useful[1] >= umin and harmful[2] <= hmax:
        return "PASS"
    if useful[2] < umin or harmful[1] > hmax:
        return "FAIL"
    return "BORDERLINE"


def collect_ratings(records: list[dict], key: dict, parsed: dict) -> list[dict]:
    """Rows {question_id, language, config, rating}: one per configuration (a shown answer covers all its configs)."""
    lang = {r["question_id"]: r["language"] for r in records}
    rows = []
    for qid, letters in key["questions"].items():
        for lt, cfgs in letters.items():
            rating = (parsed.get(qid) or {}).get(lt)
            for c in cfgs:
                rows.append({"question_id": qid, "language": lang.get(qid, "?"), "config": c, "rating": rating})
    return rows


def summarize(rows: list[dict], rule: dict, configs=("pdf_only", "bgg_only", "se_only", "both")) -> list[dict]:
    out = []
    for cfg in configs:
        for lang in ("all", "en", "uk"):
            rs = [r for r in rows if r["config"] == cfg and r["rating"] and (lang == "all" or r["language"] == lang)]
            n = len(rs)
            u = wilson(sum(r["rating"] == "useful" for r in rs), n)
            t = wilson(sum(r["rating"] == "ontopic" for r in rs), n)
            h = wilson(sum(r["rating"] == "harmful" for r in rs), n)
            out.append({"config": cfg, "lang": lang, "n": n, "useful": u, "ontopic": t, "harmful": h,
                        "status": classify(u, h, n, rule) if cfg != "pdf_only" else "baseline"})
    return out


def helped_hurt(rows: list[dict]) -> tuple[list[tuple], list[tuple]]:
    """helped: forum config useful while pdf_only was not; hurt: forum config harmful while pdf_only was not."""
    by = {}
    for r in rows:
        by[(r["question_id"], r["config"])] = r["rating"]
    helped, hurt = [], []
    for (qid, cfg), rt in by.items():
        if cfg == "pdf_only" or rt is None:
            continue
        base = by.get((qid, "pdf_only"))
        if rt == "useful" and base != "useful":
            helped.append((qid, cfg, base))
        if rt == "harmful" and base != "harmful":
            hurt.append((qid, cfg, base))
    return sorted(helped), sorted(hurt)


def cost_stats(records: list[dict]) -> dict:
    """Tokens and time per triggered question (rewrite + every distinct generation) and share with forum source found."""
    trig = [r for r in records if r.get("triggered")]
    toks, secs, gen_s = [], [], []
    for r in trig:
        t = sum((r.get("rewrite_tokens") or {}).get(k, 0) for k in ("prompt", "completion"))
        for c in r["configs"].values():
            if "tokens" in c:
                t += c["tokens"].get("prompt", 0) + c["tokens"].get("completion", 0)
        toks.append(t)
        secs.append(r.get("total_s", 0.0))
        gen_s.append(r.get("retrieval_s", 0.0))
    n = len(trig)
    found = {}
    for src in ("bgg", "se"):
        found[src] = (sum(bool((r.get("retrieval") or {}).get(src, {}).get("n_fragments")) for r in trig) / n) if n else float("nan")
    return {"n_all": len(records), "n_triggered": n,
            "mean_tokens": sum(toks) / n if n else float("nan"),
            "mean_total_s": sum(secs) / n if n else float("nan"),
            "mean_retrieval_s": sum(gen_s) / n if n else float("nan"), "fragments_found": found}


def exclusion_stats(records: list[dict]) -> dict:
    """Own-thread exclusion check: questions with a source thread id, how many times the own thread was dropped from
    a search result (per source), and in how many questions it ended up in a context (must be 0)."""
    with_id = [r for r in records if r.get("excluded_thread_id")]
    removed = {"bgg": 0, "se": 0}
    q_removed = 0
    for r in with_id:
        hit = False
        for src in removed:
            k = len((r.get("retrieval") or {}).get(src, {}).get("excluded_removed") or [])
            removed[src] += k
            hit = hit or k > 0
        q_removed += hit
    return {"n_all": len(records), "n_with_id": len(with_id), "n_triggered_with_id": sum(bool(r.get("triggered")) for r in with_id),
            "removed": removed, "questions_with_removal": q_removed,
            "in_context": sum(bool(r.get("own_thread_in_context")) for r in records)}


def citation_sources(records: list[dict]) -> dict:
    """Citations by the kind of the fragment that CONFIRMED them (source_kind), per configuration; only configurations
    with their own generated answer count (shared answers are counted once, under the first configuration)."""
    out: dict = {}
    for r in records:
        if not r.get("triggered"):
            continue
        for name, c in r["configs"].items():
            if "answer" not in c:
                continue
            d = out.setdefault(name, {"answers": 0, "with_citation": 0, "with_forum_citation": 0,
                                      "pdf": 0, "bgg": 0, "se": 0, "unverified": 0})
            d["answers"] += 1
            cits = c.get("citations", [])
            d["with_citation"] += bool(cits)
            d["with_forum_citation"] += any(x.get("source_kind") in ("bgg", "se") for x in cits)
            for x in cits:
                d[x.get("source_kind", "unverified")] += 1
    return out

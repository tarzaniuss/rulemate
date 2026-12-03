"""HRAG stage 4: automatic screening of the variants against V0 (no LLM), choice of the BEST variant, blind-pair data.

  python scripts/hrag_screen.py [--run-dir runs/2026-11-02_hrag] [--no-gold]

Reads runs/<date>_hrag/answers/<V>.jsonl. Writes runs/<date>_hrag/screening.json, reports/system/hrag_stage3_variants.md (tables +
full texts of 4 example questions), annotations/hrag_pairs.json (blind A/B: V0 vs BEST, fixed seed) and
annotations/hrag_pairs_key.json (the mapping; NOT committed).
Screening rules = experiments/hierarchical_rag.yaml (screening: and amendment_1). A variant FAILS if it has, against V0:
a NEW language / mixed-script / truncation / foreign / parse anomaly (anomaly in a question where V0 has none), a new refusal,
fewer recalled gold facts (threshold 0.66, scripts/system_answer_fact_recall.py), a weak-support share more than 5 points higher,
or a verified-quote share more than 5 points lower. Among passing variants the highest layer (V3 > V2 > V1) is BEST if its
proxies are not worse than those of every passing lower variant. Proxies are AUTOMATIC APPROXIMATIONS of the three qualitative
failure modes (labelled as such): they do not replace the user's reading."""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]

VARIANTS = ["V0", "V1", "V2", "V3"]
GOLD_THRESHOLD = 0.66
SUPPORT_MARGIN = 0.05
VERIFIED_MARGIN = 0.05
TERM_EXPLAIN_COS = 0.60            # = qa/cite_align.SUPPORT_THRESHOLD
DUP_TERM_COS = 0.85
SEED = 20261102
MARK = "<!-- ANALYSIS -->"
OK_LANG = {"ok", "skip", "retried", "fallback"}
EXAMPLES = [("hr_munchkin_01", "Munchkin: Як почати гру?"), ("hr_munchkin_09", "Munchkin: Скільки триває партія?"),
            ("hr_wingspan_08", "Wingspan: поясни мені ігрові терміни"), ("hr_wingspan_03", "Wingspan 03: cache")]


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


# ------------------------------------------------------------------ pure functions (unit-tested)
def stems(text: str) -> list[str]:
    """Crude language-independent word stems: lower-cased words of >= 3 letters cut to their first max(4, n-2) letters."""
    return [w[: max(4, len(w) - 2)] for w in re.findall(r"[^\W\d_]{3,}", (text or "").lower())]


def term_mentioned(term_tokens: list[str], answer_stems: set[str]) -> bool:
    return bool(term_tokens) and all(any(a.startswith(t) or t.startswith(a) for a in answer_stems) for t in term_tokens)


def concept_terms(unit: dict) -> list[str]:
    """Names of a key concept from the unit text 'Name (gloss): definition': the name and the gloss in the parentheses."""
    head = unit["text"].split(":", 1)[0]
    names = [re.sub(r"\(.*?\)", "", head).strip()] + [g.strip() for g in re.findall(r"\((.*?)\)", head)]
    return [n for n in names if n]


def tautology(answer: str, question: str, n_sentences: int) -> bool:
    """Proxy for 'a tautology / one retold sentence': at most 2 sentences and >= 60% of the answer's word stems already
    occur in the question."""
    a, q = stems(answer), set(stems(question))
    return n_sentences <= 2 and bool(a) and sum(1 for s in a if s in q) / len(a) >= 0.60


def new_anomalies(variant_rows: dict[str, dict], v0_rows: dict[str, dict], key: str) -> list[str]:
    """Ids where the variant has anomaly `key` (row['anomalies'][key] truthy) and V0 has not."""
    return sorted(i for i, r in variant_rows.items() if r["anomalies"].get(key) and not (v0_rows.get(i) or {"anomalies": {}})["anomalies"].get(key))


def choose_best(passing: list[str], proxies: dict[str, float]) -> str | None:
    """Highest layer (V3 > V2 > V1) among the passing variants whose proxy score (lower is better) is not worse than that of
    every passing lower variant."""
    order = [v for v in ("V3", "V2", "V1") if v in passing]
    for i, v in enumerate(order):
        if all(proxies[v] <= proxies[w] for w in order[i + 1:]):
            return v
    return None


def blind_order(ids: list[str], seed: int = SEED) -> dict[str, bool]:
    """id -> True when V0 is shown as A (fixed seed, one draw per id in the given order)."""
    rng = random.Random(seed)
    return {i: rng.random() < 0.5 for i in ids}


# ------------------------------------------------------------------ analysis
def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def analyse(rows: dict[str, dict], units_by_game: dict, emb, split_sentences, langmod, truncmod, terms_mod, detect_language) -> None:
    """Adds r['anomalies'], r['metrics'] to every row (in place)."""
    import numpy as np
    for r in rows.values():
        ans = r["answer"] or ""
        qlang = terms_mod.guess_lang(r["question"], detect_language(r["question"]))
        sents = [ans[a:b].strip() for a, b in split_sentences(ans) if len(ans[a:b].split()) >= 2]
        sup = r.get("support") or {}
        scored, weak = len(sup.get("scores") or {}), len(sup.get("weak_support") or [])
        cits = r.get("citations") or []
        fo = r.get("foreign") or {}
        clean_t = langmod.clean(ans)
        recheck = langmod.check(ans, qlang)
        mixed = langmod.mixed_script_words(ans)
        latin_share = langmod._foreign_sentence_share(clean_t, True) if qlang == "uk" else 0.0
        r["qlang"] = qlang
        r["anomalies"] = {
            "language": (r.get("lang_check") not in OK_LANG) or recheck in ("wrong", "unsure"),
            "mixed_script": bool(mixed),
            "foreign_latin": bool(fo.get("leaks")) or latin_share >= 0.05,
            "truncation": r.get("truncation") == "failed" or bool(truncmod.signals(None if r["refusal"] else ans, None)),
            "parse_failed": bool(r.get("parse_failed")),
            "refusal": bool(r["refusal"]) or not cits,        # a refusal flag, or an answer without any rule citation (soft refusal)
        }
        r["metrics"] = {
            "chars": len(ans), "words": len(ans.split()), "sentences": len(sents), "citations": len(cits),
            "verified": sum(1 for c in cits if c.get("verified")), "unverified": sum(1 for c in cits if c.get("verified") is False),
            "weak_support": weak, "scored_sentences": scored, "mixed_words": mixed, "latin_share": round(latin_share, 3),
            "recheck_lang": recheck, "lang_check": r.get("lang_check"),
            "latency_s": (r.get("timings") or {}).get("total_s"), "wall_s": r.get("wall_s"),
            "prompt_tokens": (r.get("tokens") or {}).get("prompt"), "completion_tokens": (r.get("tokens") or {}).get("completion"),
            "model": r.get("model"), "fallback_used": bool(r.get("fallback_used")), "requests": r.get("n_answer_requests"),
            "ctx_measured": r["context"].get("request_context_tokens_measured"), "n_chunks": r["context"].get("n_chunks"),
            "leak_labels": bool(re.search(r"Game notes|Note on the next|NOT citable|BoardGameGeek data \(", ans)),
            "bgg_in_citations": sum(1 for c in cits if "boardgamegeek" in json.dumps(c, ensure_ascii=False).lower()),
            "bgg_mentioned": "boardgamegeek" in ans.lower() or "bgg" in ans.lower(),
            "plan_present": bool((r.get("plan") or "").strip()),
            "bracket_markers": re.findall(r"\[[^\]\n]{2,80}\]", ans),     # internal labels like [doc, page] left in the text
        }
        # ---- proxies
        units = [u for u in units_by_game.get(r["game_id"], []) if u.get("kind") == "key_concept"]
        a_stems = set(stems(ans))
        mentioned, unexplained = [], []
        for u in units if sents else []:
            for name in concept_terms(u):
                toks = stems(name)
                if not term_mentioned(toks, a_stems):
                    continue
                # first sentence that mentions the term (+ the next one): is it close in meaning to the concept's definition?
                idx = next((i for i, s_ in enumerate(sents) if term_mentioned(toks, set(stems(s_)))), None)
                if idx is None:
                    continue
                win = " ".join(sents[idx: idx + 2])
                cos = float((emb([win]) @ emb([u["text"]]).T)[0, 0])
                mentioned.append(u["unit_id"])
                if cos < TERM_EXPLAIN_COS:
                    unexplained.append(u["unit_id"])
                break                                  # one count per concept
        bold = list(dict.fromkeys(b.strip(" :.").casefold() for b in re.findall(r"\*\*(.+?)\*\*", ans) if 1 <= len(b.split()) <= 4))
        dup = []
        if len(bold) >= 2:
            v = emb(bold)
            sim = v @ v.T
            for i in range(len(bold)):
                for j in range(i + 1, len(bold)):
                    if sim[i, j] >= DUP_TERM_COS and not (set(stems(bold[i])) & set(stems(bold[j]))):
                        dup.append([bold[i], bold[j]])
        r["proxies"] = {"terms_mentioned": len(mentioned), "terms_unexplained": len(unexplained),
                        "unexplained_ids": unexplained, "dup_term_pairs": dup,
                        "tautology": tautology(ans, r["question"], len(sents)), "one_sentence": len(sents) <= 1}


def gold_recall(rows_by_variant: dict[str, dict[str, dict]], thr: float) -> dict[str, dict]:
    """{variant: {question id: [facts]}} via the logic of scripts/system_answer_fact_recall.py (bge-m3 cosine >= thr)."""
    from sqlalchemy.orm import Session
    from rulesapp.db import get_engine
    fr = load_module(ROOT / "scripts" / "system_answer_fact_recall.py", "fact_recall")
    qd = {q["id"]: q for q in fr.load_jsonl(fr.QUESTIONS)}
    hq = {q["id"]: q for q in load_jsonl(ROOT / "annotations" / "questions" / "hrag_questions.jsonl")}
    qs = {i: qd[q["gold_from"]] for i, q in hq.items() if q.get("gold_from") in qd}
    emb = fr.Emb()
    out: dict[str, dict] = {}
    db = Session(get_engine())
    for v, rows in rows_by_variant.items():
        inp = [{"id": i, "game": r["game"], "answer": r["answer"], "refusal": r["refusal"],
                "context_chunk_ids": r["context"]["chunk_ids"]} for i, r in rows.items() if i in qs]
        res = fr.analyse_run(emb, db, inp, qs, thr)
        out[v] = {x["id"]: x["facts"] for x in res}
    return out


def pct(a: float, b: float) -> str:
    return f"{100 * a / b:.0f}%" if b else "-"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", default="runs/2026-11-02_hrag")
    ap.add_argument("--no-gold", action="store_true")
    ap.add_argument("--only-variants", default=",".join(VARIANTS))
    ap.add_argument("--also", default="", help="extra blind-pair files V0 vs these variants (annotations/hrag_pairs_alt_<V>.json)")
    a = ap.parse_args(argv)
    run = ROOT / a.run_dir
    from rulesapp.qa import cite_align, langcheck, terms as terms_mod, truncation
    from ragrules.corpus.inspect import detect_language
    from rulesapp.ingest import indexer
    import numpy as np
    enc = indexer.get_encoder()
    cache: dict[str, np.ndarray] = {}

    def emb(texts):
        new = [t for t in dict.fromkeys(texts) if t not in cache]
        if new:
            v = np.asarray(enc(new), dtype=np.float32)
            v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
            cache.update(zip(new, v))
        return np.stack([cache[t] for t in texts])

    units_by_game = {}
    for j in sorted((run / "game_models").glob("*.json")):
        meta = json.loads(j.read_text(encoding="utf-8"))
        if not isinstance(meta, dict) or "game_id" not in meta or not j.with_suffix(".units.jsonl").exists():
            continue
        units_by_game[meta["game_id"]] = load_jsonl(j.with_suffix(".units.jsonl"))
    variants = [v for v in a.only_variants.split(",") if v]
    data: dict[str, dict[str, dict]] = {}
    for v in variants:
        data[v] = {r["id"]: r for r in load_jsonl(run / "answers" / f"{v}.jsonl") if not r.get("error")}
    qids = [q["id"] for q in load_jsonl(ROOT / "annotations" / "questions" / "hrag_questions.jsonl")]
    complete = [i for i in qids if all(i in data[v] for v in variants)]
    for v in variants:
        data[v] = {i: data[v][i] for i in complete}
        analyse(data[v], units_by_game, emb, cite_align.split_sentences, langcheck, truncation, terms_mod, detect_language)
    gold = {} if a.no_gold else gold_recall(data, GOLD_THRESHOLD)

    # ---------------------------------------------------------------- per-variant summary
    summ: dict[str, dict] = {}
    for v in variants:
        rows = list(data[v].values())
        M = lambda k: [r["metrics"][k] for r in rows]  # noqa: E731
        scored, weak = sum(M("scored_sentences")), sum(M("weak_support"))
        ncit, nver = sum(M("citations")), sum(M("verified"))
        facts = [f for fs in gold.get(v, {}).values() for f in fs]
        ctx = [r["metrics"]["ctx_measured"] for r in rows]
        v0ctx = [data["V0"][i]["metrics"]["ctx_measured"] for i in data[v]] if "V0" in data else ctx
        ratios = [c / b for c, b in zip(ctx, v0ctx) if c and b]
        summ[v] = {
            "n": len(rows),
            "anomalies": {k: sum(1 for r in rows if r["anomalies"][k]) for k in rows[0]["anomalies"]} if rows else {},
            "gold_recalled": sum(1 for f in facts if f["recalled"]), "gold_facts": len(facts),
            "weak_support": weak, "scored_sentences": scored, "weak_share": weak / scored if scored else 0.0,
            "verified": nver, "citations": ncit, "verified_share": nver / ncit if ncit else 1.0,
            "chars_mean": sum(M("chars")) / max(len(rows), 1), "sentences_mean": sum(M("sentences")) / max(len(rows), 1),
            "latency_mean": sum(x for x in M("latency_s") if x) / max(len(rows), 1),
            "prompt_tokens_mean": sum(x for x in M("prompt_tokens") if x) / max(len(rows), 1),
            "completion_tokens_mean": sum(x for x in M("completion_tokens") if x) / max(len(rows), 1),
            "ctx_ratio_mean": sum(ratios) / len(ratios) if ratios else None,
            "ctx_ratio_min": min(ratios) if ratios else None, "ctx_ratio_max": max(ratios) if ratios else None,
            "fallback_answers": sum(1 for r in rows if r["metrics"]["fallback_used"]),
            "models": sorted({r["metrics"]["model"] for r in rows}),
            "requests_total": sum(x or 0 for x in M("requests")),
            "terms_mentioned": sum(r["proxies"]["terms_mentioned"] for r in rows),
            "terms_unexplained": sum(r["proxies"]["terms_unexplained"] for r in rows),
            "dup_term_pairs": sum(len(r["proxies"]["dup_term_pairs"]) for r in rows),
            "tautology": sum(1 for r in rows if r["proxies"]["tautology"]),
            "one_sentence": sum(1 for r in rows if r["proxies"]["one_sentence"]),
            "leak_labels": sum(1 for r in rows if r["metrics"]["leak_labels"]),
            "bracket_markers": sum(1 for r in rows if r["metrics"]["bracket_markers"]),
            "bgg_in_citations": sum(M("bgg_in_citations")), "bgg_mentioned": sum(1 for r in rows if r["metrics"]["bgg_mentioned"]),
            "plan_present": sum(1 for r in rows if r["metrics"]["plan_present"]),
        }
    # ---------------------------------------------------------------- verdicts against V0
    v0 = data.get("V0", {})
    verdict: dict[str, dict] = {}
    for v in variants:
        if v == "V0":
            continue
        new = {k: new_anomalies(data[v], v0, k) for k in ("language", "mixed_script", "foreign_latin", "truncation", "parse_failed", "refusal")}
        fails = [f"new {k}: {', '.join(ids)}" for k, ids in new.items() if ids]
        if summ[v]["gold_recalled"] < summ["V0"]["gold_recalled"]:
            fails.append(f"gold recall {summ[v]['gold_recalled']} < V0 {summ['V0']['gold_recalled']}")
        if summ[v]["weak_share"] > summ["V0"]["weak_share"] + SUPPORT_MARGIN:
            fails.append(f"weak support {summ[v]['weak_share']:.2f} > V0 {summ['V0']['weak_share']:.2f} + {SUPPORT_MARGIN}")
        if summ[v]["verified_share"] < summ["V0"]["verified_share"] - VERIFIED_MARGIN:
            fails.append(f"verified quotes {summ[v]['verified_share']:.2f} < V0 {summ['V0']['verified_share']:.2f} - {VERIFIED_MARGIN}")
        if summ[v]["fallback_answers"] > summ["V0"]["fallback_answers"]:
            fails.append("note: more answers from a fallback model (not a pass/fail item)")
            fails.pop()
        verdict[v] = {"new": new, "fails": fails, "pass": not fails}
    proxies = {v: summ[v]["terms_unexplained"] + summ[v]["dup_term_pairs"] + summ[v]["tautology"] + summ[v]["one_sentence"]
               for v in verdict}
    passing = [v for v in verdict if verdict[v]["pass"]]
    best = choose_best(passing, proxies)
    best_note = "chosen by the screening rules"
    if best is None:
        fewest = sorted(verdict, key=lambda v: (len(verdict[v]["fails"]), -("V3V2V1".find(v))))
        best = fewest[0] if fewest else None
        best_note = "NO variant passes screening: the one with the fewest failed items is used for the blind pairs (flagged)"
    out = {"run_dir": a.run_dir, "complete_questions": complete, "summary": summ, "verdict": verdict, "proxy_score": proxies,
           "passing": passing, "best": best, "best_note": best_note, "gold_threshold": GOLD_THRESHOLD}
    (run / "screening.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

    # ---------------------------------------------------------------- blind pairs
    hq = {q["id"]: q for q in load_jsonl(ROOT / "annotations" / "questions" / "hrag_questions.jsonl")}

    def side(r):
        cits = []
        for c in r.get("citations") or []:
            q = (c.get("quote_display") or c.get("quote") or "").strip()
            cits.append({"page": c.get("page"), "quote": q[:200]})
        return {"text": r["answer"], "citations": cits}

    def write_pairs(var: str, pairs_path: Path, key_path: Path) -> None:
        order = blind_order(complete)
        pairs, key = [], {}
        for i in complete:
            v0_a = order[i]
            A, B = (data["V0"][i], data[var][i]) if v0_a else (data[var][i], data["V0"][i])
            pairs.append({"id": i, "game": hq[i]["game"], "question": hq[i]["text"], "A": side(A), "B": side(B)})
            key[i] = {"A": "V0" if v0_a else var, "B": var if v0_a else "V0"}
        pairs_path.write_text(json.dumps(pairs, ensure_ascii=False, indent=1), encoding="utf-8")
        key_path.write_text(json.dumps({"best": var, "seed": SEED, "key": key}, ensure_ascii=False, indent=1), encoding="utf-8")

    ann = ROOT / "annotations"
    if best and "V0" in data and best in data:
        write_pairs(best, ann / "hrag_pairs.json", ann / "hrag_pairs_key.json")
    for var in [x for x in a.also.split(",") if x and x in data]:
        write_pairs(var, ann / f"hrag_pairs_alt_{var}.json", ann / f"hrag_pairs_alt_{var}_key.json")

    rp = ROOT / "reports" / "system" / "hrag_stage3_variants.md"
    keep = ""
    if rp.exists() and MARK in rp.read_text(encoding="utf-8"):
        keep = rp.read_text(encoding="utf-8").split(MARK, 1)[1]       # hand-written analysis below the marker survives reruns
    rp.write_text(render(out, data, gold) + MARK + keep, encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("passing", "best", "best_note", "proxy_score")}, ensure_ascii=False))
    for v, d in verdict.items():
        print(v, "PASS" if d["pass"] else "FAIL", d["fails"])
    return 0


def render(out: dict, data: dict, gold: dict) -> str:
    S, V = out["summary"], out["verdict"]
    vs = list(S)
    L = ["# HRAG stage 3 and 4: variants V0-V3, automatic screening", "",
         f"Run dir `{out['run_dir']}`; answers `answers/<variant>.jsonl`; script `scripts/hrag_run_variants.py` (answers) and "
         f"`scripts/hrag_screen.py` (this report; numbers in `screening.json`). Questions complete in all variants: "
         f"{len(out['complete_questions'])}. Protocol: `experiments/hierarchical_rag.yaml` incl. amendment_1 (product answer path, "
         f"mode system, normal context budget, equal total context). Answers are NOT cached between variants.", "",
         "## Budget equality (measured on the real first answer request)", "",
         "Context = everything before `Question:` in the user message (excerpts, context lines, game notes, BGG line). The longer "
         "instruction of V1-V3 is system prompt, not context; the 16000-token request cap is binding for long contexts, so "
         "a variant can keep slightly fewer excerpt tokens than V0 (never more).", "",
         "| variant | context tokens / V0 (mean) | min | max | mean prompt tokens (API) | mean excerpts kept |", "|---|---|---|---|---|---|"]
    for v in vs:
        s = data[v]
        nk = sum(r["metrics"]["n_chunks"] for r in s.values()) / max(len(s), 1)
        L.append(f"| {v} | {S[v]['ctx_ratio_mean']:.3f} | {S[v]['ctx_ratio_min']:.3f} | {S[v]['ctx_ratio_max']:.3f} | "
                 f"{S[v]['prompt_tokens_mean']:.0f} | {nk:.1f} |")
    L += ["", "## Screening table", "",
          "| variant | language | mixed script | foreign Latin | truncation | parse failed | refusals (flag or no citation) | gold facts recalled | weak support | verified quotes | mean chars | mean sentences | mean latency s | answers from fallback model |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for v in vs:
        s, an = S[v], S[v]["anomalies"]
        L.append(f"| {v} | {an['language']} | {an['mixed_script']} | {an['foreign_latin']} | {an['truncation']} | {an['parse_failed']} | "
                 f"{an['refusal']} | {s['gold_recalled']}/{s['gold_facts']} | {s['weak_support']}/{s['scored_sentences']} ({100 * s['weak_share']:.0f}%) | "
                 f"{s['verified']}/{s['citations']} ({100 * s['verified_share']:.0f}%) | {s['chars_mean']:.0f} | {s['sentences_mean']:.1f} | "
                 f"{s['latency_mean']:.1f} | {s['fallback_answers']} |")
    L += ["", "Numbers in the anomaly columns are counts of answers (of 18). Gold facts: the 5 Wingspan questions with `key_facts` "
          "(semantic cosine >= 0.66, scripts/system_answer_fact_recall.py). A BGG line can make a fact like the player count "
          "'recalled' in V2/V3 without the rulebook (see bgg columns below).", "",
          "## Verdict against V0", ""]
    for v, d in V.items():
        L.append(f"- **{v}: {'PASS' if d['pass'] else 'FAIL'}**" + ("" if d["pass"] else " - " + "; ".join(d["fails"])))
    L += ["", f"Passing: {out['passing'] or 'none'}. Proxy score (lower is better; unexplained terms + duplicate-term pairs + tautology + one-sentence answers): "
          f"{out['proxy_score']}. **BEST = {out['best']}** ({out['best_note']}).", "",
          "## Automatic PROXIES of the qualitative failure modes (approximations, not the user's reading)", "",
          "| variant | game terms mentioned | of them not explained | duplicate bold-term pairs | tautology (<= 2 sentences, >= 60% of stems from the question) | one-sentence answers | BGG named in answer | BGG as citation | label leaks | answers with [bracket] markers | plan present |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for v in vs:
        s = S[v]
        L.append(f"| {v} | {s['terms_mentioned']} | {s['terms_unexplained']} | {s['dup_term_pairs']} | {s['tautology']} | {s['one_sentence']} | "
                 f"{s['bgg_mentioned']} | {s['bgg_in_citations']} | {s['leak_labels']} | {s['bracket_markers']} | {s['plan_present']} |")
    L += ["", "Proxy definitions: a key concept of the game model is 'mentioned' when all stems of its name occur in the answer; "
          "'not explained' when the first mentioning sentence plus the next one has bge-m3 cosine < 0.60 with the concept's definition "
          "text; duplicate pair = two different bold terms with cosine >= 0.85 and no shared stem; tautology = <= 2 sentences and "
          ">= 60% of the answer's word stems occur in the question. Misread intent (mode 1) has no automatic proxy: read the "
          "duration questions below.", "", "## Per question", "",
          "| question | " + " | ".join(f"{v} chars/cits/weak/flags" for v in vs) + " |", "|---|" + "---|" * len(vs)]
    for i in out["complete_questions"]:
        cells = []
        for v in vs:
            r = data[v][i]
            m = r["metrics"]
            fl = "".join(k[0].upper() for k, x in r["anomalies"].items() if x)
            cells.append(f"{m['chars']}/{m['citations']}/{m['weak_support']}/{fl or '-'}")
        L.append(f"| {i} | " + " | ".join(cells) + " |")
    L += ["", "Flags: L language, M mixed script, F foreign Latin, T truncation, P parse failed, R refusal.", ""]
    if gold:
        L += ["## Gold facts per question (recalled/facts)", "", "| question | " + " | ".join(vs) + " |", "|---|" + "---|" * len(vs)]
        for i in sorted({i for v in gold for i in gold[v]}):
            L.append(f"| {i} | " + " | ".join(f"{sum(f['recalled'] for f in gold[v][i])}/{len(gold[v][i])}" for v in vs) + " |")
        L += ["", "Gold facts NOT recalled (miss class: RETRIEVAL = quote not in the context the model saw, GENERATION = in context but not in the answer, REFUSAL):", ""]
        for v in vs:
            for i in sorted(gold.get(v, {})):
                for f in gold[v][i]:
                    if not f["recalled"]:
                        L.append(f"- {v} {i}: {(f['fact'] or '')[:110]} | {f['miss_class']} | cos {f['cos']}")
        L.append("")
    L += ["## Four example questions, full answers of all variants", ""]
    for qid, title in EXAMPLES:
        if qid not in data.get("V0", {}):
            continue
        L += [f"### {title} (`{qid}`)", "", f"Question: {data['V0'][qid]['question']}", ""]
        for v in vs:
            r = data[v][qid]
            L += [f"**{v}** ({r['metrics']['chars']} chars, {r['metrics']['citations']} citations, model {r['metrics']['model']}"
                  f"{', refusal' if r['refusal'] else ''})", "", r["answer"], ""]
            if v == "V3" and r.get("plan"):
                L += [f"_Hidden plan of V3 (never shown to the user):_ {r['plan']}", ""]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())

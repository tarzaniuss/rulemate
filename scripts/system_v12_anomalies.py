"""Anomaly report for a full demo run (v12) against a previous run (v10).

  python scripts/system_v12_anomalies.py                       # defaults: 2026-10-21 v12 full vs 2026-10-20 v10
  python scripts/system_v12_anomalies.py --new runs/<dir>/results.jsonl --old runs/<dir>/results.jsonl --out reports/system/x.md

Reads only results.jsonl files. Writes one markdown report (UTF-8). Stdlib only.
Checks per answer: (a) language, (b) fixed-template bold leads, (c) truncation / unbalanced markers,
(d) stray foreign words inside Ukrainian text, (e) citations and quote verification,
(f) factual sentences without a citation span, (g) errors / latency / tokens / length / cov1 / model, (h) v10 vs v12.
Heuristics are written into the report itself.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_NEW = ROOT / "runs" / "2026-10-21_demo_final_v12_full" / "results.jsonl"
DEFAULT_OLD = ROOT / "runs" / "2026-10-20_demo_final_v10" / "results.jsonl"
DEFAULT_OUT = ROOT / "reports" / "system" / "final_v12_full.md"

TEMPLATE_LEADS = ["Мета", "Кінець гри", "Підготовка", "Хід", "Ціль гри", "Ціль", "Перемога",
                  "Початок гри", "Підсумок", "Примітка", "Важливо"]
EN_STOPWORDS = {"the", "and", "of", "to", "is", "are", "with", "for", "that", "this", "which", "you", "your",
                "must", "each", "from", "their", "can", "will", "be", "has", "have"}
CYR = re.compile(r"[\u0400-\u04FF]")
LAT = re.compile(r"[A-Za-z]")
TERMINAL = set(".!?…)»\"”'*`]:;")
ANOMALY_TYPES = [
    ("a", "language: lang_check != ok or a non-Ukrainian sentence of >=5 words"),
    ("b", "fixed-template bold lead not asked by the question"),
    ("c", "truncation: no terminal punctuation, unfinished numbered item, cut word, unbalanced ( ) or **"),
    ("d", "stray foreign word inside Ukrainian text"),
    ("e", "citation with verified = false (quote not found)"),
    ("f", "factual sentence (>=5 words) without a citation span"),
    ("g", "run error or empty answer"),
]


def clean_for_lang(text: str) -> str:
    """Drop (...) and quoted parts and bold markers, so only running text remains."""
    t = text.replace("**", "")
    for _ in range(3):
        t = re.sub(r"\([^()]*\)", " ", t)
    t = re.sub(r"«[^»]*»|“[^”]*”|\"[^\"\n]*\"", " ", t)
    return t


def sentences(text: str) -> list[tuple[int, int, str]]:
    out = []
    for m in re.finditer(r"[^.!?\n]+[.!?]?", text):
        s = m.group(0)
        if s.strip():
            out.append((m.start(), m.end(), s.strip()))
    return out


def snip(text: str, start: int = 0, end: int | None = None, width: int = 160) -> str:
    seg = text[start:end] if end is not None else text[start:]
    seg = re.sub(r"\s+", " ", seg).strip()
    return seg[:width]


def add(res: dict, key: str, msg: str) -> None:
    res["flags"][key].append(msg)


def analyse(r: dict, question: str) -> dict:
    res: dict = {"id": r["id"]}
    ans = r.get("answer") or ""
    res["error"] = r.get("error")
    res["refusal"] = bool(r.get("refusal"))
    res["len"] = len(ans)
    res["cites"] = len(r.get("citations") or [])
    res["verified"] = sum(1 for c in (r.get("citations") or []) if c.get("verified"))
    res["latency"] = r.get("latency_s")
    tok = r.get("tokens") or {}
    res["tok_prompt"] = tok.get("prompt") or 0
    res["tok_completion"] = tok.get("completion") or 0
    cs = r.get("coverage_step") or {}
    res["cov1"] = bool((cs.get("steps_n") or 0) > 0)
    res["cov_repaired"] = bool(cs.get("repaired"))
    res["model"] = r.get("model")
    res["fallback"] = bool(r.get("fallback_used"))
    res["lang_check"] = r.get("lang_check", "n/a")
    res["flags"] = {k: [] for k, _ in ANOMALY_TYPES}
    res["leads"] = len(re.findall(r"\*\*([^*\n]{1,40}?)\.?\*\*", ans))
    res["cyr_share"] = None
    if res["error"] or not ans.strip():
        add(res, "g", snip(str(res["error"] or "empty answer")))
        return res

    # (a) language
    clean = clean_for_lang(ans)
    cyr_n, lat_n = len(CYR.findall(clean)), len(LAT.findall(clean))
    res["cyr_share"] = round(cyr_n / (cyr_n + lat_n), 4) if (cyr_n + lat_n) else None
    if res["lang_check"] not in ("ok", "n/a"):
        add(res, "a", "lang_check=" + str(res["lang_check"]) + ": " + snip(ans))
    for s0, s1, sent in sentences(clean):
        words = re.findall(r"[^\W\d_]+", sent)
        if len(words) >= 5:
            cw = sum(1 for w in words if CYR.search(w))
            lw = sum(1 for w in words if LAT.search(w) and not CYR.search(w))
            if lw > cw:
                add(res, "a", "foreign sentence: " + snip(sent))
                break

    # (b) bold leads
    q = (question or "").lower()
    for m in re.finditer(r"\*\*([^*\n]{1,40}?)\.\*\*", ans):
        lead = m.group(1).strip()
        if any(lead.lower() == t.lower() for t in TEMPLATE_LEADS) and lead.lower() not in q:
            add(res, "b", snip(ans, max(0, m.start() - 20), m.end() + 80))

    # (c) truncation / balance
    tail = ans.rstrip()
    last = tail[-1] if tail else ""
    if last not in TERMINAL:
        add(res, "c", "no terminal punctuation: ..." + snip(tail[-150:]))
    last_word = re.findall(r"[^\W\d_]+$", tail)
    if last_word and len(last_word[0]) < 3 and last not in TERMINAL:
        add(res, "c", "cut word: ..." + snip(tail[-120:]))
    for m in re.finditer(r"^\s*(\d+[.)])\s+(.*)$", ans, re.M):
        body = m.group(2).rstrip()
        if body and body[-1] not in TERMINAL:
            add(res, "c", "unfinished item: " + snip(m.group(0)))
    n_open, n_close = ans.count("("), ans.count(")")
    if n_open != n_close:
        add(res, "c", "unbalanced parentheses " + str(n_open) + "/" + str(n_close))
    if ans.count("**") % 2:
        add(res, "c", "unbalanced bold markers (odd count of asterisk pairs)")

    # (d) stray foreign words
    toks = re.findall(r"\S+", clean)
    seen: set = set()
    for i in range(1, len(toks) - 1):
        w = re.sub(r"[^\w\-]", "", toks[i])
        if re.fullmatch(r"[A-Za-z][A-Za-z\-]*", w) and CYR.search(toks[i - 1]) and CYR.search(toks[i + 1]):
            if w.lower() not in seen:
                seen.add(w.lower())
                add(res, "d", "Latin word " + w + " between Cyrillic words: "
                    + snip(" ".join(toks[max(0, i - 4):i + 5])))
    if CYR.search(clean):
        for s0, s1, sent in sentences(clean):
            en = [w for w in re.findall(r"[A-Za-z]+", sent) if w.lower() in EN_STOPWORDS]
            if en and CYR.search(sent):
                add(res, "d", "English function words " + str(sorted(set(en))) + ": " + snip(sent))
                break

    # (e) quotes
    for c in r.get("citations") or []:
        if not c.get("verified"):
            add(res, "e", "unverified quote p." + str(c.get("page")) + " " + str(c.get("document_id")) + ": "
                + snip(c.get("quote") or ""))

    # (f) factual sentences without citation span (character offsets of citation_spans)
    spans = r.get("citation_spans") or []
    if not r.get("refusal") and r.get("citations") and spans:
        cited = [(s["start"], s["end"]) for s in spans if s.get("citation_indexes")]
        for s0, s1, sent in sentences(ans):
            if len(re.findall(r"[^\W\d_]+", sent)) < 5:
                continue
            if re.match(r"^\s*(\*\*|#|\d+[.)]|[-*]\s)", sent) and len(sent) < 60:
                continue
            if re.search(r"\[\d+\]", sent):
                continue
            if not any(a < s1 and b > s0 for a, b in cited):
                add(res, "f", snip(ans, s0, s1))
    return res


def load(path: Path) -> dict:
    rows: dict = {}
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            rows[r["id"]] = r
    return rows


def n_flags(res: dict) -> int:
    return sum(len(v) for v in res["flags"].values())


def n_types(res: dict) -> int:
    return sum(1 for v in res["flags"].values() if v)


def rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", default=str(DEFAULT_NEW))
    ap.add_argument("--old", default=str(DEFAULT_OLD))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    a = ap.parse_args()
    new_rows, old_rows = load(Path(a.new)), load(Path(a.old))
    ids = list(dict.fromkeys(list(old_rows) + list(new_rows)))
    qs: dict = {}
    for rows in (old_rows, new_rows):
        for k, v in rows.items():
            qs[k] = v.get("question") or ""
    new = {i: analyse(new_rows[i], qs.get(i, "")) for i in ids if i in new_rows}
    old = {i: analyse(old_rows[i], qs.get(i, "")) for i in ids if i in old_rows}
    missing_new = [i for i in ids if i not in new_rows]

    L: list = []
    w = L.append
    w("# Final v12 full run: anomaly report")
    w("")
    w("Generated by `scripts/system_v12_anomalies.py`. New run: `" + rel(Path(a.new)) + "`; comparison: `"
      + rel(Path(a.old)) + "`. All numbers are computed from these two results.jsonl files.")
    w("")
    w("Answers in new run: " + str(len(new_rows)) + " of " + str(len(ids)) + " question ids; errors: "
      + str(sum(1 for r in new_rows.values() if r.get("error"))) + "; not run: " + (", ".join(missing_new) or "none") + ".")
    w("")
    w("Heuristics: (a) Cyrillic vs Latin letters after removing (...), quoted text and ** markers; lang_check from the "
      "record (if present); foreign sentence = >=5 words with more Latin than Cyrillic words. "
      "(b) bold leads '**X.**' with X in " + ", ".join(TEMPLATE_LEADS) + " and X not in the question. "
      "(c) last character not in terminal punctuation; cut word = last word under 3 letters without punctuation; "
      "unfinished numbered item; unequal count of ( ) or odd count of **. "
      "(d) Latin word between two Cyrillic tokens, or English function word in a Ukrainian sentence (outside brackets/quotes). "
      "(e) citation.verified is false. (f) sentence >=5 words that overlaps no citation span with indexes "
      "(citation_spans character offsets; skipped for refusals). (g) error or empty answer.")
    w("")

    w("## Totals by anomaly type")
    w("")
    w("| type | meaning | v12 flagged answers | v12 flag items | v10 flagged answers | v10 flag items |")
    w("|---|---|---|---|---|---|")
    for k, desc in ANOMALY_TYPES:
        fn = sum(1 for r in new.values() if r["flags"][k])
        fi = sum(len(r["flags"][k]) for r in new.values())
        fo = sum(1 for r in old.values() if r["flags"][k])
        fio = sum(len(r["flags"][k]) for r in old.values())
        w("| (" + k + ") | " + desc + " | " + str(fn) + " | " + str(fi) + " | " + str(fo) + " | " + str(fio) + " |")
    w("| any | answers with at least one flag | " + str(sum(1 for r in new.values() if n_flags(r)))
      + " | " + str(sum(n_flags(r) for r in new.values())) + " | "
      + str(sum(1 for r in old.values() if n_flags(r))) + " | " + str(sum(n_flags(r) for r in old.values())) + " |")
    w("")

    tc = sum(r["cites"] for r in new.values())
    tv = sum(r["verified"] for r in new.values())
    refs = [i for i, r in new.items() if r["refusal"]]
    w("## Totals: refusals, citations, cost, model")
    w("")
    w("- Refusals v12: " + str(len(refs)) + " (" + (", ".join(refs) or "none") + "); v10: "
      + str(sum(1 for r in old.values() if r["refusal"])) + ".")
    w("- Citations v12: " + str(tc) + " total, verified " + str(tv) + ", unverified " + str(tc - tv)
      + "; v10: " + str(sum(r["cites"] for r in old.values())) + " total, verified "
      + str(sum(r["verified"] for r in old.values())) + ".")
    lat_new = sorted(r["latency"] for r in new.values() if isinstance(r["latency"], (int, float)))
    lat_old = [r["latency"] for r in old.values() if isinstance(r["latency"], (int, float))]
    if lat_new:
        w("- Latency v12 (s): mean %.1f, median %.1f, max %.1f; v10 mean %.1f." % (
            sum(lat_new) / len(lat_new), lat_new[len(lat_new) // 2], lat_new[-1],
            sum(lat_old) / max(1, len(lat_old))))
    w("- Tokens v12: prompt " + str(sum(r["tok_prompt"] for r in new.values())) + ", completion "
      + str(sum(r["tok_completion"] for r in new.values())) + "; v10: prompt "
      + str(sum(r["tok_prompt"] for r in old.values())) + ", completion "
      + str(sum(r["tok_completion"] for r in old.values())) + ".")
    models: dict = {}
    for r in new.values():
        models[str(r["model"])] = models.get(str(r["model"]), 0) + 1
    w("- Model actually used v12: " + str(models) + "; fallback used: "
      + str(sum(1 for r in new.values() if r["fallback"])) + ".")
    w("- cov1 (coverage step ran) v12: " + str(sum(1 for r in new.values() if r["cov1"])) + " answers, repaired "
      + str(sum(1 for r in new.values() if r["cov_repaired"])) + "; v10: "
      + str(sum(1 for r in old.values() if r["cov1"])) + ", repaired "
      + str(sum(1 for r in old.values() if r["cov_repaired"])) + ".")
    lc: dict = {}
    for r in new.values():
        lc[str(r["lang_check"])] = lc.get(str(r["lang_check"]), 0) + 1
    w("- lang_check values v12: " + str(lc) + ".")
    w("- Mean answer length (chars): v12 %.0f, v10 %.0f." % (
        sum(r["len"] for r in new.values()) / max(1, len(new)), sum(r["len"] for r in old.values()) / max(1, len(old))))
    w("")

    w("## Per question (v12 vs v10)")
    w("")
    w("| id | refusal | cites ver/total | len v10 / v12 | bold leads v10 / v12 | latency s v10 / v12 | cov1 | model | cyr share | flag types |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    for i in ids:
        r = new.get(i)
        o = old.get(i)
        if r is None:
            w("| " + i + " | - | - | - | - | - | - | NOT RUN | - | - |")
            continue
        ol = o["len"] if o else "-"
        oleads = o["leads"] if o else "-"
        olat = ("%.1f" % o["latency"]) if o and isinstance(o.get("latency"), (int, float)) else "-"
        nlat = ("%.1f" % r["latency"]) if isinstance(r.get("latency"), (int, float)) else "-"
        cs = r["cyr_share"] if r["cyr_share"] is not None else "-"
        fl = ",".join(k for k, _ in ANOMALY_TYPES if r["flags"][k]) or "-"
        w("| " + i + " | " + ("yes" if r["refusal"] else "no") + " | " + str(r["verified"]) + "/" + str(r["cites"])
          + " | " + str(ol) + " / " + str(r["len"]) + " | " + str(oleads) + " / " + str(r["leads"])
          + " | " + olat + " / " + nlat + " | " + ("yes" if r["cov1"] else "no") + " | " + str(r["model"])
          + " | " + str(cs) + " | " + fl + " |")
    w("")

    w("## Flagged answers (every flag item, snippet <= 160 chars)")
    w("")
    for k, desc in ANOMALY_TYPES:
        items = [(i, r["flags"][k]) for i, r in new.items() if r["flags"][k]]
        w("### (" + k + ") " + desc + ": " + str(len(items)) + " answers")
        w("")
        if not items:
            w("none")
            w("")
            continue
        for i, fl in items:
            for s in fl:
                w("- `" + i + "`: " + s)
        w("")

    w("## Worst 5 answers")
    w("")
    worst = sorted(new.items(), key=lambda kv: (-n_types(kv[1]), -n_flags(kv[1]), kv[0]))[:5]
    for i, r in worst:
        types = ",".join(k for k, _ in ANOMALY_TYPES if r["flags"][k])
        first = next((s for k, _ in ANOMALY_TYPES for s in r["flags"][k]), "")
        w("- `" + i + "` types [" + types + "], " + str(n_flags(r)) + " flag items; first: " + first)
    w("")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote " + str(out) + ": new " + str(len(new)) + " answers, old " + str(len(old))
          + ", flagged(new) " + str(sum(1 for r in new.values() if n_flags(r))))


if __name__ == "__main__":
    main()

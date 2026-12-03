"""Side-by-side comparison of two demo runs -> reports/system/demo_compare_<A>_vs_<B>.md (no LLM).

  python scripts/system_demo_compare.py RUN_A RUN_B [--no-align] [--out FILE]
RUN = directory, name under runs/, or a label (e.g. after_v7). Old runs/*_two_stage_ab (variant `off`) are accepted as
"before" (no mode/spans/context there: markers are computed with the local bge-m3 encoder unless --no-align).
Per question: key facts, answers with citation markers, numbered quotes + translations, flags, automatic checks and an empty
"Оцінка:" line for the human/evaluator judgment. Only ids present in both runs are compared."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend"), str(ROOT / "scripts")]

import system_demo_common as C  # noqa: E402


def with_markers(r: dict, align: bool) -> tuple[str, str]:
    """(answer text with [n] markers, note)."""
    from rulesapp.qa import cite_align as ca
    text, cits = r["answer"], r.get("citations") or []
    spans = r.get("citation_spans")
    note = ""
    if spans is None and align and cits and not r["refusal"]:
        try:
            spans = [s.to_dict() for s in ca.align(text, cits)]
            note = " (markers computed now)"
        except Exception as e:  # noqa: BLE001
            note = f" (no markers: {type(e).__name__})"
    if not spans:
        return text, note
    return ca.insert_markers(text, [ca.Span(s["start"], s["end"], list(s["citation_indexes"])) for s in spans]), note


def checks(r: dict) -> dict:
    cits = r.get("citations") or []
    ver = [c for c in cits if c.get("verified")]
    nn = r.get("numbers_not_in_sources")
    if nn is None or r.get("legacy"):      # legacy / recomputed: quotes + question (+ context numbers when stored)
        src = [c["quote"] for c in ver] + [c["quote_translation"] for c in cits if c.get("quote_translation")]
        nn = [] if r["refusal"] else C.numbers_not_in_sources(
            r["answer"], src + [r["question"]], set(r.get("context_numbers") or []))
    cov = r.get("coverage") or {}
    return {"refusal": r["refusal"], "wrong_refusal": bool(r["refusal"] and r.get("pdf_has_answer")),
            "verified": (len(ver) / len(cits)) if cits else None, "n_cit": len(cits), "numbers": nn,
            "len": len(r["answer"]), "facts": (f"{cov['n_in_model']}/{cov['n_facts']}" if cov.get("n_facts") else "-"),
            "mode": r.get("mode") or "-", "model": r.get("model") or "?"}


def fmt_v(v) -> str:
    return "-" if v is None else f"{v:.2f}"


def side(tag: str, name: str, r: dict, align: bool) -> list[str]:
    ck = checks(r)
    txt, note = with_markers(r, align)
    cont = r.get("continues")
    L = [f"#### {tag}: {name} — модель `{ck['model']}`, mode {ck['mode']}{', кеш' if r.get('cached') else ''}"
         f"{', ВІДМОВА' if r['refusal'] else ''}", ""]
    L += ["> " + ln for ln in (txt or "(порожньо)").splitlines()] + [""]
    if note:
        L += [note.strip(), ""]
    if r.get("auto_documents"):
        L += ["Авто-документи: " + ", ".join(d["title"] for d in r["auto_documents"]), ""]
    if cont:
        L += [f"Continues: **{cont.get('label')}** (сторінки {cont.get('pages')})", ""]
    for i, c in enumerate(r.get("citations") or [], 1):
        v = {True: "✓", False: "✗", None: "?"}[c.get("verified")]
        L.append(f"{i}. [{v}] {c['document_id']} p.{c['page']}: \"{(c['quote'] or '')[:300]}\"")
        if c.get("quote_translation"):
            L.append(f"   - переклад: {c['quote_translation'][:300]}")
    if r.get("citations"):
        L.append("")
    L += [f"Перевірки: довжина {ck['len']}, цитат {ck['n_cit']}, verified {fmt_v(ck['verified'])}, "
          f"факти в контексті {ck['facts']}, числа поза джерелами: {', '.join(ck['numbers']) or '-'}"
          f"{', **відмова при pdf_has_answer=true**' if ck['wrong_refusal'] else ''}", ""]
    return L


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_a")
    ap.add_argument("run_b")
    ap.add_argument("--no-align", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    pa, pb = C.resolve_run(a.run_a), C.resolve_run(a.run_b)
    A, B = C.load_run(pa), C.load_run(pb)
    ids_all = [x["id"] for x in C.load_jsonl(C.QUESTIONS)] + \
              [f"{d['id']}_t{i + 1}" for d in C.load_jsonl(C.DIALOGS) for i in range(len(d["turns"]))]
    order = {k: i for i, k in enumerate(ids_all)}
    ids = sorted(set(A) & set(B), key=lambda k: order.get(k, 10**6))
    only_a, only_b = sorted(set(A) - set(B)), sorted(set(B) - set(A))
    name = f"{pa.name}_vs_{pb.name}"
    out = Path(a.out) if a.out else ROOT / "reports" / "system" / f"demo_compare_{name}.md"
    align = not a.no_align

    L = [f"# Demo compare: {pa.name} (A) vs {pb.name} (B)", "",
         f"Спільних питань: {len(ids)}; лише в A: {len(only_a)}; лише в B: {len(only_b)}. "
         "Автоперевірки: refusal / відмова при pdf_has_answer=true / частка verified цитат / числа відповіді, яких нема в "
         "контексті і цитатах / довжина / факти еталона в контексті (n_in_model/n_facts, лише у demo-прогонах).", ""]
    L += ["| id | гра | mode A/B | відмова A/B | verified A/B | числа поза A/B | довжина A/B | факти в ctx A/B | модель A / B |",
          "|---|---|---|---|---|---|---|---|---|"]
    cks = {k: (checks(A[k]), checks(B[k])) for k in ids}
    for k in ids:
        ca_, cb_ = cks[k]
        L.append(f"| {k} | {A[k]['game']} | {ca_['mode']}/{cb_['mode']} | {int(ca_['refusal'])}/{int(cb_['refusal'])} | "
                 f"{fmt_v(ca_['verified'])}/{fmt_v(cb_['verified'])} | {len(ca_['numbers'])}/{len(cb_['numbers'])} | "
                 f"{ca_['len']}/{cb_['len']} | {ca_['facts']}/{cb_['facts']} | {ca_['model']} / {cb_['model']} |")

    def tot(i):
        cs = [cks[k][i] for k in ids]
        vs = [c["verified"] for c in cs if c["verified"] is not None]
        return (f"відмов {sum(c['refusal'] for c in cs)}, хибних відмов {sum(c['wrong_refusal'] for c in cs)}, "
                f"verified (середнє) {fmt_v(sum(vs) / len(vs) if vs else None)}, відповідей з числами поза джерелами "
                f"{sum(bool(c['numbers']) for c in cs)}, середня довжина {sum(c['len'] for c in cs) / max(len(cs), 1):.0f}")
    L += ["", f"Разом A: {tot(0)}", f"Разом B: {tot(1)}", ""]
    if only_a or only_b:
        L += [f"Лише в A: {', '.join(only_a) or '-'}", f"Лише в B: {', '.join(only_b) or '-'}", ""]
    L += ["---", ""]
    for n, k in enumerate(ids, 1):
        ra, rb = A[k], B[k]
        L += [f"## {n}. {k} — {ra['game']}", "", f"**Питання:** {rb['question']}", ""]
        if rb.get("understood_as") or ra.get("understood_as"):
            L += [f"Переписано (A / B): {ra.get('understood_as') or '-'} / {rb.get('understood_as') or '-'}", ""]
        meta = [f"qtype={rb.get('qtype') or ra.get('qtype') or '-'}", f"answer_type={rb.get('answer_type') or ra.get('answer_type') or '-'}"]
        pha = rb.get("pdf_has_answer") if rb.get("pdf_has_answer") is not None else ra.get("pdf_has_answer")
        meta.append(f"pdf_has_answer={pha}")
        L += [" · ".join(meta), ""]
        kf = rb.get("key_facts") or ra.get("key_facts") or []
        L += ["**Ключові факти (еталон):**"] + ([f"- {f.get('fact')} (p.{f.get('page')})" for f in kf] or ["- (немає: правильна відповідь = чесна відмова)"]) + [""]
        L += side("A", pa.name, ra, align) + side("B", pb.name, rb, align)
        L += ["Оцінка: ", "", "---", ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"{len(ids)} common questions -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

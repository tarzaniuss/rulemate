"""Calibration / before-after check of the citation-adding step (app/backend/rulesapp/qa/cite_refine.py) on STORED answers.
No LLM calls: bge-m3 embeddings, chunk texts from the dev DB, the stored answers of
  runs/2026-11-02_hrag/answers/V3.jsonl, runs/2026-10-22_demo_final_v14b, runs/2026-10-21_demo_final_v12b.

  python scripts/cite_add_calibrate.py thresholds   # score / margin of true (sentence, own citation) pairs vs same-game random pairs
  python scripts/cite_add_calibrate.py before_after  # what the old and the new add_missing do on the stored answers
  python scripts/cite_add_calibrate.py dedup         # sentence / clause level duplicate scores of the stored answers
Writes reports/system/cite_add_calibration.md (the numbers the code constants come from)."""
from __future__ import annotations

import json
import random
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend"))
import os  # noqa: E402

os.environ.setdefault("RULESAPP_LLM", "fake")
from rulesapp.qa import cite_align as ca, cite_refine as cr, textclean, generation  # noqa: E402
from rulesapp.qa import coverage as cov  # noqa: E402

FILES = [ROOT / "runs/2026-11-02_hrag/answers/V3.jsonl", ROOT / "runs/2026-10-22_demo_final_v14b/results.jsonl",
         ROOT / "runs/2026-10-21_demo_final_v12b/results.jsonl"]
_enc = None
_cache: dict[str, np.ndarray] = {}


def embed(texts):
    global _enc
    if _enc is None:
        from rulesapp.ingest import indexer
        _enc = indexer.get_encoder()
    miss = [t for t in dict.fromkeys(texts) if t not in _cache]
    if miss:
        v = np.asarray(_enc(miss), dtype=np.float32)
        for t, x in zip(miss, v):
            _cache[t] = x
    return np.stack([_cache[t] for t in texts])


def load_answers():
    out = []
    for f in FILES:
        for line in open(f, encoding="utf8"):
            r = json.loads(line)
            r["_file"] = f.parent.name if f.name != "V3.jsonl" else "hrag_V3"
            ids = (r.get("context") or {}).get("chunk_ids") or r.get("context_chunk_ids") or []
            r["_chunk_ids"] = ids
            if r.get("refusal") or r.get("parse_failed") or not r.get("answer") or not r.get("citations"):
                continue
            out.append(r)
    return out


def load_chunks(ids):
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker
    from rulesapp import db as d, models as m
    with sessionmaker(bind=d.get_engine(), expire_on_commit=False)() as s:
        rows = s.scalars(select(m.Chunk).where(m.Chunk.id.in_(ids))).all()
        return {c.id: SimpleNamespace(id=c.id, document_id=c.document_id, pages=c.pages, text=c.text) for c in rows}


def pct(xs, qs=(5, 25, 50, 75, 95, 99)):
    xs = np.asarray(xs, dtype=float)
    return {f"p{q}": round(float(np.percentile(xs, q)), 3) for q in qs} if len(xs) else {}


def thresholds(out):
    answers = load_answers()
    allids = sorted({i for r in answers for i in r["_chunk_ids"]})
    chunks = load_chunks(allids)
    rng = random.Random(0)
    by_game: dict[str, list[tuple[int, int]]] = {}
    for ai, r in enumerate(answers):
        for ci, c in enumerate(r["citations"]):
            by_game.setdefault(c["document_id"], []).append((ai, ci))
    rows = []     # one per (answer sentence, own citation): score of own best window, top1 info
    neg = []
    for ai, r in enumerate(answers):
        text = r["answer"]
        cs = [c for c in r["citations"]]
        pool = []        # context windows
        for cid in r["_chunk_ids"]:
            ch = chunks.get(cid)
            if ch:
                pool += [(w, ch.document_id) for w in cr._windows(ch.text)]
        if not pool:
            continue
        pool_txt = [w for w, _ in pool]
        for sp in r.get("citation_spans") or []:
            sent = text[sp["start"]:sp["end"]]
            if ca._n_content(sent) < ca.MIN_CONTENT_WORDS:
                continue
            for ci in sp["citation_indexes"][:1]:
                c = cs[ci]
                own = cr._windows(c.get("quote") or "")
                if not own or c.get("verified") is False:
                    continue
                cross = bool(c.get("quote_translation"))
                v = ca._unit(embed([sent] + pool_txt + own))
                sims = v[1:1 + len(pool_txt)] @ v[0]
                own_sims = v[1 + len(pool_txt):] @ v[0]
                order = np.argsort(-sims)
                best = int(order[0])
                rival = next((float(sims[int(k)]) for k in order[1:] if not cr._same_place(pool_txt[int(k)], pool_txt[best])), 0.0)
                correct = any(cr._same_place(pool_txt[best], o) for o in own)
                rows.append({"cross": cross, "own": float(own_sims.max()), "top": float(sims[best]), "margin": float(sims[best]) - rival,
                             "correct": correct})
                # random same-game pair: another answer's citation of the same document
                cand = [(a, k) for a, k in by_game.get(c["document_id"], []) if a != ai]
                if cand:
                    a2, k2 = rng.choice(cand)
                    q2 = answers[a2]["citations"][k2].get("quote") or ""
                    w2 = cr._windows(q2)
                    if w2 and not any(cr._same_place(x, o) for x in w2 for o in own):
                        v2 = ca._unit(embed([sent] + w2))
                        neg.append({"cross": cross, "score": float((v2[1:] @ v2[0]).max())})
    out.append("## Thresholds (stored answers)\n")
    out.append(f"answers used: {len(answers)}; (sentence, own citation) pairs: {len(rows)}; random same-game pairs: {len(neg)}\n")
    for cross in (True, False):
        R = [x for x in rows if x["cross"] == cross]
        N = [x["score"] for x in neg if x["cross"] == cross]
        out.append(f"### {'cross-lingual (citation has a translation)' if cross else 'same language'}: {len(R)} true pairs, {len(N)} random pairs\n")
        out.append(f"- true pair, own-citation best window cosine: {pct([x['own'] for x in R])}")
        out.append(f"- random same-game pair, best window cosine: {pct(N)}")
        out.append(f"- top-1 context window overlaps the cited place: {sum(x['correct'] for x in R)}/{len(R)}")
        out.append("\n| threshold | margin | made (of true) | correct share |\n|---|---|---|---|")
        for t in (0.55, 0.60, 0.65, 0.70, 0.75):
            for mg in (0.0, 0.03, 0.05, 0.08):
                sel = [x for x in R if x["top"] >= t and x["margin"] >= mg]
                out.append(f"| {t:.2f} | {mg:.2f} | {len(sel)} | {(sum(x['correct'] for x in sel) / len(sel)) if sel else float('nan'):.3f} |")
        out.append("")
    return rows, neg


def old_module():
    src = subprocess.run(["git", "show", "a0c0fbc:app/backend/rulesapp/qa/cite_refine.py"], capture_output=True, text=True, cwd=ROOT,
                         encoding="utf8").stdout
    src = src.replace("from . import cite_align as ca", "from rulesapp.qa import cite_align as ca").replace(
        "from ..content import support", "from rulesapp.content import support")
    mod = type(sys)("old_cite_refine")
    mod.__dict__["__name__"] = "old_cite_refine"
    sys.modules["old_cite_refine"] = mod
    exec(compile(src, "old_cite_refine", "exec"), mod.__dict__)    # noqa: S102 (our own git history)
    return mod


def is_complete(q: str) -> bool:
    q = q.strip()
    return bool(ca._STARTS.match(q)) and cr._TERMINAL.search(q) is not None


def before_after(out):
    old = old_module()
    answers = load_answers()
    chunks = load_chunks(sorted({i for r in answers for i in r["_chunk_ids"]}))
    tot = {k: 0 for k in ("answers", "old_added", "old_fragment", "old_rejected_by_new", "new_added", "new_attached", "old_attached",
                          "old_framing_marked", "model_cits", "lost_model")}
    shown = []
    new_shown = []
    for r in answers:
        ch = [chunks[i] for i in r["_chunk_ids"] if i in chunks]
        if not ch:
            continue
        tot["answers"] += 1
        text = r["answer"]
        cits = [dict(c) for c in r["citations"]]
        tot["model_cits"] += len(cits)
        mk = lambda chunk, window: (lambda got: dict(quote=got.quote, verified=True, document_id=got.document_id,  # noqa: E731
                                                     chunk_id=got.chunk_id, quote_translation=None) if got.verified else None)(
            generation.check_citations([SimpleNamespace(doc=chunk.document_id, page=1, quote=window)], ch)[0])
        al = ca.align_full(text, cits, "uk", embed=embed)
        o_al, o_c, o_added, o_att = old.add_missing(text, cits, al, ch, embed, mk)
        n_al, n_c, n_added, n_att = cr.add_missing(text, cits, al, ch, embed, mk, same_docs=set(), translate=lambda xs: [dict(x, quote_translation="(tr) " + x["quote"]) for x in xs])
        # new rule applied without the translation requirement is not needed: translation here is a stub
        tot["old_added"] += len(o_added)
        tot["old_attached"] += len(o_att)
        tot["new_added"] += len(n_added)
        tot["new_attached"] += len(n_att)
        for a in o_added:
            q = o_c[a["citation_index"]]["quote"]
            if not is_complete(q):
                tot["old_fragment"] += 1
        # old adds that the new rule would not make: re-score with pick()
        newj = {a["sentence_index"] for a in n_added} | {a["sentence_index"] for a in n_att}
        tot["old_rejected_by_new"] += sum(a["sentence_index"] not in newj for a in o_added)
        framing = {j for j in range(len(al.sentences))} - set(cr.rule_sentences(text, al, cits)) - {j for j, c in cr._marks_of(al).items() if c}
        tot["old_framing_marked"] += sum(a["sentence_index"] in framing for a in o_added)
        for a in n_added:
            s0, s1 = al.sentences[a["sentence_index"]]
            new_shown.append(("ADDED", r["id"], text[s0:s1][:90], n_c[a["citation_index"]]["quote"][:100].replace(chr(10), " "), a["support"], a["margin"]))
        for a in n_att:
            s0, s1 = al.sentences[a["sentence_index"]]
            new_shown.append(("ATTACHED", r["id"], text[s0:s1][:90], cits[a["citation_index"]]["quote"][:100].replace(chr(10), " "), a["support"], a["margin"]))
        for a in o_added:
            if len(shown) < 14:
                s0, s1 = al.sentences[a["sentence_index"]]
                shown.append((r["id"], text[s0:s1][:90], o_c[a["citation_index"]]["quote"][:80].replace("\n", " "), a["support"],
                              a["sentence_index"] in newj, is_complete(o_c[a["citation_index"]]["quote"])))
        # no verified model citation may be lost: the new step only appends citations / markers
        lost = sum(1 for i, c in enumerate(cits) if n_c[i] != c)
        tot["lost_model"] += lost
    out.append("## Before / after on stored answers (add_missing only, with stub translation)\n")
    out.append("| measure | count |\n|---|---|")
    for k, v in tot.items():
        out.append(f"| {k} | {v} |")
    out.append("\nSample of OLD additions: (answer, sentence, added quote, support, new rule also adds for this sentence, quote is a complete sentence)\n")
    for x in shown:
        out.append(f"- {x}")
    out.append(chr(10) + "NEW rule: every addition / attachment on the stored answers (kind, answer, sentence, quote, support, margin)" + chr(10))
    for x in new_shown:
        out.append(f"- {x}")
    return tot


def db_messages(ids):
    from sqlalchemy.orm import sessionmaker
    from rulesapp import db as d, models as m
    with sessionmaker(bind=d.get_engine(), expire_on_commit=False)() as s:
        return [{"id": f"db_msg_{i}", "answer": s.get(m.Message, i).text} for i in ids]


def dedup(out):
    answers = load_answers() + db_messages([1593])      # 1593 = the Ark Nova answer of the bug report (dev DB)
    before = after = 0
    ex = []
    for r in answers:
        t = r["answer"]
        old_log, new_log = [], []
        # the sentence level only (clause level off) = the old behaviour
        cl = textclean._clauses
        textclean._clauses = lambda s: []
        textclean.dedup_sentences(t, log=old_log, embed=embed)
        textclean._clauses = cl
        textclean.dedup_sentences(t, log=new_log, embed=embed)
        before += len(old_log)
        after += len(new_log)
        for s in new_log:
            if s not in old_log:
                ex.append((r["id"], s[:120]))
    out.append("## Dedup on stored answers\n")
    out.append(f"answers: {len(answers)}; sentences removed before (sentence level): {before}; after (+ clause level): {after}\n")
    for e in ex:
        out.append(f"- newly removed: {e}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "thresholds"
    out: list[str] = [f"# cite_add_calibration ({mode})\n"]
    {"thresholds": thresholds, "before_after": before_after, "dedup": dedup}[mode](out)
    text = "\n".join(out)
    print(text)
    (ROOT / "reports" / "system" / f"cite_add_calibration_{mode}.md").write_text(text, encoding="utf8")

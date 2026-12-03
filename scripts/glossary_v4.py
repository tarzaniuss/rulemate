"""PROTOTYPE (outside the product): per-game glossary v4.  Criteria/parameters: experiments/glossary_v4.yaml.

Pipeline (see reports/system/glossary_v4.md):
  A. candidates WITHOUT an LLM from the BASE document only: glossary entries, emphasised spans (PDF fonts), capitalised
     phrases, repeated n-grams; specificity = IDF over the OTHER games' rulebooks; generic filter with a threshold
     calibrated on labelled data; ranking score fixed a priori.
  B. defining passage per candidate: project retrieval (bge-m3 + reranker) restricted to the base document, passage must
     contain the term, glossary-entry chunk preferred.
  C. LLM (batched) -> quote + ukrainian_name + definition_uk; then NO-LLM gates (quote, language, truncation, tautology,
     support, duplicates); ONE repair retry by another model; reasons for every drop are recorded.
  D. independent judge (other family) on a random sample + automatic counts -> criteria status.

  python scripts/glossary_v4.py --dry-run          # stage A+B only, prints counts; no LLM
  python scripts/glossary_v4.py                     # full run (real LLM, <= 120 real calls, cached)
  python scripts/glossary_v4.py --regate            # re-apply the no-LLM gates to the stored LLM output (no LLM)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import re
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))

import yaml  # noqa: E402

CFG_PATH = ROOT / "experiments" / "glossary_v4.yaml"
CACHE_DIR = ROOT / "cache" / "glossary_v4"
OPERATION = "glossary_v4"
PROMPT_VERSION = "glossary-v4"

# ------------------------------------------------------------------------------------------------ tokenisation
TOKEN = re.compile(r"[^\W\d_]+(?:[-'’�][^\W\d_]+)*", re.U)   # U+FFFD: a lost apostrophe in some text layers
SENT_END_CHARS = set(".!?:…•▪●\x07�")
SHORT_LINE = 30          # a line shorter than this (chars) before a line break is a heading / list item: a boundary


@dataclass
class Tok:
    low: str
    stem: str
    orig: str
    sent_start: bool


def stem(w: str) -> str:
    """Cheap plural folding (language-independent enough: trailing -ies / -s)."""
    w = w.lower()
    w = re.sub(r"['’�]s$", "", w)                       # possessive
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def tokenize(text: str) -> list[list[Tok]]:
    """Segments of tokens. A segment ends at punctuation, digits, brackets or a heading-like short line."""
    segs: list[list[Tok]] = []
    cur: list[Tok] = []
    prev_end = None
    for m in TOKEN.finditer(text):
        sent_start = False
        boundary = False
        if prev_end is None:
            boundary = sent_start = True
        else:
            gap = text[prev_end:m.start()]
            if gap.strip():
                boundary = True
                sent_start = any(ch in SENT_END_CHARS for ch in gap)
            elif "\n" in gap:
                line_start = text.rfind("\n", 0, prev_end) + 1
                if prev_end - line_start < SHORT_LINE:
                    boundary = sent_start = True
        if boundary and cur:
            segs.append(cur)
            cur = []
        w = m.group(0)
        cur.append(Tok(w.lower(), stem(w), w, sent_start or (boundary and not cur and prev_end is None)))
        prev_end = m.end()
    if cur:
        segs.append(cur)
    return segs


def key_of(phrase: str) -> tuple[str, ...]:
    return tuple(stem(w) for w in TOKEN.findall(phrase))


# ------------------------------------------------------------------------------------------------ pure scoring
def specificity(df: int, n_groups: int) -> float:
    """IDF in 0..1 over the other games: 1 = in none of them, 0 = in all."""
    if n_groups <= 0:
        return 1.0
    return math.log((n_groups + 1) / (df + 1)) / math.log(n_groups + 1)


def score_candidate(spec: float, emph_share: float, count: int, n_pages: int) -> float:
    """Fixed a priori: specificity x emphasis x frequency x dispersion."""
    return spec * (1.0 + min(max(emph_share, 0.0), 1.0)) * math.log1p(count) * (1.0 + math.log1p(max(n_pages, 0)))


def calibrate_tau(rows: list[tuple[float, bool]]) -> dict:
    """rows = (df_fraction, is_generic). Rule 'generic iff df_fraction >= tau'. Returns the accuracy-maximising tau (the
    middle of the interval of equally good cuts) and the accuracy; no word lists involved."""
    if not rows:
        return {"tau": 1.0, "accuracy": None, "n": 0}
    vals = sorted({v for v, _ in rows})
    cuts = [0.0] + [(a + b) / 2 for a, b in zip(vals, vals[1:])] + [vals[-1] + 1e-9]
    accs = [sum((v >= c) == g for v, g in rows) / len(rows) for c in cuts]
    best_acc = max(accs)
    # the longest contiguous run of equally good cuts (cuts are sorted); tau = the middle of that run
    runs, run = [], []
    for i, a in enumerate(accs):
        if abs(a - best_acc) <= 1e-12:
            run.append(i)
        elif run:
            runs.append(run)
            run = []
    if run:
        runs.append(run)
    best = max(runs, key=lambda r: (len(r) and cuts[r[-1]] - cuts[r[0]], -r[0]))
    best = [cuts[i] for i in best]
    tau = (best[0] + best[-1]) / 2
    return {"tau": tau, "accuracy": best_acc, "n": len(rows), "interval": [best[0], best[-1]]}


def is_generic(df_fraction: float, tau: float) -> bool:
    return df_fraction >= tau


def drop_nested(cands: dict[tuple, dict], ratio: float = 0.7) -> list[tuple]:
    """Keys of candidates A that are (almost always) part of a longer candidate B: count(B) >= ratio * count(A).
    The longer, more specific B is kept."""
    dropped = set()
    for b in cands:
        for n in range(1, len(b)):
            for i in range(len(b) - n + 1):
                a = b[i:i + n]
                if a in cands and cands[b]["count"] >= ratio * cands[a]["count"]:
                    dropped.add(a)
    return sorted(dropped)


# ------------------------------------------------------------------------------------------------ gates (no LLM)
def _cite():
    from rulesapp.qa import cite_align
    return cite_align


def content_stems(text: str, stop: set[str] | None = None) -> list[str]:
    ca = _cite()
    t = re.sub(r"\([^)]*\)", " ", text or "")
    return [w[:5] for w in ca._words(t) if len(w) >= 4 and w not in (stop if stop is not None else ca._STOP)]


def tautology(definition: str, term: str, uk_name: str | None, min_new: int = 3) -> tuple[bool, int]:
    """True if the definition adds < min_new content words beyond the term itself (and its Ukrainian name).
    A content stem 'belongs to the term' if it shares its first 4 letters with a stem of the term / name."""
    ds = set(content_stems(definition))
    ts = {s[:4] for s in content_stems(term)} | {s[:4] for s in content_stems(uk_name or "")}
    new = {s for s in ds if s[:4] not in ts}
    return len(new) < min_new, len(new)


def cyrillic_share(text: str) -> float:
    cyr = len(re.findall(r"[Ѐ-ӿ]", text))
    lat = len(re.findall(r"[A-Za-z]", text))
    return cyr / (cyr + lat) if cyr + lat else 0.0


def norm_term_key(term: str) -> tuple[str, ...]:
    ks = key_of(re.sub(r"^(the|a|an)\s+", "", term.strip(), flags=re.I))
    return ks


def gate_item(it: dict, support_thr: float | None, min_new: int = 3, lang: str = "uk") -> list[str]:
    """Reasons why an LLM item fails the no-LLM gates ([] = passes). `it` needs term, definition_uk, ukrainian_name,
    quote_ok (bool), support (float|None)."""
    from rulesapp.qa import langcheck, truncation
    why = []
    if not it.get("quote_ok"):
        why.append("quote_unverified")
    d = (it.get("definition_uk") or "").strip()
    if not d:
        return why + ["no_definition"]
    ignore = [it.get("term") or ""] + re.findall(r"\(([^)]+)\)", d)
    lc = langcheck.check(d, lang, ignore=[x for x in ignore if x])
    if lc in ("wrong", "unsure"):
        why.append(f"language_{lc}")
    un = (it.get("ukrainian_name") or "").strip()
    if un and cyrillic_share(un) < 0.8:
        why.append("ukrainian_name_not_cyrillic")
    if cyrillic_share(re.sub(r"\([^)]*\)", " ", d)) < 0.8:
        if "language_wrong" not in why:
            why.append("definition_not_cyrillic")
    if truncation.signals(d):
        why.append("truncated")
    taut, _ = tautology(d, it.get("term") or "", un, min_new)
    if taut:
        why.append("tautology")
    sp = it.get("support")
    if support_thr is not None and sp is not None and sp < support_thr:
        why.append("support_below_threshold")
    return why


def merge_duplicates(items: list[dict]) -> tuple[list[dict], list[dict]]:
    """Merge items with the same normalised term key or the same Ukrainian name; keep the higher-scored one."""
    kept: dict = {}
    dropped = []
    for it in sorted(items, key=lambda x: -x.get("score", 0)):
        k1 = ("t", norm_term_key(it["term"]))
        un = (it.get("ukrainian_name") or "").strip().casefold()
        k2 = ("u", un) if un else None
        hit = kept.get(k1) or (kept.get(k2) if k2 else None)
        if hit is not None:
            dropped.append({**it, "dup_of": hit["term"]})
            continue
        kept[k1] = it
        if k2:
            kept[k2] = it
    uniq = []
    seen = set()
    for it in kept.values():
        if id(it) not in seen:
            seen.add(id(it))
            uniq.append(it)
    return uniq, dropped


def percentile(vals: list[float], p: float) -> float:
    if not vals:
        return float("nan")
    s = sorted(vals)
    k = (len(s) - 1) * p / 100
    f, c = math.floor(k), math.ceil(k)
    return s[f] + (s[c] - s[f]) * (k - f)


# ------------------------------------------------------------------------------------------------ corpus (other games)
def load_registry() -> dict:
    reg = {}
    for line in (ROOT / "data" / "registry.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            reg[e["id"]] = e
    return reg


def pdf_text(doc_id: str) -> str | None:
    f = ROOT / "data" / "pdfs" / f"{doc_id}.pdf"
    if not f.exists():
        f = ROOT / "data" / "seed_pdfs" / f"{doc_id}.pdf"
    if not f.exists():
        return None
    cf = CACHE_DIR / "pdf_text" / f"{doc_id}.txt"
    if cf.exists() and cf.stat().st_mtime >= f.stat().st_mtime:
        return cf.read_text(encoding="utf-8")
    import pymupdf
    try:
        with pymupdf.open(f) as d:
            t = "\n".join(p.get_text() for p in d)
    except Exception:  # noqa: BLE001
        return None
    cf.parent.mkdir(parents=True, exist_ok=True)
    cf.write_text(t, encoding="utf-8")
    return t


def ngram_keys(text: str, nmax: int = 4) -> set[tuple]:
    out: set[tuple] = set()
    for seg in tokenize(text):
        st = [t.stem for t in seg]
        for n in range(1, nmax + 1):
            for i in range(len(st) - n + 1):
                out.add(tuple(st[i:i + n]))
    return out


def build_other_groups(lang: str, exclude_docs: set[str], exclude_groups: set[str], reg: dict) -> dict[str, set]:
    """{group: set of n-gram keys} for every game group in the corpus (same language), minus the target game."""
    texts: dict[str, list[str]] = defaultdict(list)
    for doc_id, e in reg.items():
        if doc_id in exclude_docs or (e.get("game") or doc_id) in exclude_groups:
            continue
        if (e.get("language") or "") != lang:
            continue
        t = pdf_text(doc_id)
        if t:
            texts[e.get("game") or doc_id].append(t)
    # unregistered PDFs are not used (their game group is unknown)
    return {g: ngram_keys("\n".join(ts)) for g, ts in texts.items() if sum(len(x) for x in ts) > 2000}


def df_fraction(key: tuple, groups: dict[str, set]) -> tuple[int, float]:
    if not groups:
        return 0, 0.0
    df = sum(1 for s in groups.values() if key in s)
    return df, df / len(groups)


# ------------------------------------------------------------------------------------------------ emphasis from PDF
def emphasised_phrases(pdf_path: Path, size_tol: float = 1.6, max_words: int = 5) -> Counter:
    """Counter of phrases printed in a font that differs from the body font (bold / italic / other typeface) at about the
    body size (larger = heading, skipped). Whole long sentences in another font are ignored (> max_words)."""
    import pymupdf
    out: Counter = Counter()
    with pymupdf.open(pdf_path) as d:
        cnt: Counter = Counter()
        pages = [p.get_text("dict")["blocks"] for p in d]
        for blocks in pages:
            for b in blocks:
                for l in b.get("lines", []):
                    for s in l["spans"]:
                        cnt[(s["font"], round(s["size"]))] += len(s["text"])
        if not cnt:
            return out
        body = cnt.most_common(1)[0][0]
        for blocks in pages:
            for b in blocks:
                for l in b.get("lines", []):
                    cur: list[str] = []
                    line_has_body = any((s["font"], round(s["size"])) == body and s["text"].strip() for s in l["spans"])
                    for s in l["spans"] + [None]:
                        emph = (s is not None and (s["font"], round(s["size"])) != body
                                and abs(s["size"] - body[1]) <= size_tol and s["text"].strip())
                        if emph:
                            cur.append(s["text"].strip())
                            continue
                        if cur:
                            ph = re.sub(r"^[^\w]+|[^\w]+$", "", " ".join(cur))
                            n = len(TOKEN.findall(ph))
                            if 1 <= n <= max_words and (line_has_body or n <= 3):
                                out[ph] += 1
                            cur = []
    return out


# ------------------------------------------------------------------------------------------------ candidates
def is_stop_edge(tok: str, stop: set[str]) -> bool:
    return len(tok) <= 2 or tok in stop


def stop_words(lang: str) -> set[str]:
    """Function words of the language: the project's own lists (cite_align.py + langcheck.py)."""
    from rulesapp.qa import cite_align, langcheck
    return set(cite_align._STOP) | set(langcheck._STOP.get(lang, set()))


def extract_candidates(chunks: list, emph: Counter, gloss_terms: dict, stop: set[str], ncfg: dict) -> dict[tuple, dict]:
    """chunks: objects with .id .pages .text.  Returns {key: {surface, count, pages, sources, emph_count, chunks}}."""
    cnt: Counter = Counter()
    surf: dict = defaultdict(Counter)
    pages: dict = defaultdict(set)
    in_chunks: dict = defaultdict(set)
    cap_cnt: Counter = Counter()
    nmax = max(ncfg["ngram_max"], 4)
    for c in chunks:
        for seg in tokenize(c.text):
            n_seg = len(seg)
            for n in range(1, nmax + 1):
                for i in range(n_seg - n + 1):
                    k = tuple(t.stem for t in seg[i:i + n])
                    cnt[k] += 1
                    surf[k][" ".join(t.orig for t in seg[i:i + n])] += 1
                    pages[k].update(c.pages)
                    in_chunks[k].add(c.id)
            # capitalised (title-case) runs inside a sentence
            i = 0
            while i < n_seg:
                t = seg[i]
                if t.orig[0].isupper() and not t.orig[1:].isupper() and not t.sent_start and t.low not in stop:
                    j = i
                    while (j < n_seg and seg[j].orig[0].isupper() and not seg[j].orig[1:].isupper()
                           and seg[j].low not in stop and j - i < 4):
                        j += 1
                    cap_cnt[tuple(x.stem for x in seg[i:j])] += 1
                    i = j
                else:
                    i += 1
    cands: dict[tuple, dict] = {}

    def add(k, source):
        if k not in cnt or cnt[k] < ncfg["min_count"]:
            return
        e = cands.setdefault(k, {"key": k, "surface": surf[k].most_common(1)[0][0], "count": cnt[k],
                                 "pages": sorted(pages[k]), "sources": set(), "emph_count": 0, "chunks": in_chunks[k]})
        e["sources"].add(source)

    for term in gloss_terms:
        add(key_of(term), "glossary")
    emph_by_key: Counter = Counter()
    for ph, n in emph.items():
        k = key_of(ph)
        if k:
            emph_by_key[k] += n
            add(k, "emphasis")
    for k, n in cap_cnt.items():
        if n >= ncfg["min_count"] and (len(k) > 1 or len(k[0]) >= ncfg["single_word_min_len"]):
            add(k, "capitalised")
    for k in [k for k in cands if len(k) == 1 and len(k[0]) < ncfg["single_word_min_len"] and "glossary" not in cands[k]["sources"]]:
        del cands[k]                                    # one-letter symbols, "Y", "VP" ...
    for k, n in cnt.items():
        if len(k) > ncfg["ngram_max"] or n < ncfg["min_count"]:
            continue
        if is_stop_edge(k[0], stop) or is_stop_edge(k[-1], stop):
            continue
        if len(k) == 1 and len(k[0]) < ncfg["single_word_min_len"]:
            continue
        add(k, "ngram")
    for k, e in cands.items():
        e["emph_count"] = emph_by_key.get(k, 0) + (cap_cnt.get(k, 0) if "capitalised" in e["sources"] else 0)
        # glossary entries are emphasised by definition
        if "glossary" in e["sources"]:
            e["emph_count"] = max(e["emph_count"], e["count"])
        e["emph_share"] = min(1.0, e["emph_count"] / max(e["count"], 1))
    return cands


# ------------------------------------------------------------------------------------------------ prompts
class GItem:  # placeholder for type hints in docs; real pydantic models are built lazily
    pass


def _schemas():
    from pydantic import BaseModel, Field

    class Item(BaseModel):
        i: int
        is_game_term: bool = True
        quote_passage: str | None = None
        quote: str | None = None
        ukrainian_name: str | None = None
        definition_uk: str | None = None

    class Result(BaseModel):
        items: list[Item] = Field(default_factory=list)

    class JItem(BaseModel):
        i: int
        verdict: str                     # correct | partial | incorrect
        generic: bool = False
        language_errors: int = 0
        note: str | None = None

    class JResult(BaseModel):
        items: list[JItem] = Field(default_factory=list)

    return Result, JResult


def gen_system_prompt() -> str:
    return (
        "You write entries of a per-game GLOSSARY for a board game rules assistant. The reader is a newcomer who speaks "
        "Ukrainian and does not know the game.\n"
        "The user sends numbered TERMS. Under each term there are 1-2 PASSAGES [P#] from the game's BASE rulebook (original "
        "language). Use ONLY these passages.\n"
        'Reply with ONE JSON object and nothing else: {"items": [{"i": int, "is_game_term": bool, "quote_passage": "P#"|null, '
        '"quote": string|null, "ukrainian_name": string|null, "definition_uk": string|null}]}, one item per term, same numbers.\n'
        "Rules:\n"
        "1. is_game_term = true only if the term names a concept, component, action, phase, state or rule of THIS game that a "
        "newcomer must look up AND a passage defines it or says what it is, what it does or how it is used. Set false (and "
        "everything else null) for ordinary words or phrases, sentence fragments, headings, and terms the passages do not "
        "explain.\n"
        '2. "quote": the sentence(s) of ONE passage (1-3 consecutive sentences) that define or introduce the term, copied '
        "VERBATIM, character by character, in the original language. Never translate, shorten inside, or paraphrase. "
        '"quote_passage" is the id of that passage.\n'
        '3. "ukrainian_name": a short, natural Ukrainian name of the term (lowercase unless a proper name). Do not invent '
        "pseudo-translations of proper names or card names: use null to keep the original. If the passages are in Ukrainian, use "
        "the document's own word.\n"
        '4. "definition_uk": 1-2 sentences in plain everyday Ukrainian for a newcomer, built ONLY from your quote. You may add an '
        "obvious consequence that follows directly from the quote; add no other rules, numbers or facts. Say what the thing IS, "
        "what it DOES or what the player does with it; do not merely restate the name. Do not write the original (English) term "
        "in the definition; use the Ukrainian name. Correct grammar (gender, number, case), no word-for-word calques.")


def repair_system_prompt() -> str:
    return gen_system_prompt() + (
        "\n5. REPAIR: each term also shows a previous attempt and the checks it failed (quote_unverified = the quote is not a "
        "verbatim part of the passages; tautology = the definition says nothing beyond the name; support_below_threshold = the "
        "definition does not follow from the quote; language_* / truncated / not_cyrillic = language or completeness "
        "problems). Fix exactly these problems. If the passages truly cannot support a good entry, set is_game_term false.")


def render_term_block(i: int, term: str, passages: list[dict], prev: dict | None = None) -> str:
    L = [f"TERM {i}: {term}"]
    for p in passages:
        L.append(f"[{p['pid']}] (doc={p['document_id']} page={p['page']})\n{p['text']}")
    if prev:
        L.append(f"PREVIOUS ATTEMPT: ukrainian_name={prev.get('ukrainian_name')!r}; definition_uk={prev.get('definition_uk')!r}; "
                 f"quote={prev.get('quote')!r}; FAILED CHECKS: {', '.join(prev.get('why', []))}")
    return "\n".join(L)


def est_request(msgs: list[dict], completion: int) -> int:
    from ragrules.llm.router import estimate_tokens
    return estimate_tokens(msgs) + completion


def completion_for(n_terms: int) -> int:
    """max_completion_tokens: Gemini counts its reasoning tokens in the completion (a 7-term batch with 1860 hit 'length')."""
    return 700 + 420 * n_terms


# ------------------------------------------------------------------------------------------------ router wrapper
class CountingRouter:
    """Wraps a Router: counts REAL (non-cached) calls against a hard cap (persisted), logs latency/tokens per call."""

    def __init__(self, router, log_path: Path, cap: int):
        self.r = router
        self.log_path = log_path
        self.cap = cap
        self.stage = "-"
        self.log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else []

    def __getattr__(self, n):
        return getattr(self.r, n)

    @property
    def real_calls(self) -> int:
        return sum(1 for x in self.log if not x["cached"])

    def complete(self, model, messages, max_completion_tokens, operation, **kw):
        if self.real_calls >= self.cap:
            raise RuntimeError(f"LLM call cap {self.cap} reached")
        t0 = time.time()
        resp = self.r.complete(model, messages, max_completion_tokens, operation, **kw)
        self.log.append({"stage": self.stage, "model": resp.model, "requested": model, "cached": bool(resp.cached),
                         "prompt_tokens": resp.prompt_tokens, "completion_tokens": resp.completion_tokens,
                         "latency_s": round(resp.latency_s if not resp.cached else time.time() - t0, 2),
                         "finish_reason": resp.finish_reason})
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.write_text(json.dumps(self.log, indent=1), encoding="utf-8")
        return resp


# ------------------------------------------------------------------------------------------------ pages
_PAGES: dict[str, list[str]] = {}


def locate_page(quote: str, doc_id: str, hint: int | None) -> int | None:
    """1-based PDF page where the quote really sits in the text layer (best word coverage >= 0.8; ties -> hint)."""
    from ragrules.eval.evidence_check import quote_coverage
    if doc_id not in _PAGES:
        import pymupdf
        f = ROOT / "data" / "pdfs" / f"{doc_id}.pdf"
        if not f.exists():
            f = ROOT / "data" / "seed_pdfs" / f"{doc_id}.pdf"
        with pymupdf.open(f) as d:
            _PAGES[doc_id] = [p.get_text() for p in d]
    best, bp = 0.0, None
    for n, txt in enumerate(_PAGES[doc_id], 1):
        cov = quote_coverage(quote, txt)
        if cov > best + 1e-9 or (abs(cov - best) <= 1e-9 and cov > 0 and n == hint):
            best, bp = cov, n
    return bp if best >= 0.8 - 1e-9 else None


# ------------------------------------------------------------------------------------------------ stage A + B
def calibrate_generic(cfg: dict, reg: dict, lang: str, db) -> dict:
    """tau from the labelled rows (games not evaluated here)."""
    from sqlalchemy import select
    from rulesapp import models as m
    rows, detail = [], []
    cache_groups: dict[str, dict] = {}
    for gtitle, term, label in cfg["generic"]["calibration"]:
        game = db.scalar(select(m.Game).where(m.Game.title == gtitle))
        if game is None:
            continue
        docs = {gd.document_id for gd in game.game_documents}
        groups_excl = {reg[d].get("game") for d in docs if d in reg} | {gtitle}
        if gtitle not in cache_groups:
            cache_groups[gtitle] = build_other_groups(lang, docs, groups_excl, reg)
        df, frac = df_fraction(key_of(term), cache_groups[gtitle])
        rows.append((frac, label == "G"))
        detail.append({"game": gtitle, "term": term, "label": label, "df": df, "n_groups": len(cache_groups[gtitle]),
                       "df_fraction": round(frac, 3)})
    cal = calibrate_tau(rows)
    cal["rows"] = detail
    return cal


def to_schema_chunks(rows) -> list:
    from ragrules.schemas import Chunk as SChunk
    return [SChunk(id=c.id, document_id=c.document_id, method=c.method, block_ids=[], pages=list(c.pages),
                   section_path=(c.section_path or "").split(" > ") if c.section_path else [], text=c.text) for c in rows]


def stage_candidates(db, game, cfg: dict, reg: dict, tau: float, log) -> dict:
    """Stage A: candidates for the base document of `game` + their drop reasons."""
    from sqlalchemy import select
    from rulesapp import models as m
    from ragrules.enrich.edges import glossary_terms
    base = game.base_document_id
    rows = list(db.scalars(select(m.Chunk).where(m.Chunk.document_id == base, m.Chunk.method == "structural")
                           .order_by(m.Chunk.id)))
    rows.sort(key=lambda c: (min(c.pages or [0]), c.id))
    lang = db.get(m.Document, base).language or "en"
    docs = {gd.document_id for gd in game.game_documents}
    excl_groups = {reg[d].get("game") for d in docs if d in reg} | {game.title}
    groups = build_other_groups(lang, docs, excl_groups, reg)
    stop = stop_words(lang)
    pdf = ROOT / "data" / "pdfs" / f"{base}.pdf"
    emph = emphasised_phrases(pdf, cfg["candidates"]["emph_size_tolerance"], cfg["candidates"]["emph_max_words"]) \
        if pdf.exists() else Counter()
    gloss = glossary_terms(to_schema_chunks(rows))
    cands = extract_candidates(rows, emph, gloss, stop, cfg["candidates"])
    stats = {"game": game.title, "base_document": base, "language": lang, "n_chunks": len(rows), "n_other_groups": len(groups),
             "glossary_entries_found": len(gloss), "emphasised_phrases": len(emph), "candidates_raw": len(cands),
             "candidates_by_source_raw": dict(Counter(s for e in cands.values() for s in e["sources"])), "drops": Counter()}
    drops = []
    kept: dict = {}
    title_stems = {stem(w) for w in TOKEN.findall(game.title) if len(w) >= 3}
    for k, e in list(cands.items()):
        if title_stems & set(k):
            stats["drops"]["contains_game_title"] += 1
            drops.append({"term": e["surface"], "reason": "contains_game_title"})
            del cands[k]
    for k, e in cands.items():
        df, frac = df_fraction(k, groups)
        e["df"], e["df_fraction"] = df, round(frac, 3)
        e["specificity"] = specificity(df, len(groups))
        if is_generic(frac, tau):
            stats["drops"]["generic"] += 1
            drops.append({"term": e["surface"], "reason": "generic", "df_fraction": e["df_fraction"]})
            continue
        e["score"] = score_candidate(e["specificity"], e["emph_share"], e["count"], len(e["pages"]))
        kept[k] = e
    nested = set(drop_nested(kept))
    for k in nested:
        stats["drops"]["nested_in_longer_candidate"] += 1
        drops.append({"term": kept[k]["surface"], "reason": "nested_in_longer_candidate"})
        del kept[k]
    ranked = sorted(kept.values(), key=lambda e: (-e["score"], e["surface"]))
    stats["candidates_after_filters"] = len(ranked)
    stats["candidates_by_source_after_filters"] = dict(Counter(s for e in ranked for s in e["sources"]))
    stats["drops"] = dict(stats["drops"])
    return {"stats": stats, "ranked": ranked, "drops": drops, "rows": rows, "gloss": gloss, "lang": lang}


def stage_passages(db, game, cfg: dict, A: dict, embed=None, rerank=None) -> dict:
    """Stage B: for the top candidates find <= passages_per_term chunks of the base document that contain the term."""
    from rulesapp.qa.retrieval import retrieve
    base = game.base_document_id
    cc = cfg["candidates"]
    chunk_by_id = {c.id: c for c in A["rows"]}
    doc_pos = {c.id: i for i, c in enumerate(A["rows"])}
    gloss_chunk_of = {key_of(t): c.id for t, c in A["gloss"].items()}
    out, no_passage = [], []
    for e in A["ranked"][:cc["retrieval_pool"]]:
        q = f"definition and meaning of {e['surface']}"
        res = retrieve(db, game.id, [], q, scope=[base], n_candidates=cc["retrieval_candidates"], embed=embed, rerank=rerank,
                       budget_tokens=1)
        ranked = [c.id for c in res.candidates if c.id in e["chunks"]]
        gc = gloss_chunk_of.get(e["key"])
        first = min(e["chunks"], key=lambda cid: doc_pos[cid])          # first mention in document order = introduces the term
        order = []
        for cid in ([gc] if gc and gc in e["chunks"] else ranked[:1]) + [first] + ranked:
            if cid not in order:
                order.append(cid)
        rk = {c.id: c.rerank_score for c in res.candidates}
        order = order[:cc["passages_per_term"]]
        if not order:
            no_passage.append(e["surface"])
            continue
        e["passages"] = [{"chunk_id": cid, "document_id": base, "page": min(chunk_by_id[cid].pages or [1]),
                          "text": chunk_by_id[cid].text.strip(), "rerank": rk.get(cid)} for cid in order]
        out.append(e)
    return {"terms": out, "no_passage": no_passage}


# ------------------------------------------------------------------------------------------------ stage C
def make_batches(terms: list[dict], cfg: dict, token_budget: int) -> tuple[list[list[dict]], int]:
    """Greedy batches (<= batch_terms_max terms) whose request estimate (prompt + completion_for(n)) fits the cap. A term
    gets its passages; if they do not fit, only its first passage; if that does not fit either, the batch is closed.
    Stops when the token budget of the game is used. Returns (batches, tokens_planned)."""
    cap = cfg["max_request_tokens"] - 80
    sysmsg = {"role": "system", "content": gen_system_prompt()}
    maxn = cfg["candidates"]["batch_terms_max"]
    batches, cur, used = [], [], 0

    def fits(batch):
        return est_request(build_messages(batch, sysmsg), completion_for(len(batch))) <= cap

    def flush():
        nonlocal cur, used
        if cur:
            batches.append(cur)
            used += est_request(build_messages(cur, sysmsg), completion_for(len(cur)))
        cur = []

    for t in terms:
        if used >= token_budget:
            break
        placed = False
        for variant in (t["passages"], t["passages"][:1]):
            t2 = {**t, "use_passages": variant}
            if len(cur) < maxn and fits(cur + [t2]):
                cur.append(t2)
                placed = True
                break
        if placed:
            continue
        flush()
        if used >= token_budget:
            break
        t2 = {**t, "use_passages": t["passages"][:1]}
        if fits([t2]):
            cur = [t2]
    if used < token_budget:
        flush()
    return batches, used


def build_messages(batch: list[dict], sysmsg: dict | None = None, prevs: dict | None = None) -> list[dict]:
    blocks = []
    seen_text: dict[str, str] = {}
    for i, t in enumerate(batch):
        ps = []
        for j, p in enumerate(t.get("use_passages") or t["passages"]):
            pid = f"P{i + 1}.{j + 1}"
            ps.append({"pid": pid, **p})
        t["_pids"] = ps
        blocks.append(render_term_block(i + 1, t["surface"], ps, (prevs or {}).get(i)))
    body = "\n\n".join(blocks) + "\n\nWrite the entries now."
    return [sysmsg or {"role": "system", "content": gen_system_prompt()}, {"role": "user", "content": body}]


class Gen:
    def __init__(self, obj, model, prompt_tokens, completion_tokens, retried, salvaged, finish):
        self.obj, self.model, self.prompt_tokens, self.completion_tokens = obj, model, prompt_tokens, completion_tokens
        self.retried, self.salvaged, self.finish = retried, salvaged, finish


def call_json(router, model: str, msgs: list[dict], schema, operation: str, completion: int) -> Gen:
    """One JSON generation by EXACTLY `model` (no fallback model), <= 2 attempts; a cut-off reply ('length') keeps the
    complete items (the others are re-asked in the repair round)."""
    from rulesapp.content.common import JSON_MODE, _extract_json, salvage_list
    from ragrules.llm.router import estimate_tokens
    if estimate_tokens(msgs) + completion + 80 > 6000:
        raise ValueError("request exceeds 6000 tokens")
    pt = ct = 0
    err = ""
    for attempt in (0, 1):
        m = msgs if attempt == 0 else msgs + [{"role": "user", "content": "Reply again with ONLY the valid JSON object."}]
        r = router.complete(model, m, completion, operation, temperature=0, reasoning_effort="low", response_format=JSON_MODE,
                            use_cache=(attempt == 0), allow_fallback=False, use_model_params=False)
        pt += r.prompt_tokens
        ct += r.completion_tokens
        try:
            return Gen(schema.model_validate(_extract_json(r.text)), r.model, pt, ct, attempt == 1, False, r.finish_reason)
        except Exception as e:  # noqa: BLE001
            err = str(e)[:200]
            obj = salvage_list(r.text, schema)
            if obj is not None:
                return Gen(obj, r.model, pt, ct, attempt == 1, True, r.finish_reason)
    raise RuntimeError(f"invalid JSON twice: {err}")


def run_batch(router, batch: list[dict], model: str, system: str, prevs: dict | None, result_cls, stage: str):
    router.stage = stage
    msgs = build_messages(batch, {"role": "system", "content": system}, prevs)
    return call_json(router, model, msgs, result_cls, OPERATION + "_" + stage, completion_for(len(batch)))


def digest(batch: list[dict], g, db_chunks: list, doc_id: str) -> list[dict]:
    """Turn model items into records with a verified quote and a page from the PDF text layer."""
    from rulesapp.content.common import verify_quote
    by_i = {it.i: it for it in g.obj.items}
    out = []
    for i, t in enumerate(batch):
        it = by_i.get(i + 1)
        rec = {"term": t["surface"], "key": t["key"], "score": t["score"], "sources": sorted(t["sources"]),
               "model": g.model, "count": t["count"], "df_fraction": t["df_fraction"]}
        if it is None:
            rec.update(is_game_term=False, no_item=True)
            out.append(rec)
            continue
        rec.update(is_game_term=bool(it.is_game_term), ukrainian_name=(it.ukrainian_name or "").strip() or None,
                   definition_uk=(it.definition_uk or "").strip() or None, quote=it.quote, quote_passage=it.quote_passage)
        pas = {p["pid"]: p for p in t["_pids"]}
        chunks = [c for c in db_chunks if c.id in {p["chunk_id"] for p in (t.get("use_passages") or t["passages"])}]
        pg = pas.get(it.quote_passage or "")
        v = verify_quote(it.quote, doc_id, pg["page"] if pg else None, chunks)
        rec["quote_ok"] = bool(v)
        if v:
            rec["quote"], rec["page_chunk"] = v[0], v[2]
            real = locate_page(v[0], doc_id, v[2])
            rec["page"] = real if real is not None else v[2]
            rec["page_from_pdf"] = real is not None
        out.append(rec)
    return out


def embed_pairs(texts_a: list[str], texts_b: list[str]) -> list[float]:
    """Row-wise cosine of two equal-length lists (bge-m3, cross-lingual)."""
    import numpy as np
    ca = _cite()
    from rulesapp.ingest import indexer
    enc = indexer.get_encoder()
    v = ca._unit(enc(list(texts_a) + list(texts_b)))
    n = len(texts_a)
    return [float(v[i] @ v[n + i]) for i in range(n)]


def support_matrix(defs: list[str], quotes: list[str]):
    import numpy as np
    ca = _cite()
    from rulesapp.ingest import indexer
    v = ca._unit(indexer.get_encoder()(list(defs) + list(quotes)))
    n = len(defs)
    return v[:n] @ v[n:].T


def compute_support(recs: list[dict]) -> None:
    ok = [r for r in recs if r.get("quote_ok") and r.get("definition_uk")]
    if not ok:
        return
    M = support_matrix([r["definition_uk"] for r in ok], [r["quote"] for r in ok])
    for i, r in enumerate(ok):
        r["support"] = round(float(M[i, i]), 4)
        r["_neg"] = [float(M[i, j]) for j in range(len(ok)) if j != i]


# ------------------------------------------------------------------------------------------------ judge
def judge_system_prompt() -> str:
    return (
        "You are a strict, independent checker of a board game glossary. For each numbered entry you get: the original TERM, "
        "a Ukrainian name, a Ukrainian DEFINITION and the verbatim QUOTE from the rulebook that the definition is based on.\n"
        'Reply with ONE JSON object only: {"items": [{"i": int, "verdict": "correct"|"partial"|"incorrect", "generic": bool, '
        '"language_errors": int, "note": string}]}.\n'
        "verdict: correct = the definition is fully supported by the quote (or an obvious direct consequence of it) AND tells a "
        "newcomer something useful about what the thing is/does; partial = true but empty, tautological, too narrow, "
        "misleading, or with a detail that the quote does not support; incorrect = contradicts or is not supported by the "
        "quote.\n"
        "generic = true if the term is an ordinary board-game word or an ordinary phrase that is not specific to this game "
        "(for example a word that appears in almost any board game's rules).\n"
        "language_errors = number of Ukrainian errors in the name and definition: typos, non-existent words, calques from "
        "English, wrong agreement, unnatural word choices. 0 if the text is correct. Keep note under 15 words.")


# ------------------------------------------------------------------------------------------------ main flow
def process_game(db, router, game, cfg, reg, tau, run_dir: Path, dry: bool, regate: bool, max_batches: int | None = None) -> dict:
    from sqlalchemy import select
    from rulesapp import models as m
    t0 = time.time()
    A = stage_candidates(db, game, cfg, reg, tau, router)
    B = stage_passages(db, game, cfg, A)
    terms = B["terms"]
    stats = A["stats"]
    stats["passage_missing"] = len(B["no_passage"])
    stats["candidates_with_passage"] = len(terms)
    batches, planned = make_batches(terms, cfg, cfg["candidates"]["gen_token_budget"])
    if max_batches:
        batches = batches[:max_batches]
    stats["batches_planned"] = len(batches)
    stats["tokens_planned"] = planned
    stats["terms_in_batches"] = sum(len(b) for b in batches)
    stats["stage_ab_seconds"] = round(time.time() - t0, 1)
    res = {"game": game.title, "stats": stats, "A_drops": A["drops"], "no_passage": B["no_passage"],
           "candidates_top": [{"term": e["surface"], "score": round(e["score"], 3), "count": e["count"],
                               "df_fraction": e["df_fraction"], "emph_share": round(e["emph_share"], 2),
                               "sources": sorted(e["sources"])} for e in A["ranked"][:cfg["candidates"]["retrieval_pool"]]]}
    if dry:
        return res
    Result, JResult = _schemas()
    base = game.base_document_id
    gen_file = run_dir / f"llm_{game.id}.json"
    raw: list[dict] = []
    if regate and gen_file.exists():
        saved = json.loads(gen_file.read_text(encoding="utf-8"))
        raw = saved["raw"]
        res["calls"] = saved.get("calls", [])
        res["repair_log"] = saved.get("repair_log", [])
    else:
        calls = []
        for bi, b in enumerate(batches):
            t1 = time.time()
            try:
                g = run_batch(router, b, cfg["writer_model"], gen_system_prompt(), None, Result, "gen")
            except Exception as e:  # noqa: BLE001
                calls.append({"batch": bi, "error": f"{type(e).__name__}: {str(e)[:200]}"})
                for t in b:
                    raw.append({"term": t["surface"], "key": list(t["key"]), "score": t["score"], "sources": sorted(t["sources"]),
                                "is_game_term": True, "llm_error": True, "count": t["count"], "df_fraction": t["df_fraction"],
                                "passages": [{k: p[k] for k in ("chunk_id", "page", "text")} for p in (t.get("use_passages") or t["passages"])]})
                continue
            recs = digest(b, g, A["rows"], base)
            for r, t in zip(recs, b):
                r["passages"] = [{k: p[k] for k in ("chunk_id", "page", "text")} for p in (t.get("use_passages") or t["passages"])]
            raw += recs
            calls.append({"batch": bi, "n_terms": len(b), "model": g.model, "prompt_tokens": g.prompt_tokens,
                          "completion_tokens": g.completion_tokens, "retried_json": g.retried, "salvaged": g.salvaged,
                          "seconds": round(time.time() - t1, 1)})
            print(f"  {game.title} gen batch {bi + 1}/{len(batches)}: {len(b)} terms, {g.prompt_tokens}+{g.completion_tokens} tok, "
                  f"{time.time() - t1:.0f}s", flush=True)
        res["calls"] = calls
        res["repair_log"] = []
        gen_file.write_text(json.dumps({"raw": raw, "calls": calls}, ensure_ascii=False, default=list, indent=1), encoding="utf-8")
    res["raw"] = raw
    res["_batches_terms"] = {t["surface"]: t for b in batches for t in b}
    return res


def apply_gates(res: dict, cfg: dict, support_thr: float | None) -> None:
    """Gate every raw record; fills res['gated'] = list of records with 'why' (list of failing checks)."""
    min_new = cfg["gates"]["tautology_min_new_content_words"]
    for r in res["raw"]:
        if r.get("llm_error"):
            r["why"] = ["llm_error"]
        elif r.get("no_item"):
            r["why"] = ["llm_no_item"]
        elif not r.get("is_game_term"):
            r["why"] = ["llm_declined_not_game_term"]
        else:
            r["why"] = gate_item(r, support_thr, min_new)


def repair_round(db, router, res: dict, cfg: dict, support_thr: float | None, game, run_dir: Path) -> None:
    """ONE repair retry by the other model for repairable failures (batched), then re-gate; remaining failures dropped."""
    Result, _ = _schemas()
    base = game.base_document_id
    repairable = {"llm_error", "llm_no_item", "quote_unverified", "no_definition", "language_wrong", "language_unsure", "ukrainian_name_not_cyrillic",
                  "definition_not_cyrillic", "truncated", "tautology", "support_below_threshold"}
    todo = [r for r in res["raw"] if r["why"] and set(r["why"]) <= repairable and (r.get("is_game_term") or r.get("no_item")) and r.get("passages")]
    res.setdefault("repair_log", [])
    from sqlalchemy import select
    from rulesapp import models as m
    rows = list(db.scalars(select(m.Chunk).where(m.Chunk.document_id == base, m.Chunk.method == "structural")))
    size = 4                      # repair requests carry the previous attempt too
    for s in range(0, len(todo), size):
        part = todo[s:s + size]
        batch = [{"surface": r["term"], "key": tuple(r["key"]), "score": r["score"], "sources": set(r["sources"]),
                  "count": r["count"], "df_fraction": r["df_fraction"], "passages": [
                      {"chunk_id": p["chunk_id"], "document_id": base, "page": p["page"], "text": p["text"]} for p in r["passages"]]}
                 for r in part]
        prevs = {i: {"ukrainian_name": r.get("ukrainian_name"), "definition_uk": r.get("definition_uk"), "quote": r.get("quote"),
                     "why": r["why"]} for i, r in enumerate(part)}
        try:
            g = run_batch(router, batch, cfg["repair_model"], repair_system_prompt(), prevs, Result, "repair")
        except Exception as e:  # noqa: BLE001
            res["repair_log"].append({"error": f"{type(e).__name__}: {str(e)[:200]}", "n_terms": len(part)})
            continue
        recs = digest(batch, g, rows, base)
        res["repair_log"].append({"n_terms": len(part), "model": g.model, "prompt_tokens": g.prompt_tokens,
                                  "completion_tokens": g.completion_tokens})
        for r, new in zip(part, recs):
            r["first_attempt"] = {k: r.get(k) for k in ("ukrainian_name", "definition_uk", "quote", "why", "support")}
            for k in ("is_game_term", "ukrainian_name", "definition_uk", "quote", "quote_passage", "quote_ok", "page",
                      "page_chunk", "page_from_pdf"):
                if k in new:
                    r[k] = new[k]
            r["repaired_by"] = g.model
            r.pop("support", None)
            r.pop("no_item", None)
            r.pop("llm_error", None)
    # support for the repaired items
    compute_support([r for r in todo if r.get("quote_ok") and r.get("definition_uk")])
    for r in todo:
        r["why"] = gate_item(r, support_thr, cfg["gates"]["tautology_min_new_content_words"]) if r.get("is_game_term") \
            else ["llm_declined_not_game_term"]
        r["repair_failed"] = bool(r["why"])


def finalize(res: dict, cfg: dict) -> None:
    acc, dropped = [], []
    for r in res["raw"]:
        (dropped if r["why"] else acc).append(r)
    acc, dups = merge_duplicates(acc)
    for d in dups:
        d["why"] = [f"duplicate_of:{d['dup_of']}"]
    res["accepted"] = acc
    res["dropped"] = dropped + dups
    res["drop_reasons"] = dict(Counter(w.split(":")[0] for r in res["dropped"] for w in r["why"]))
    res["drop_reasons_first"] = dict(Counter(r["why"][0].split(":")[0] for r in res["dropped"]))
    res["accepted_sources"] = dict(Counter(s for r in acc for s in r["sources"]))
    res["accepted_primary_source"] = dict(Counter(r["sources"][0] if r["sources"] else "?" for r in acc))


def judge_sample(router, res: dict, cfg: dict, seed: int) -> dict:
    _, JResult = _schemas()
    from rulesapp.content.common import generate_json
    rng = random.Random(seed)
    acc = res["accepted"]
    sample = rng.sample(acc, min(cfg["sample"]["per_game"], len(acc)))
    lines = []
    for i, r in enumerate(sample, 1):
        lines.append(f"{i}. TERM: {r['term']} | NAME: {r.get('ukrainian_name')} | DEFINITION: {r['definition_uk']} | QUOTE: {r['quote']}")
    msgs = [{"role": "system", "content": judge_system_prompt()}, {"role": "user", "content": "\n".join(lines) + "\n\nCheck all entries."}]
    router.stage = "judge"
    g = generate_json(router, "content", msgs, JResult, OPERATION + "_judge", 2500, model=cfg["judge_model"], cap=6000)
    by = {it.i: it for it in g.obj.items}
    out = []
    for i, r in enumerate(sample, 1):
        it = by.get(i)
        out.append({"term": r["term"], "verdict": (it.verdict.strip().lower() if it else "missing"), "generic": bool(it.generic) if it else None,
                    "language_errors": it.language_errors if it else None, "note": it.note if it else None})
    n = len(out)
    vc = Counter(o["verdict"] for o in out)
    return {"model": g.model, "n": n, "verdicts": dict(vc), "strict_correct": vc.get("correct", 0) / n if n else None,
            "generic_share": sum(1 for o in out if o["generic"]) / n if n else None,
            "language_errors": sum(o["language_errors"] or 0 for o in out), "items": out}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--regate", action="store_true", help="no LLM generation: reuse stored LLM output of today's run")
    ap.add_argument("--games", nargs="*")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--run-dir")
    ap.add_argument("--max-batches", type=int, help="smoke test: only the first N generation batches per game")
    a = ap.parse_args()
    cfg = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))
    games = a.games or cfg["games"]
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from ragrules import runmeta
    from ragrules.llm.router import Router

    reg = load_registry()
    day = dt.date.today().isoformat()
    run_dir = Path(a.run_dir) if a.run_dir else ROOT / "runs" / f"{day}_glossary_v4"
    run_dir.mkdir(parents=True, exist_ok=True)
    router = None
    if not a.dry_run:
        router = CountingRouter(Router(cache_dir=str(ROOT / "cache"), ledger_path=str(ROOT / "cache" / "ledger.jsonl"),
                                       mode="experiment"), run_dir / "llm_calls.json", cfg["llm_call_cap"])
    results = []
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        lang = "en"
        cal = calibrate_generic(cfg, reg, lang, db)
        tau = cal["tau"]
        print(f"generic tau={tau:.3f} accuracy={cal['accuracy']} n={cal['n']} interval={cal.get('interval')}", flush=True)
        for title in games:
            game = db.scalar(select(m.Game).where(m.Game.title == title))
            if game is None:
                print("game not found:", title)
                continue
            r = process_game(db, router, game, cfg, reg, tau, run_dir, a.dry_run, a.regate, a.max_batches)
            results.append(r)
            s = r["stats"]
            print(f"{title}: chunks={s['n_chunks']} cand_raw={s['candidates_raw']} after_filters={s['candidates_after_filters']} "
                  f"with_passage={s['candidates_with_passage']} batches={s['batches_planned']} drops={s['drops']}", flush=True)
        if a.dry_run:
            (run_dir / "dry_run.json").write_text(json.dumps({"calibration": cal, "games": [
                {k: v for k, v in r.items() if k not in ("raw", "_batches_terms")} for r in results]}, ensure_ascii=False, indent=1),
                encoding="utf-8")
            return 0
        # support threshold from the NEGATIVE baseline of all games, before any gate is applied
        for r in results:
            ok = [x for x in r["raw"] if x.get("quote_ok") and x.get("definition_uk") and x.get("is_game_term")]
            r["_support_pool"] = ok
            compute_support(ok)
        neg = [v for r in results for x in r["_support_pool"] for v in x.get("_neg", [])]
        thr = percentile(neg, cfg["gates"]["support_negative_percentile"])
        pos = [x["support"] for r in results for x in r["_support_pool"] if "support" in x]
        support = {"threshold": thr, "negative_p50": percentile(neg, 50), "negative_p95": percentile(neg, 95),
                   "positive_p5": percentile(pos, 5), "positive_p50": percentile(pos, 50), "n_neg": len(neg), "n_pos": len(pos)}
        print("support threshold", support, flush=True)
        for r in results:
            game = db.scalar(select(m.Game).where(m.Game.title == r["game"]))
            apply_gates(r, cfg, thr)
            first_fail = sum(1 for x in r["raw"] if x["why"])
            r["stats"]["gen_items"] = len(r["raw"])
            r["stats"]["failed_first_pass"] = first_fail
            r["stats"]["first_pass_reasons"] = dict(Counter(w.split(":")[0] for x in r["raw"] for w in x["why"]))
            if not a.regate:
                repair_round(db, router, r, cfg, thr, game, run_dir)
            else:
                for x in r["raw"]:
                    pass
            finalize(r, cfg)
            r["stats"]["accepted"] = len(r["accepted"])
            if not a.no_judge and not a.regate and len(r["accepted"]) >= 1:
                try:
                    r["judge"] = judge_sample(router, r, cfg, cfg["sample"]["seed"])
                except Exception as e:  # noqa: BLE001
                    r["judge"] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
            print(f"{r['game']}: gen_items={len(r['raw'])} first_fail={first_fail} accepted={len(r['accepted'])} "
                  f"drops={r['drop_reasons']} real_calls={router.real_calls}", flush=True)
    for r in results:
        for x in r["raw"]:
            x.pop("_neg", None)
        r.pop("_support_pool", None)
        r.pop("_batches_terms", None)
    out = {"date": day, "config": str(CFG_PATH.relative_to(ROOT)), "tau_calibration": cal, "support": support,
           "llm": {"real_calls": router.real_calls, "log": router.log}, "games": results}
    (run_dir / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=list), encoding="utf-8")
    runmeta.write_config(run_dir, {"experiment": "glossary_v4", "prompt_version": PROMPT_VERSION, "config_file": str(CFG_PATH.relative_to(ROOT)),
                                   "writer": cfg["writer_model"], "repair_and_judge": cfg["repair_model"], "games": games,
                                   "tau": tau, "support_threshold": thr})
    md = render(out)
    (run_dir / "summary.md").write_text(md, encoding="utf-8")
    (ROOT / "reports" / "system" / "glossary_v4.md").write_text(md, encoding="utf-8")
    return 0


# ------------------------------------------------------------------------------------------------ report
def cell(s) -> str:
    return str(s if s is not None else "").replace("|", "/").replace("\n", " ").strip()


def render(out: dict) -> str:
    cal, sup = out["tau_calibration"], out["support"]
    L = ["# Glossary v4 (prototype, outside the product)", "",
         f"Date {out['date']}. Config and criteria (fixed before the run): `{out['config']}`. Script: `scripts/glossary_v4.py`. "
         "Only the BASE document of each game is used.", "",
         f"Generic filter: tau = {cal['tau']:.3f} (generic iff the term occurs in >= tau of the other games' rulebooks); chosen "
         f"as the accuracy-maximising cut on {cal['n']} labelled rows, accuracy {cal['accuracy']:.3f}, equally good interval "
         f"{[round(x, 3) for x in cal.get('interval', [])]}.",
         f"Support threshold = {sup['threshold']:.3f} (95th percentile of {sup['n_neg']} negative pairs; negative median "
         f"{sup['negative_p50']:.3f}; positive pairs median {sup['positive_p50']:.3f}, 5th percentile {sup['positive_p5']:.3f}).", "",
         "## Stage counts", "",
         "| game | chunks | raw candidates | after generic+nested filters | with passage | LLM items | first-pass failures | accepted |",
         "|---|---|---|---|---|---|---|---|"]
    for r in out["games"]:
        s = r["stats"]
        L.append(f"| {r['game']} | {s['n_chunks']} | {s['candidates_raw']} | {s['candidates_after_filters']} | "
                 f"{s['candidates_with_passage']} | {s.get('gen_items')} | {s.get('failed_first_pass')} | {s.get('accepted')} |")
    L += ["", "## Drop reasons (all reasons per dropped item, after the repair retry)", "", "| game | reasons |", "|---|---|"]
    for r in out["games"]:
        L.append(f"| {r['game']} | {cell(json.dumps(r.get('drop_reasons'), ensure_ascii=False))} |")
    L += ["", "Candidate-stage drops (no LLM):", ""]
    for r in out["games"]:
        L.append(f"- {r['game']}: {r['stats']['drops']}; no passage containing the term: {r['stats'].get('passage_missing')}")
    L += ["", "## Sources of candidates", "", "| game | raw by source | after filters by source | accepted (any source) |", "|---|---|---|---|"]
    for r in out["games"]:
        s = r["stats"]
        L.append(f"| {r['game']} | {s['candidates_by_source_raw']} | {s['candidates_by_source_after_filters']} | {r.get('accepted_sources')} |")
    L += ["", "## LLM usage", "", f"Real (non-cached) calls: {out['llm']['real_calls']} (cap 120).", "",
          "| stage | calls | prompt tokens | completion tokens | mean latency s |", "|---|---|---|---|---|"]
    by = defaultdict(list)
    for x in out["llm"]["log"]:
        by[x["stage"]].append(x)
    for st, xs in by.items():
        real = [x for x in xs if not x["cached"]]
        L.append(f"| {st} | {len(real)} real / {len(xs)} total | {sum(x['prompt_tokens'] for x in real)} | "
                 f"{sum(x['completion_tokens'] for x in real)} | {sum(x['latency_s'] for x in real) / max(len(real), 1):.1f} |")
    L += ["", "## Judge sample (other family, automatic) and criteria", "",
          "| game | accepted | judged | correct | partial | incorrect | generic | language errors |", "|---|---|---|---|---|---|---|---|"]
    for r in out["games"]:
        j = r.get("judge") or {}
        v = j.get("verdicts", {})
        L.append(f"| {r['game']} | {len(r['accepted'])} | {j.get('n')} | {v.get('correct', 0)} | {v.get('partial', 0)} | "
                 f"{v.get('incorrect', 0)} | {sum(1 for i in j.get('items', []) if i['generic'])} | {j.get('language_errors')} |")
    for r in out["games"]:
        L += ["", f"## {r['game']}: accepted terms ({len(r['accepted'])})", "",
              "| term | ukrainian name | definition | quote | page | support | source |", "|---|---|---|---|---|---|---|"]
        for t in sorted(r["accepted"], key=lambda x: x["term"].lower()):
            L.append(f"| {cell(t['term'])} | {cell(t.get('ukrainian_name'))} | {cell(t['definition_uk'])} | {cell(t['quote'])} | "
                     f"{t.get('page')} | {t.get('support')} | {','.join(t['sources'])} |")
        L += ["", f"### {r['game']}: dropped items", "", "| term | reasons | definition (if any) |", "|---|---|---|"]
        for t in r["dropped"]:
            L.append(f"| {cell(t['term'])} | {cell(', '.join(t['why']))} | {cell(t.get('definition_uk'))} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    sys.exit(main())

"""Contextual chunks (hierarchical RAG, stage 1), shared by the product job (understanding/service.py) and
scripts/hrag_contextual_chunks.py: batching, prompt, parsing, no-LLM validation. No LLM calls and no DB access here."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

PROMPT_VERSION = "hrag-ctx-2"
LANG = "uk"
BATCH_MAX = 4                  # chunks per call
CHUNK_CHARS = 1100             # own text shown to the model (cut)
NEIGHBOUR_CHARS = 160          # snippet of the previous / next chunk
MAX_REQUEST = 6000
SUPPORT_THRESHOLD = 0.60       # qa/cite_align.SUPPORT_THRESHOLD (reports/system/support_score_check.md)
MIN_WORDS, MAX_WORDS, MAX_CHARS, MAX_SENT = 8, 45, 320, 2


# ------------------------------------------------------------------------------------------------ pure functions
@dataclass
class Item:
    chunk_id: str
    path: str                  # section path ('A > B') or ''
    pages: list[int]
    text: str
    prev_snip: str = ""
    next_snip: str = ""
    prev_title: str = ""
    next_title: str = ""


def chunk_order_key(chunk_id: str) -> tuple:
    """Document order: the numeric tail of ids such as 'doc:structural:17' (ids sort as text otherwise)."""
    m = re.search(r"(\d+)$", chunk_id)
    return (int(m.group(1)) if m else 10 ** 9, chunk_id)


def title_of(path: str | None, text: str) -> str:
    if path:
        return path.split(" > ")[-1].strip()
    first = (text or "").strip().split("\n", 1)[0]
    return first[:60]


def snippet(text: str, n: int) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "..."


def make_items(rows: list[dict]) -> list[Item]:
    """rows: dicts id, section_path, pages, text (any order) -> Items in document order with neighbour info."""
    rows = sorted(rows, key=lambda r: chunk_order_key(r["id"]))
    out = []
    for i, r in enumerate(rows):
        p = rows[i - 1] if i else None
        n = rows[i + 1] if i + 1 < len(rows) else None
        out.append(Item(r["id"], r.get("section_path") or "", list(r.get("pages") or []), r["text"],
                        snippet(p["text"], NEIGHBOUR_CHARS) if p else "", snippet(n["text"], NEIGHBOUR_CHARS) if n else "",
                        title_of(p.get("section_path"), p["text"]) if p else "",
                        title_of(n.get("section_path"), n["text"]) if n else ""))
    return out


def outline(items: list[Item], max_titles: int = 40) -> str:
    """Section titles of the document in order (titles only), without repeats of the same path."""
    seen, lines = set(), []
    for it in items:
        t = it.path or title_of(None, it.text)
        if t and t not in seen:
            seen.add(t)
            lines.append(t)
    return "\n".join("- " + x for x in lines[:max_titles])


SYSTEM = (
    "You write short navigation contexts for fragments (chunks) of a board game rulebook. A context helps a reader who "
    "knows nothing about the game to see where the fragment sits in the rules and what role it plays in play.\n"
    "Write each context in natural Ukrainian: ONE or TWO sentences, 15-30 words. Start directly with the part of the rules "
    "and a colon, in the form '<the part of the rules>: <what it lets the player do or decide, or when it is used in play>' "
    "(use the section path and the neighbouring parts to name the part).\n"
    "RULES: use ONLY information that is in the fragment itself (its text is given); the neighbours and the outline are "
    "only for the place in the rules. Do not add rules, numbers or names that are not in the fragment. Do not repeat the "
    "fragment's sentences; summarise its purpose. Do not start with a demonstrative such as 'Цей ...' or 'У цьому ...'. If the rulebook "
    "text is not Ukrainian, give game terms in Ukrainian with the original term in parentheses at the first mention. "
    "Reply with ONLY JSON: {\"items\": [{\"i\": 1, \"context\": \"...\"}, ...]} with one entry per fragment number."
)


def build_messages(batch: list[Item], outline_text: str, hints: dict[str, str] | None = None) -> list[dict]:
    parts = ["Outline of the rulebook (section titles in order):\n" + outline_text, ""]
    for n, it in enumerate(batch, 1):
        h = (hints or {}).get(it.chunk_id)
        parts.append(f"=== Fragment {n} ===\nSection path: {it.path or '(none)'}   pages: {it.pages}\n"
                     f"Previous part: {it.prev_title or '-'}: {it.prev_snip or '-'}\n"
                     f"Next part: {it.next_title or '-'}: {it.next_snip or '-'}\n"
                     f"TEXT:\n{(it.text or '')[:CHUNK_CHARS].strip()}")
        if h:
            parts.append(f"(Your previous context for fragment {n} was rejected: {h}. Write a better one.)")
    parts.append(f"Write the contexts for fragments 1..{len(batch)}.")
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n".join(parts)}]


def completion_for(n: int) -> int:
    """Gemini counts reasoning tokens in the completion (glossary_v4 experience: 700 + 420 per item)."""
    return 700 + 420 * n


def make_batches(items: list[Item], outline_text: str, est, hints: dict[str, str] | None = None,
                 max_n: int = BATCH_MAX, limit: int = MAX_REQUEST - 80) -> list[list[Item]]:
    """Greedy batches in document order: <= max_n chunks and estimate(messages)+completion <= limit; a chunk that does not fit
    even alone still gets its own batch (its text is cut to CHUNK_CHARS, so this is only a guard)."""
    out, cur = [], []
    for it in items:
        trial = cur + [it]
        if cur and (len(trial) > max_n or est(build_messages(trial, outline_text, hints)) + completion_for(len(trial)) > limit):
            out.append(cur)
            cur = [it]
        else:
            cur = trial
    if cur:
        out.append(cur)
    return out


def parse_reply(obj, n: int) -> dict[int, str]:
    """{'items': [{'i': k, 'context': str}]} -> {k: context} for 1 <= k <= n (first answer per number wins)."""
    res: dict[int, str] = {}
    lst = obj.get("items") if isinstance(obj, dict) else obj
    for e in lst if isinstance(lst, list) else []:
        try:
            k, c = int(e.get("i")), str(e.get("context") or "").strip()
        except Exception:  # noqa: BLE001
            continue
        if 1 <= k <= n and c and k not in res:
            res[k] = c
    return res


def n_sentences(text: str) -> int:
    return len([s for s in re.split(r"(?<=[.!?…])\s+", text.strip()) if re.search(r"\w", s)])


def n_words(text: str) -> int:
    return len(re.findall(r"[^\W_]+", text, re.U))


def validate_static(ctx: str, lang: str = LANG) -> list[str]:
    """Reasons from the no-embedding checks ([] = ok): length bounds, sentence count, language, script, truncation."""
    from ..qa import langcheck, truncation
    why = []
    w = n_words(ctx)
    if w < MIN_WORDS:
        why.append(f"too_short({w}w)")
    if w > MAX_WORDS or len(ctx) > MAX_CHARS:
        why.append(f"too_long({w}w,{len(ctx)}c)")
    if n_sentences(ctx) > MAX_SENT:
        why.append(f"too_many_sentences({n_sentences(ctx)})")
    ignore = re.findall(r"\(([^)]+)\)", ctx)
    lc = langcheck.check(ctx, lang, ignore=ignore)
    if lc in ("wrong", "unsure"):
        why.append(f"language_{lc}")
    if truncation.truncated(ctx, None):
        why.append("truncated")
    return why


def support_score(embed, ctx: str, chunk_text: str) -> float:
    import numpy as np
    v = np.asarray(embed([ctx, chunk_text[:CHUNK_CHARS * 2]]), dtype="float32")
    v = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    return float(v[0] @ v[1])


def negative_baseline(embed, ctxs: dict[str, str], texts: dict[str, str], seed: int = 20261102) -> list[float]:
    """cosine(context of chunk A, text of a DIFFERENT chunk B of the same document): how high an unrelated pair scores."""
    import random
    rnd = random.Random(seed)
    ids = [i for i in ctxs if i in texts]
    out = []
    for i in ids:
        others = [j for j in texts if j != i]
        if others:
            out.append(support_score(embed, ctxs[i], texts[rnd.choice(others)]))
    return out


def own_ranks(embed, ctxs: dict[str, str], texts: dict[str, str]) -> list[int]:
    """Diagnostic: rank (1 = best) of the context's own chunk among ALL chunks of the document by bge-m3 cosine."""
    import numpy as np
    ids = list(texts)
    cv = np.asarray(embed([ctxs[i] for i in ctxs if i in texts] + [texts[i][:CHUNK_CHARS * 2] for i in ids]), dtype="float32")
    cv = cv / np.maximum(np.linalg.norm(cv, axis=1, keepdims=True), 1e-9)
    k = len([i for i in ctxs if i in texts])
    sim = cv[:k] @ cv[k:].T
    out = []
    for a, cid in enumerate([i for i in ctxs if i in texts]):
        out.append(int((sim[a] > sim[a][ids.index(cid)]).sum()) + 1)
    return out


def percentiles(xs: list[float], ps=(1, 5, 10, 25, 50, 75, 90, 95)) -> dict:
    if not xs:
        return {}
    s = sorted(xs)
    return {p: round(s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))], 3) for p in ps}



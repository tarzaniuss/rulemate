"""Helpers for P4 limit measurements: realistic requests from real chunks, a fake provider
for --dry-run, router factory with wait accounting, summary table. No network here."""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
from collections import defaultdict
from pathlib import Path

from ragrules.chunking.structural import chunk_blocks
from ragrules.llm.router import (Router, TransportError, TransportResult, estimate_tokens)
from ragrules.schemas import Block, Chunk

BLOCKS_DIR = Path("runs/2026-10-08_parse_pymupdf_layout2/blocks")
PREFERRED_DOCS = ["carcassonne", "wingspan", "catan"]
LIMIT = 6000

PLAN_ESTIMATE = {"doc_type": 3000, "block_typing": 3000, "contextualize": 3500, "edge_exception": 2000,
                 "rag_answer": 4000, "query_rewrite": 700, "judge": 2000}


# ---------------------------------------------------------------- text helpers
def truncate_tokens(text: str, n: int) -> str:
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    ids = enc.encode(text, disallowed_special=())
    return text if len(ids) <= n else enc.decode(ids[:max(n, 0)])


def fit(make, mct: int, limit: int = LIMIT) -> tuple[list[dict], int]:
    """make(scale) -> messages. Shrink scale until estimate + mct <= limit. Returns (messages, estimate)."""
    scale = 1.0
    while True:
        msgs = make(scale)
        est = estimate_tokens(msgs)
        if est + mct <= limit or scale < 0.05:
            return msgs, est
        scale *= 0.85


def pick_docs(blocks_dir: Path = BLOCKS_DIR, n: int = 3) -> list[str]:
    names = sorted(p.stem for p in Path(blocks_dir).glob("*.jsonl"))
    out = [x for pref in PREFERRED_DOCS for x in names if x == pref]
    for x in names:
        if len(out) >= n:
            break
        if x not in out:
            out.append(x)
    return out[:n]


def load_doc(doc_id: str, blocks_dir: Path = BLOCKS_DIR) -> tuple[list[Block], list[Chunk]]:
    blocks = [Block(**json.loads(line)) for line in
              (Path(blocks_dir) / f"{doc_id}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    chunks = [c for c in chunk_blocks(blocks) if len(c.text.split()) >= 40]
    return blocks, chunks


EXC_RE = re.compile(r"\b(except|unless|however|may not|cannot|can't|instead)\b", re.I)


def _find_exception(chunks: list[Chunk]) -> int:
    for i, c in enumerate(chunks):
        if EXC_RE.search(c.text) and len(c.text.split()) > 60:
            return i
    return len(chunks) // 2


def _sys(role: str) -> dict:
    return {"role": "system", "content": role}


# ---------------------------------------------------------------- request builders
# Each builder(blocks, chunks, k) -> (make(scale)->messages, max_completion_tokens)
def b_doc_type(blocks, chunks, k):
    first = "\n".join(b.text for b in blocks if b.page <= 2 and b.text.strip())

    def make(s):
        return [_sys("Classify a board game rulebook. Answer JSON only: "
                     '{"kind": "standalone|expansion|appendix|standalone_compatible", "base_game": str|null, '
                     '"evidence": "exact quote"}.'),
                {"role": "user", "content": "First pages of the PDF:\n" + truncate_tokens(first, int(2500 * s))}]
    return make, 400


def b_block_typing(blocks, chunks, k):
    bl = [b for b in blocks if b.page >= 3 and b.region in ("text", "sidebar", "caption") and len(b.text) > 40]
    start = (len(bl) // 3) * k % max(len(bl) - 10, 1)
    sel = bl[start:start + 10]

    def make(s):
        body = "\n\n".join(f"[{i}] {truncate_tokens(b.text, int(250 * s))}" for i, b in enumerate(sel))
        return [_sys("Label each numbered block as one of: rule, exception, example, sidebar, setup, scoring, "
                     'end_game, reference. Answer JSON: {"labels": {"0": "rule", ...}}.'),
                {"role": "user", "content": body}]
    return make, 600


def b_contextualize(blocks, chunks, k):
    i = (len(chunks) // 2 + 7 * k) % len(chunks)
    sec = chunks[max(0, i - 6):i + 6]

    def make(s):
        section = "\n\n".join(c.text for c in sec)
        return [_sys("You see a rulebook section and one chunk of it. Write 1-2 sentences of context that "
                     "situate the chunk in the section, to improve search. Answer with the context only."),
                {"role": "user", "content": "<section>\n" + truncate_tokens(section, int(3000 * s)) +
                 "\n</section>\n<chunk>\n" + truncate_tokens(chunks[i].text, int(400 * s)) + "\n</chunk>"}]
    return make, 300


def b_edge_exception(blocks, chunks, k):
    i = _find_exception(chunks)
    cand = [j for j in sorted(range(len(chunks)), key=lambda j: abs(j - i)) if j != i][:5]

    def make(s):
        body = "Exception:\n" + truncate_tokens(chunks[i].text, int(350 * s)) + "\n\nCandidate rules:\n" + \
               "\n".join(f"({n}) {truncate_tokens(chunks[j].text, int(300 * s))}" for n, j in enumerate(cand))
        return [_sys("Which candidate rule does the exception modify? "
                     'Answer JSON: {"rule": index|null, "evidence": "quote"}.'),
                {"role": "user", "content": body}]
    return make, 300


def b_rag_answer(blocks, chunks, k):
    s0 = (len(chunks) // 4 + 3 * k) % max(len(chunks) - 8, 1)
    sel = chunks[s0:s0 + 8]

    def make(s):
        ctx = "\n\n".join(f"[{n + 1}] (p.{c.pages[0]}) {truncate_tokens(c.text, int(450 * s))}"
                          for n, c in enumerate(sel))
        return [_sys("Answer the question using ONLY the numbered rule fragments. Cite fragment numbers. "
                     "If the answer is not there, say so."),
                {"role": "user", "content": f"Fragments:\n{ctx}\n\nQuestion: What can a player do during "
                                            "their turn, and are there exceptions?"}]
    return make, 800


def b_query_rewrite(blocks, chunks, k):
    c = chunks[(len(chunks) // 3 + k) % len(chunks)]

    def make(s):
        return [_sys("Rewrite the follow-up question as a standalone question for rule search. "
                     "Answer with the question only."),
                {"role": "user", "content": "Previous question: Can I place a tile next to an opponent's?\n"
                 "Previous answer (excerpt): " + truncate_tokens(c.text, int(350 * s)) +
                 "\nFollow-up: And what if it's the last one?"}]
    return make, 200


def b_judge(blocks, chunks, k):
    c = chunks[(len(chunks) // 2 + k) % len(chunks)]

    def make(s):
        return [_sys("You are a judge. Compare the candidate answer with the reference. Answer JSON: "
                     '{"verdict": "correct|partial|incorrect", "refusal_correct": bool|null, "reason": str}.'),
                {"role": "user", "content": "Question: What happens when the draw pile runs out?\n"
                 "Evidence: " + truncate_tokens(c.text, int(600 * s)) +
                 "\nReference answer: The game continues with the discard pile reshuffled.\n"
                 "Candidate answer: When the pile is empty the game ends immediately. (fragment 2)"}]
    return make, 400


BUILDERS = {"doc_type": b_doc_type, "block_typing": b_block_typing, "contextualize": b_contextualize,
            "edge_exception": b_edge_exception, "rag_answer": b_rag_answer,
            "query_rewrite": b_query_rewrite, "judge": b_judge}


def oversize_messages(chunks: list[Chunk], target: int = 9000) -> list[dict]:
    """Real rule text concatenated to ~target estimated tokens."""
    parts: list[str] = []
    i = 0
    while True:
        parts.append(chunks[i % len(chunks)].text)
        i += 1
        msgs = [{"role": "user", "content": "\n\n".join(parts) + "\n\nSummarise in one sentence."}]
        if estimate_tokens(msgs) >= target or i > 400:
            return msgs


def shared_prefix_messages(chunks: list[Chunk], question: str, min_tokens: int = 1300) -> list[dict]:
    parts: list[str] = []
    i = 0
    while True:
        parts.append(chunks[i % len(chunks)].text)
        i += 1
        sysmsg = "Answer using these rules only.\n\n" + "\n\n".join(parts)
        if estimate_tokens([{"role": "system", "content": sysmsg}]) >= min_tokens or i > 100:
            break
    return [{"role": "system", "content": sysmsg}, {"role": "user", "content": question}]


# ---------------------------------------------------------------- fake provider (dry-run)
class FakeClock:
    def __init__(self):
        self.t = 1000.0
        self.sleeps: list[float] = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


class FakeTransport:
    """No network. Mimics: 413 above groq_tpm, prompt cache on repeated >=1024-token prefix,
    429 after `rate_limit_after[model]` calls (with a body) and every `fail_every`-th call."""

    def __init__(self, groq_tpm: int = 8000, rate_limit_after: dict | None = None, fail_every: int = 0):
        self.groq_tpm, self.rate_limit_after = groq_tpm, rate_limit_after or {}
        self.fail_every = fail_every
        self.calls = 0
        self.per_model: dict[str, int] = defaultdict(int)
        self.seen_prefix: set[str] = set()

    def __call__(self, provider, model, messages, mct, temperature, effort, rf) -> TransportResult:
        self.calls += 1
        self.per_model[model] += 1
        n = estimate_tokens(messages)
        if provider == "groq" and n + mct > self.groq_tpm:
            raise TransportError(413, "FAKE: Request too large for model, TPM limit 8000", {})
        lim = self.rate_limit_after.get(model)
        if (lim is not None and self.per_model[model] > lim) or \
                (self.fail_every and self.calls % self.fail_every == 0 and provider == "groq"):
            raise TransportError(429, "FAKE: RESOURCE_EXHAUSTED quota exceeded", {"retry-after": "1"})
        cached = 0
        if provider == "groq" and messages and messages[0]["role"] == "system":
            h = hashlib.sha1(messages[0]["content"].encode()).hexdigest()
            if n >= 1024 and h in self.seen_prefix:
                cached = (n // 128) * 128 // 2
            self.seen_prefix.add(h)
        reasoning = 0
        if effort:
            reasoning = 60 if effort == "low" else 220
        comp = min(mct, 90 + reasoning)
        return TransportResult(text='{"fake": true}', prompt_tokens=n, completion_tokens=comp,
                               reasoning_tokens=reasoning, cached_tokens=cached,
                               headers={"x-ratelimit-remaining-tokens": "7000"})


class WaitLog:
    def __init__(self, sleep):
        self._sleep, self.waits = sleep, []

    def __call__(self, s):
        self.waits.append(s)
        self._sleep(s)

    @property
    def total(self):
        return sum(self.waits)


def make_router(dry: bool, cache_dir=None, ledger_path=None, no_fallback=False, max_retries=None,
                transport: FakeTransport | None = None, unlimited_rate=False):
    """Returns (router, WaitLog, transport_or_None). dry -> fake transport + fake clock, temp dirs."""
    import time

    if dry:
        tmp = Path(tempfile.mkdtemp(prefix="p4dry_"))
        cache_dir = cache_dir or tmp / "cache"
        ledger_path = ledger_path or Path(cache_dir) / "ledger.jsonl"
        clock = FakeClock()
        transport = transport or FakeTransport()
        wl = WaitLog(clock.sleep)
        r = Router(cache_dir=cache_dir, ledger_path=ledger_path, transport=transport, clock=clock.now, sleep=wl)
    else:
        wl = WaitLog(time.sleep)
        kw = {}
        if cache_dir:
            kw["cache_dir"] = cache_dir
        if ledger_path:
            kw["ledger_path"] = ledger_path
        r = Router(sleep=wl, **kw)
        transport = None
    if no_fallback:
        r.cfg["fallbacks"] = {}
    if max_retries is not None:
        r.max_retries = max_retries
    if unlimited_rate:
        for pc in r.cfg["providers"].values():
            for m in pc["models"].values():
                m["rpm"] = None
                m["tpm"] = None
    return r, wl, transport


def last_ledger_headers(ledger_path) -> dict:
    p = Path(ledger_path)
    if not p.exists():
        return {}
    lines = p.read_text(encoding="utf-8").splitlines()
    if not lines:
        return {}
    d = json.loads(lines[-1])
    return {k: v for k, v in d.items() if k.startswith("x-ratelimit") or k == "retry-after"}


# ---------------------------------------------------------------- summary
def is_truncated(r: dict) -> bool:
    """finish_reason=length when recorded; otherwise completion hit max_completion_tokens."""
    fr = r.get("finish_reason")
    if fr is not None:
        return fr == "length"
    return (r.get("completion_tokens") or 0) >= (r.get("max_completion_tokens") or 10 ** 9)


def summarize(rows: list[dict]) -> list[dict]:
    """Group successful rows of section 'ops' by (operation, model, effort). Within a group only the
    latest attempt (field `attempt`, default 1) is used; older attempts stay in results.jsonl."""
    g: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        if r.get("section") == "ops" and r.get("status") == "ok":
            g[(r["operation"], r["model"], r.get("effort") or "-")].append(r)
    out = []
    for (op, model, eff), rs in g.items():
        att = max(x.get("attempt", 1) for x in rs)
        rs = [x for x in rs if x.get("attempt", 1) == att]

        def st(f):
            v = [x[f] for x in rs]
            return round(sum(v) / len(v), 1), max(v)
        pm, px = st("prompt_tokens")
        cm, cx = st("completion_tokens")
        rm, rx = st("reasoning_tokens")
        lat = [x["latency_s"] for x in rs]
        out.append({"operation": op, "model": model, "effort": eff, "attempt": att,
                    "max_completion_tokens": max(x.get("max_completion_tokens") or 0 for x in rs), "n": len(rs),
                    "prompt_mean": pm, "prompt_max": px, "completion_mean": cm, "completion_max": cx,
                    "reasoning_mean": rm, "reasoning_max": rx,
                    "truncated_frac": round(sum(is_truncated(x) for x in rs) / len(rs), 2),
                    "latency_mean_s": round(sum(lat) / len(lat), 2), "latency_max_s": round(max(lat), 2),
                    "plan_estimate": PLAN_ESTIMATE.get(op)})
    return sorted(out, key=lambda d: (list(PLAN_ESTIMATE).index(d["operation"]), d["model"], d["effort"]))


def md_table(rows: list[dict]) -> str:
    if not rows:
        return "(no rows)\n"
    cols = list(rows[0])
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows]
    return "\n".join(lines) + "\n"

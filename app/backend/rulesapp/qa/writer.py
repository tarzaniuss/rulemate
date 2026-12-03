"""Two-step answer prototype (experiment scripts/hrag_writer_experiment.py). OFF in the product: nothing in qa/service.py calls it.

Question it serves: are the language flaws of the V3 answers caused by the writing model? Step 1 (EVIDENCE, a big-context model on
the full V3 context) extracts a compact JSON of the facts the answer needs, each with a verbatim quote and its document/page,
plus the game concepts to explain. Step 2 (WRITER, any model; the 6000-token Groq model fits because it sees only the evidence)
writes the answer from the evidence and cites with [n] markers. Code then verifies the quotes against the excerpts the model
saw and attaches the same checks as the product (check_citations, langcheck, truncation, origterms, foreign)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Sequence

from ragrules.eval.citation_parse import Citation, loads_lenient
from ragrules.llm.router import estimate_tokens

from . import foreign, generation, langcheck, origterms, truncation

EVIDENCE_COMPLETION = 2500       # hard limit of the evidence JSON (max_completion_tokens of step 1)
WRITER_COMPLETION = 2000
WRITER_SAFETY = 150
MAX_FACTS = 14
MAX_CONCEPTS = 6
MAX_BACKGROUND = 3

EVIDENCE_SYSTEM = (
    "You prepare the EVIDENCE for a board game rules assistant. Use ONLY the rule excerpts, the game notes and the "
    "BoardGameGeek line given by the user; no outside knowledge. Do NOT write the answer. Reply with ONE JSON object and "
    "nothing else:\n"
    '{"facts": [{"id": integer starting at 1, "fact": string, "doc": string, "page": integer, "quote": string}], '
    '"concepts": [{"term": string, "role": string}], "background": [string], "missing": string}\n'
    "Rules:\n"
    "1. facts: every rule, number, condition or exception that an answer to the question must state, ordered in the order "
    "that helps the asker (not the document order); at most 14. \"fact\" is ONE short plain sentence in the language of the "
    "excerpt, keeping the rulebook's game terms. \"doc\" and \"page\" are copied from the header [doc=... page=...] of the "
    "excerpt; \"quote\" is the passage of that excerpt that states the fact, copied VERBATIM character by character "
    "(4 to 45 words, never translated, never joined from two places). Never invent a fact.\n"
    "2. concepts: at most 6 game terms or mechanics that a newcomer must understand to follow the answer, with \"role\": one "
    "short sentence saying what the thing is for and how it connects to the others, taken from the excerpts or the game notes.\n"
    "3. background: at most 3 short facts from the BoardGameGeek line (players, time, age), only if the question needs them; "
    "they are not rules and have no quote.\n"
    "4. missing: what the question asks and the excerpts do not state (empty string if nothing).\n"
    "5. Keep everything compact; the whole object must stay under 1800 words of tokens."
)

WRITER_SYSTEM = (
    "You write the final reply of a board game rules assistant to a player, in {lang}. You get the question and EVIDENCE: "
    "numbered facts taken from the rulebook (each with the supporting quote), game concepts with their role, and sometimes "
    "background data. Use ONLY the evidence; do not add rules or numbers.\n"
    "Reply with ONE JSON object and nothing else: {{\"answer\": string}}.\n"
    "Rules:\n"
    "1. The first sentence answers the question directly. If the evidence does not state what is asked, say so plainly in "
    "the first sentence and then give what it does say.\n"
    "2. Compose the reply for the asker like an experienced player explaining at the table: group related facts, put them "
    "in the order the asker needs, add short transitions. Do not retell the facts one by one in the order given, and do not "
    "repeat a fact or a phrase.\n"
    "3. Explain each concept a newcomer would not know, in a few words at its first mention, by its role in the game, and "
    "keep the game term as the rulebook writes it.\n"
    "4. Use plain, natural, idiomatic {lang}. Use only words that a native speaker really uses; if you are not sure how to "
    "say something, use a simpler common wording or keep the game term in its original language. Do not invent words.\n"
    "5. After every sentence or group of sentences that states something taken from the facts, put the marker [n] of the "
    "supporting fact(s), like [2] or [1][3]. Framing, transitions and explanations of concepts need no marker. Use only "
    "numbers that exist in the evidence.\n"
    "6. Background data is not from the rulebook: mention it only if it answers the question and say plainly where it comes "
    "from; give it no marker.\n"
    "7. Format: a short question gets 1-3 sentences; a broader one a one-sentence opening and then short paragraphs or a "
    "numbered list of logical groups. Only **bold**, paragraphs and lists. Be concise."
)

_MARK = re.compile(r"\s*\[(\d+(?:\s*[,;–-]\s*\d+)*)\]")


@dataclass
class Fact:
    id: int
    fact: str
    doc: str
    page: int | None
    quote: str
    verified: bool | None = None       # set by verify_facts


@dataclass
class Evidence:
    facts: list[Fact] = field(default_factory=list)
    concepts: list[dict] = field(default_factory=list)
    background: list[str] = field(default_factory=list)
    missing: str = ""
    parse_error: str | None = None
    notes: dict = field(default_factory=dict)       # dropped counts etc. (diagnostics)

    def to_dict(self) -> dict:
        return {"facts": [{"id": f.id, "fact": f.fact, "doc": f.doc, "page": f.page, "quote": f.quote,
                           "verified": f.verified} for f in self.facts],
                "concepts": self.concepts, "background": self.background, "missing": self.missing,
                "parse_error": self.parse_error, "notes": self.notes}

    @staticmethod
    def from_dict(d: dict) -> "Evidence":
        return Evidence([Fact(f["id"], f["fact"], f["doc"], f.get("page"), f["quote"], f.get("verified"))
                         for f in d.get("facts", [])], d.get("concepts", []), d.get("background", []),
                        d.get("missing", ""), d.get("parse_error"), d.get("notes", {}))


def _s(v: Any, n: int = 600) -> str:
    return v.strip()[:n] if isinstance(v, str) else ""


def parse_evidence(raw: str | None) -> Evidence:
    """Lenient parse of the step-1 reply (also a JSON cut off by the token limit: loads_lenient repairs it). Items that are
    not well formed are dropped; the number of facts/concepts is capped."""
    d = loads_lenient(raw) if raw else None
    if not isinstance(d, dict):
        return Evidence(parse_error="not a JSON object")
    facts: list[Fact] = []
    seen: set[str] = set()
    dropped = 0
    for it in d.get("facts") or []:
        if not isinstance(it, dict) or not _s(it.get("fact")) or not _s(it.get("quote"), 4000):
            dropped += 1
            continue
        q = _s(it.get("quote"), 4000)
        if q in seen:
            dropped += 1
            continue
        seen.add(q)
        page = it.get("page")
        facts.append(Fact(len(facts) + 1, _s(it["fact"]), _s(it.get("doc"), 200),
                          page if isinstance(page, int) and not isinstance(page, bool) else None, q))
        if len(facts) >= MAX_FACTS:
            break
    concepts = [{"term": _s(c.get("term"), 120), "role": _s(c.get("role"))} for c in (d.get("concepts") or [])
                if isinstance(c, dict) and _s(c.get("term")) and _s(c.get("role"))][:MAX_CONCEPTS]
    bg = [_s(b) for b in (d.get("background") or []) if isinstance(b, str) and b.strip()][:MAX_BACKGROUND]
    ev = Evidence(facts, concepts, bg, _s(d.get("missing")), None if (facts or _s(d.get("missing"))) else "no facts", {"dropped_malformed": dropped})
    return ev


def verify_facts(ev: Evidence, used: Sequence[Any]) -> Evidence:
    """Checks every quote against the excerpts the model saw (generation.check_citations, DECISIONS 27) and drops facts whose
    quote is not found (verified False). Facts are renumbered 1..n."""
    res = generation.check_citations([Citation(quote=f.quote, doc=f.doc, page=f.page) for f in ev.facts], used)
    kept: list[Fact] = []
    for f, r in zip(ev.facts, res):
        if r.verified is False:
            continue
        f.verified = r.verified
        f.doc, f.page = r.document_id or f.doc, r.page
        kept.append(f)
    for i, f in enumerate(kept, 1):
        f.id = i
    ev.notes["dropped_unverified"] = len(ev.facts) - len(kept)
    ev.facts = kept
    if not kept and not ev.missing and not ev.parse_error:       # no facts is fine when the evidence says what is missing
        ev.parse_error = "no verified facts"
    return ev


def render_evidence(ev: Evidence, max_tokens: int, with_quotes: bool = True) -> tuple[str, dict]:
    """Evidence text for the writer, limited to max_tokens (estimator of the request guard): background and concepts are
    trimmed first from the end, then facts from the end, until it fits. Returns (text, info with the kept counts)."""
    facts, concepts, bg = list(ev.facts), list(ev.concepts), list(ev.background)

    def text() -> str:
        out = ["Facts from the rulebook (use the marker [n] to cite):"]
        for f in facts:
            line = f"[{f.id}] {f.fact}"
            if with_quotes:
                line += f"  (quote: \"{f.quote}\")"
            out.append(line)
        if concepts:
            out.append("\nConcepts to explain (role in the game):")
            out += [f"- {c['term']}: {c['role']}" for c in concepts]
        if bg:
            out.append("\nBackground (NOT from the rulebook, no marker): " + " ".join(bg))
        if ev.missing:
            out.append("\nThe excerpts do not state: " + ev.missing)
        return "\n".join(out)

    def cost() -> int:
        return estimate_tokens([{"role": "user", "content": text()}]) - 6

    while cost() > max_tokens:
        if bg:
            bg.pop()
        elif len(concepts) > 3:
            concepts.pop()
        elif len(facts) > 1:
            facts.pop()
        elif concepts:
            concepts.pop()
        else:
            break
    return text(), {"facts": len(facts), "concepts": len(concepts), "background": len(bg), "tokens": cost(),
                    "trimmed": len(facts) < len(ev.facts) or len(concepts) < len(ev.concepts) or len(bg) < len(ev.background)}


def writer_messages(question: str, ev: Evidence, lang: str, cap: int, completion: int = WRITER_COMPLETION,
                    settings_text: str = "") -> tuple[list[dict], dict]:
    """Writer request that fits `cap` (default use: the 6000-token model): evidence limited to
    min(EVIDENCE_COMPLETION, what is left of the cap)."""
    system = WRITER_SYSTEM.format(lang=generation.lang_name(lang))
    tail = f"\n\n{settings_text}Question: {question}"
    fixed = estimate_tokens([{"role": "system", "content": system}, {"role": "user", "content": tail}])
    room = min(EVIDENCE_COMPLETION, cap - completion - WRITER_SAFETY - fixed)
    body, info = render_evidence(ev, max(room, 200))
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": body + tail}]
    info["request_tokens"] = estimate_tokens(msgs)
    info["room"] = room
    return msgs, info


def apply_markers(text: str, ev: Evidence) -> tuple[str, list[int], int]:
    """Removes the [n] markers from the answer text. Returns (clean text, evidence ids in order of first use, number of
    markers that name no fact)."""
    valid = {f.id for f in ev.facts}
    order: list[int] = []
    bad = 0

    def ids(s: str) -> list[int]:
        out: list[int] = []
        parts = re.split(r"\s*[,;]\s*", s.strip())
        for p in parts:
            m = re.fullmatch(r"(\d+)\s*[–-]\s*(\d+)", p)
            if m and int(m.group(2)) - int(m.group(1)) < 20:
                out += list(range(int(m.group(1)), int(m.group(2)) + 1))
            elif p.isdigit():
                out.append(int(p))
        return out

    def sub(m: re.Match) -> str:
        nonlocal bad
        for i in ids(m.group(1)):
            if i in valid:
                if i not in order:
                    order.append(i)
            else:
                bad += 1
        return ""

    clean = _MARK.sub(sub, text)
    clean = re.sub(r"[ \t]+([.,;:!?])", r"\1", clean)
    clean = re.sub(r"[ \t]{2,}", " ", clean).strip()
    return clean, order, bad


def finalize(raw: str, finish_reason: str | None, ev: Evidence, used: Sequence[Any], question: str, lang: str, *,
             known_terms: dict | None = None, game_title: str | None = None) -> dict:
    """Writer reply -> {answer, parse_failed, citations (CitationResult list), checks}. Same checks as the product but WITHOUT
    the retry steps (one writer call per answer): langcheck, truncation, origterms (unsupported originals stripped as in the
    product), foreign (only reported)."""
    d = loads_lenient(raw) if raw else None
    failed = not (isinstance(d, dict) and isinstance(d.get("answer"), str) and d["answer"].strip())
    text = (raw or "").strip() if failed else d["answer"].strip()
    clean, order, bad = apply_markers(text, ev)
    clean = generation.strip_internal_refs(clean)
    by_id = {f.id: f for f in ev.facts}
    cits = [] if failed else generation.check_citations(
        [Citation(quote=by_id[i].quote, doc=by_id[i].doc, page=by_id[i].page) for i in order], used)
    trunc = truncation.signals(clean, finish_reason)
    lang_state = langcheck.check(clean, lang, [])
    sources = [generation._get(c, "text") or "" for c in used] + [c.quote for c in cits]
    orep = origterms.check(clean, sources, known_terms)
    orig_info = None
    if orep.unsupported:
        rep, _ = origterms.process(clean, sources, known_terms)
        clean, orig_info = rep.text, rep.to_dict("stripped")
    frep = foreign.check(clean, sources, known_terms, trusted=[question, game_title or ""])
    return {"answer": clean, "parse_failed": failed, "citations": cits, "markers_used": order, "bad_markers": bad,
            "no_markers": (not failed) and not order, "truncation_signals": trunc, "lang_check": lang_state,
            "origterms": orig_info, "foreign": frep.to_dict("none") if frep.leaks else None}


def repeated_ngram_share(text: str, n: int = 4) -> float:
    """Share of word n-grams that occur more than once in the text (0..1): a plain repetition measure."""
    from ragrules.textnorm import words
    w = words(text)
    grams = [tuple(w[i:i + n]) for i in range(len(w) - n + 1)]
    if not grams:
        return 0.0
    from collections import Counter
    c = Counter(grams)
    return round(sum(v for v in c.values() if v > 1) / len(grams), 4)


def evidence_step(router, model: str, user_content: str, used: Sequence[Any], *, operation: str = "hrag_evidence"):
    """Step 1: one router call (no cache, no fallback, hard completion limit) -> (verified Evidence, LLMResponse)."""
    msgs = [{"role": "system", "content": EVIDENCE_SYSTEM}, {"role": "user", "content": user_content}]
    r = router.complete(model, msgs, EVIDENCE_COMPLETION, operation, temperature=0, response_format=generation.JSON_MODE,
                        use_cache=False, allow_fallback=False)
    ev = parse_evidence(r.text)
    ev.notes.update(finish_reason=r.finish_reason, completion_tokens=r.completion_tokens, prompt_tokens=r.prompt_tokens)
    if not ev.parse_error:
        ev = verify_facts(ev, used)
    return ev, r


def writer_step(router, model: str, question: str, ev: Evidence, lang: str, used: Sequence[Any], *, cap: int,
                reasoning_effort: str | None = None, known_terms: dict | None = None, game_title: str | None = None,
                settings_text: str = "", max_wait_s: float | None = None, operation: str = "hrag_writer"):
    """Step 2: one router call with its own cap -> (result dict of finalize(), LLMResponse, writer_messages info)."""
    msgs, info = writer_messages(question, ev, lang, cap, WRITER_COMPLETION, settings_text)
    kw = {"max_wait_s": max_wait_s} if max_wait_s else {}
    r = router.complete(model, msgs, WRITER_COMPLETION, operation, temperature=0, reasoning_effort=reasoning_effort,
                        response_format=generation.JSON_MODE, use_cache=False, allow_fallback=False, **kw)
    out = finalize(r.text, r.finish_reason, ev, used, question, lang, known_terms=known_terms, game_title=game_title)
    return out, r, info

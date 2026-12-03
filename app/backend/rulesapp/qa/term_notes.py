"""Term notes (experiments/term_notes.yaml): the answer text carries only translated game terms; for each translated
term the UI shows a small (i) mark with a note: the term as the rules write it, the rules' own sentence that uses it
(page + link) and, when the term is a key concept of the game model, its role in play.

No LLM and no generated definitions (the reason earlier glossaries failed, DECISIONS 30/32): the terms are the ones the
generator itself listed as translated (`terms`), the sentence is picked by code from the answer's context passages, the
role text is the already verified game-model concept."""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Sequence

MAX_NOTES = 6
MAX_SENTENCE = 300
MIN_OTHER_WORDS = 3      # fewer plain words besides the term: a heading / label, not a sentence
MAX_LEAD_WORDS = 5       # the term must stand among the first words of a sentence shown for it
_WORD = re.compile(r"\w+(?:['’ʼ-]\w+)*", re.UNICODE)


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").lower().replace("’", "'").replace("ʼ", "'")


def _get(o: Any, k: str, default=None):
    return o.get(k, default) if isinstance(o, dict) else getattr(o, k, default)


def same_root(word: str, term_word: str) -> bool:
    """`word` (from the text) is an inflected form of `term_word` (from the translation): злодій / злодія,
    kiosk / kiosks. The text word starts with the term word minus its ending (1 letter, 2 from 6 letters on, never
    shorter than 3) and is at most 3 letters longer; words of <= 3 letters must be equal. Thief / this is not a match
    (the first, looser rule - common prefix >= 60% - matched it in the hand check)."""
    a, b = _norm(word), _norm(term_word)
    if a == b:
        return True
    if min(len(a), len(b)) <= 3:
        return False
    stem = b[:max(3, len(b) - (2 if len(b) >= 6 else 1))]
    return a.startswith(stem) and len(a) <= len(b) + 3


def find_anchor(text: str, phrase: str, taken: list[tuple[int, int]] = ()) -> tuple[int, int] | None:
    """First occurrence of `phrase` in `text` word by word (inflection allowed), not overlapping `taken`."""
    pw = _WORD.findall(phrase or "")
    if not pw:
        return None
    toks = [(m.start(), m.end(), m.group(0)) for m in _WORD.finditer(text or "")]
    for i in range(len(toks) - len(pw) + 1):
        if all(same_root(toks[i + k][2], pw[k]) for k in range(len(pw))):
            a, b = toks[i][0], toks[i + len(pw) - 1][1]
            if not any(a < y and x < b for x, y in taken):
                return a, b
    return None


def stem(word: str) -> str:
    """The word without its ending, as in `same_root` (1 letter, 2 from 6 letters on, never shorter than 3)."""
    w = _norm(word)
    return w if len(w) <= 3 else w[:max(3, len(w) - (2 if len(w) >= 6 else 1))]


def _term_re(original: str) -> re.Pattern:
    """The term in any inflected form: the generator may copy the original in the case the excerpt uses ("маніяком"
    for the role "Маніяк"), so every word is matched as stem + up to 3 letters (short words exactly)."""
    words = _WORD.findall(_norm(original))
    parts = [re.escape(w) if len(w) <= 3 else re.escape(stem(w)) + r"\w{0,3}" for w in words]
    return re.compile(r"(?<!\w)" + r"\W+".join(parts) + r"(?!\w)") if parts else re.compile(r"(?!x)x")


def is_prose(s: str, original: str = "") -> bool:
    """A real sentence, not a heading, a label or the text layer of a picture ("1 шт. ee Ways ШЕРИФ лікар ЖУРНАЛІСТ
    1 шт."): >= MIN_OTHER_WORDS lowercase words of >= 3 letters besides the term, and < 25% of the words are numbers or
    ALL CAPS."""
    words = _WORD.findall(s)
    if not words:
        return False
    term = {_norm(w) for w in _WORD.findall(original)}
    plain = [w for w in words if len(w) >= 3 and w.isalpha() and w.islower() and _norm(w) not in term]
    odd = [w for w in words if any(ch.isdigit() for ch in w) or (len(w) > 1 and w.isupper())]
    return len(plain) >= MIN_OTHER_WORDS and len(odd) < 0.25 * len(words)


def _is_label(s: str, rx: re.Pattern) -> bool:
    """The sentence is only the term (a dictionary-style heading "Лікар." / "Doctor:" before its description), maybe
    after an ALL-CAPS section title glued to it by the text layer ("ОПИС РОЛЕЙ Дон мафії.")."""
    rest = re.compile(rx.pattern, re.IGNORECASE).sub(" ", unicodedata.normalize("NFKC", s))
    return rest != unicodedata.normalize("NFKC", s) and all(w.isupper() or w.isdigit() for w in _WORD.findall(rest))


def _description(after: Sequence[str], rx: re.Pattern, original: str) -> str | None:
    """The description after a heading: the next sentence, or the next two when the first is short ("Дон мафії.
    Головний у команді. Прокидається двічі ..."); None if it repeats the term (a setup step, not a description)."""
    text = ""
    for s in after:
        if rx.search(_norm(s)):
            return None
        text = (text + " " + s.strip()).strip()
        if is_prose(text, original):
            return text
    return None


def pick_sentence(original: str, chunks: Sequence[Any], cited: set[str], more: Sequence[Any] = ()) -> dict | None:
    """The rules sentence shown for a term. Candidates come from the answer's context passages (cited first) and then
    from `more` (other passages of the game's rules that contain the term). Order: a definition - the term as a
    heading followed by its description ("Лікар. Намагається врятувати ...") - then a prose sentence where the term
    stands nearest to the start (a sentence ABOUT the term), then the shorter one. Headings alone, labels and picture
    text (not `is_prose`) are never shown: no sentence is better than noise."""
    from ragrules.chunking.sentences import split_sentences
    from ragrules.textnorm import prenormalize
    rx = _term_re(original)
    seen = set()
    pool = []
    for src, group in enumerate((sorted(chunks, key=lambda c: _get(c, "id") not in cited), more)):
        for c in group:
            if _get(c, "id") in seen:
                continue
            seen.add(_get(c, "id"))
            pool.append((0 if _get(c, "id") in cited else 1 + src, c))
    best, key = None, None
    for order, (srank, c) in enumerate(pool):
        sents = split_sentences(prenormalize(_get(c, "text") or ""))
        for i, s in enumerate(sents):
            m = rx.search(_norm(s))
            if not m:
                continue
            # heading + description; a description refers to the term without repeating it, a setup step repeats it
            # ("Bonus cards. Shuffle the bonus cards into a deck") and is then judged as a sentence of its own
            desc = _description(sents[i + 1:i + 3], rx, original) if _is_label(s, rx) else None
            if desc:
                head = s[m.start():].strip()                     # without a glued section title ("ОПИС РОЛЕЙ")
                text, kind, at = head + " " + desc, 0, (0, m.end() - m.start())
            elif is_prose(s, original) and len(_WORD.findall(s[:m.start()])) <= MAX_LEAD_WORDS:
                # a sentence ABOUT the term: it stands near the start. A passing mention later in a sentence about
                # something else (the Doctor's description naming the maniac) would mislead, so it is never shown
                text, kind, at = s.strip(), 1, (m.start(), m.end())
            else:
                continue
            k = (kind, srank, len(_WORD.findall(s[:m.start()])), len(text), order)
            if key is None or k < key:
                pages = list(_get(c, "pages") or [])
                best, key = {"sentence": _clip(text, *at), "form": s[m.start():m.end()].strip() if kind == 0 else None, "document_id": _get(c, "document_id"),
                             "page": min(pages) if pages else None, "chunk_id": _get(c, "id")}, k
    return best


def _clip(s: str, a: int, b: int) -> str:
    if len(s) <= MAX_SENTENCE:
        return s
    lo = max(0, (a + b) // 2 - MAX_SENTENCE // 2)
    hi = min(len(s), lo + MAX_SENTENCE)
    lo = max(0, hi - MAX_SENTENCE)
    return ("…" if lo else "") + s[lo:hi].strip() + ("…" if hi < len(s) else "")


def concept_role(original: str, translation: str, concepts: Sequence[dict] | None) -> str | None:
    """role_in_play of the game-model key concept named like the term (either language)."""
    names = {_norm(original), _norm(translation)}
    for k in concepts or []:
        cand = {_norm(_get(k, "name_as_in_rules") or ""), _norm(_get(k, "plain_ukrainian_name") or "")} - {""}
        if names & cand or any(find_anchor(c, n) and len(_WORD.findall(c)) == len(_WORD.findall(n))
                               for c in cand for n in names if n):
            role = (_get(k, "role_in_play") or "").strip()
            return role or None
    return None


CYR_RE = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]")
_ITEM = re.compile(r"^\s*(?:[-*•]|\d{1,3}[.)])\s+(?:\*\*)?([^\n(—–:*]{1,60})", re.M)


def list_heads(text: str) -> list[str]:
    """The names list items of the answer start with ("- **Мафія** — ...", "1. Лікар (...)"): the answer explains these
    terms itself, so they get no (i) anywhere in it."""
    return [m.group(1).strip(" -") for m in _ITEM.finditer(text or "")]


def _starts_with(head: str, name: str) -> bool:
    at = find_anchor(head, name)
    return at is not None and at[0] == 0


def _same_name(a: str, b: str) -> bool:
    """The whole name, inflection aside ("Мафія" is not "Дон мафії")."""
    wa, wb = _WORD.findall(a), _WORD.findall(b)
    return bool(wa) and len(wa) == len(wb) and all(same_root(x, y) for x, y in zip(wa, wb))


def _said(note: str, text: str, share: float = 0.6) -> bool:
    """Most words of the note's text are already in the answer (the answer explains the term itself)."""
    nw = {_norm(w) for w in _WORD.findall(note) if len(w) > 3}
    tw = {_norm(w) for w in _WORD.findall(text)}
    return bool(nw) and len(nw & tw) >= share * len(nw)


def glossary(chunks: Sequence[Any], max_words: int = 3) -> list[dict]:
    """Dictionary-style entries the rulebook itself contains: a short heading sentence ("Лікар.", "Мафія.", "ОПИС РОЛЕЙ
    Дон мафії.") followed by a description that does not repeat it. Found by code in any rulebook - no word lists, no
    generated text; the description is shown verbatim. One entry per term (the first in document order)."""
    from ragrules.chunking.sentences import split_sentences
    from ragrules.textnorm import prenormalize
    out, seen = [], set()
    per_chunk = [split_sentences(prenormalize(_get(c, "text") or "")) for c in chunks]
    all_sents = [_norm(x) for ss in per_chunk for x in ss]
    for c, sents in zip(chunks, per_chunk):
        used_as_desc = -1                                 # index of the last sentence consumed as a description
        for i, sent in enumerate(sents[:-1]):
            if i <= used_as_desc:
                continue
            words = _WORD.findall(sent)
            while len(words) > 1 and words[0].isupper() and not all(w.isupper() for w in words):
                words = words[1:]                         # a glued ALL-CAPS section title before the term
            if not words or len(words) > max_words or not words[0][:1].isupper() or all(w.isupper() for w in words):
                continue
            rest = sent[sent.find(words[0]):].strip()     # the heading itself must end with "." or ":"
            if any(ch.isdigit() for w in words for ch in w) or not rest.endswith((".", ":")):
                continue
            term = " ".join(words)
            rx = _term_re(term)
            desc = _description(sents[i + 1:i + 3], rx, term)
            if not desc or _norm(term) in seen:
                continue
            # a real term recurs in the rules; a short sentence that only looks like a heading ("Довідка.", "Настає
            # ніч.") does not
            if sum(1 for x in all_sents if rx.search(x)) < MIN_TERM_MENTIONS + 1:
                continue
            used_as_desc = i + (2 if desc.count(". ") or len(sents) > i + 2 and sents[i + 2].strip() in desc else 1)
            seen.add(_norm(term))
            pages = list(_get(c, "pages") or [])
            out.append({"term": term, "sentence": _clip(term + ". " + desc, 0, len(term)), "document_id": _get(c, "document_id"),
                        "page": min(pages) if pages else None, "chunk_id": _get(c, "id")})
    # a real dictionary is a run of entries (the roles of Mafia: 8); a single match is a heading-like sentence of the text
    # ("And then. A flash and a bang!" in The Witcher)
    return out if len(out) >= MIN_ENTRIES else []


MAX_GENERAL = 8          # all marks per answer (translated terms first)
MIN_TERM_MENTIONS = 2    # a glossary term occurs in at least this many other sentences of the rules
MIN_ENTRIES = 3          # fewer dictionary entries in a rulebook: no glossary (single matches are noise)


def build(text: str, terms: Sequence[dict], chunks: Sequence[Any], cited_chunk_ids: set[str],
          concepts: Sequence[dict] | None = None, more: Callable[[str], Sequence[Any]] | None = None,
          entries: Sequence[dict] = (), lang: str = "uk") -> list[dict]:
    """Notes in the order of the anchors in the text: (1) terms the answer translated (`terms`, the generator's list);
    (2) game terms the answer uses in the rules' own language or in the game model's Ukrainian naming - key concepts
    of the game model and the rulebook's dictionary entries (`glossary`). Only the first occurrence of a term is marked,
    at most MAX_GENERAL marks. A term not found in the text gets no note (start/end place the mark)."""
    notes, taken, done = [], [], set()
    for t in list(terms)[:MAX_NOTES]:
        o, tr = (_get(t, "original") or "").strip(), (_get(t, "translation") or "").strip()
        if not o or not tr:
            continue
        at = find_anchor(text, tr, taken)
        if at is None:
            continue
        taken.append(at)
        src = pick_sentence(o, chunks, cited_chunk_ids, more(o) if more else ()) or {}
        done |= {_norm(src.get("form") or o), _norm(tr)}
        notes.append({"original": src.get("form") or o, "translation": tr, "start": at[0], "end": at[1],
                      "sentence": src.get("sentence"), "document_id": src.get("document_id"), "page": src.get("page"),
                      "chunk_id": src.get("chunk_id"), "role": concept_role(o, tr, concepts) if lang == "uk" else None})
    heads = list_heads(text)
    cands = []                                           # (name in the text, name in the rules, entry, concept)
    for e in entries:                                    # the rulebook's own definitions first (verbatim, specific)
        cands.append((e["term"], e["term"], e, None))
    for k in concepts or []:
        rules_name = (_get(k, "name_as_in_rules") or "").strip()
        # the plain Ukrainian name ("Ролі", "Ніч") is an everyday word when the rules are Ukrainian too: it is used only
        # when the rules name is in another script (English rules, Ukrainian answer)
        other_script = lang == "uk" and not CYR_RE.search(rules_name)
        names = [rules_name] + ([(_get(k, "plain_ukrainian_name") or "").strip()] if other_script else [])
        for nm in names:
            if nm:
                cands.append((nm, rules_name, None, k))
    for nm, rules_name, entry, concept in cands:
        if len(notes) >= MAX_GENERAL or _norm(nm) in done or _norm(rules_name) in done:
            continue
        if any(_starts_with(h, nm) or _starts_with(h, rules_name) for h in heads):
            done |= {_norm(nm), _norm(rules_name)}
            continue                                     # the answer explains it in its own list item
        at = find_anchor(text, nm, taken)
        if at is None:
            continue
        if "(" in text[at[0]:at[1]] and text[at[1]:at[1] + 1] == ")":
            at = (at[0], at[1] + 1)                      # "команду (мафію)": the mark after the closing parenthesis
        taken.append(at)
        done |= {_norm(nm), _norm(rules_name)}
        if entry is None:
            entry = next((e for e in entries if _same_name(e["term"], rules_name) or _same_name(e["term"], nm)), None)
        src = entry or pick_sentence(rules_name, chunks, cited_chunk_ids, more(rules_name) if more else ()) or {}
        role = None
        if concept is not None and lang == "uk":
            role = (_get(concept, "role_in_play") or "").strip() or None
        elif concept is None and lang == "uk":
            role = concept_role(rules_name, nm, concepts)
        if role and _said(role, text):
            role = None                                  # the answer already says it (a list of concepts): no repeat
        if src.get("sentence") and _said(src["sentence"], text):
            src = {}
        if not src.get("sentence") and not role:
            taken.pop()
            continue                                     # nothing to explain: no mark
        notes.append({"original": rules_name, "translation": text[at[0]:at[1]], "start": at[0], "end": at[1],
                      "sentence": src.get("sentence"), "document_id": src.get("document_id"), "page": src.get("page"),
                      "chunk_id": src.get("chunk_id"), "role": role})
    return sorted(notes, key=lambda n: n["start"])

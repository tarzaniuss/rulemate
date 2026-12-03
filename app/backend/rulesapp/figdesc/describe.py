"""Figure descriptions: prompt, model call (vision, through the router), JSON parse, number check, chunk text.
See experiments/figure_descriptions.yaml. No DB here."""
from __future__ import annotations

import base64
import re

from ragrules.eval.citation_parse import loads_lenient

from ..qa import quote_translation as qt

PROMPT_VERSION = "figdesc-v1b"
MAX_COMPLETION = 700
LABEL = "[Description of the figure on page {page} - not a verbatim quote of the rulebook]"
MIN_WORDS, MAX_WORDS = 10, 120

SYSTEM = (
    "You help index a board game rulebook. You get ONE cropped figure region of a rulebook page (an image) and the text "
    "of the page around it. Decide whether the figure shows a game rule, procedure, setup layout, action card, "
    "component state or example that matters for answering rule questions, and describe it.\n"
    "Rules:\n"
    "1. Describe in English, plainly, WHAT RULE OR PROCEDURE the figure shows (what a player does, in what order, under which "
    "conditions, with which limits).\n"
    "2. Name states, sides and variants explicitly when they are visible (for example an action card with a numeral I and a "
    "numeral II: say 'side I' and 'side II' and what each allows).\n"
    "3. Explain an icon only if its label or the nearby text makes its meaning clear; otherwise write 'an icon' and put "
    "the doubt into \"uncertain\". Never guess a meaning.\n"
    "4. Use only what you see in the figure and what the given text says. Do not invent numbers, names or rules. If something is "
    "unclear, write 'unclear'.\n"
    "5. relevant=true ONLY if the figure carries rule information that a player's question could depend on and that the "
    "surrounding text may not state in words: limits, steps, conditions, sides or variants, states, counts, placements, "
    "costs, an example of play. relevant=false for decoration, plain component showcases (just naming what cards or "
    "tokens look like), photos without rule content, logos, page furniture, and figures that only repeat the surrounding "
    "text.\n"
    '6. Reply with JSON only: {"relevant": boolean, "description": string (10-120 words, English), "uncertain": [string]}.'
)


def build_messages(png: bytes, region, page_text_hint: str = "") -> list[dict]:
    ctx = f"Nearest heading: {region.title or '(none)'}\nText around the figure:\n{region.context or '(none)'}"
    url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": [{"type": "text", "text": ctx},
                                         {"type": "image_url", "image_url": {"url": url}}]}]


def parse_reply(raw: str | None) -> dict | None:
    try:
        d = loads_lenient(raw)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(d, dict) or "relevant" not in d:
        return None
    unc = d.get("uncertain") or []
    return {"relevant": bool(d.get("relevant")), "description": str(d.get("description") or "").strip(),
            "uncertain": [str(x) for x in unc] if isinstance(unc, list) else [str(unc)]}


_ROMAN = re.compile(r"\b(?i:side|card|level|type|variant|step)\s+(I{1,3}|IV|V)\b")


def numbers_in(text: str) -> set[str]:
    out = set(qt.numbers(text or "", False))
    out |= {"R" + m.group(1) for m in _ROMAN.finditer(text or "")}
    return out


def check_numbers(description: str, page_text: str, context: str = "") -> list[str]:
    """Numbers (digits, spelled numbers up to ten, roman numerals after side/card/level...) of the description that are
    neither in the page text layer nor in the context text: a visible count the text layer does not carry."""
    have = numbers_in(page_text) | numbers_in(context)
    have |= {"R" + m.group(1) for m in re.finditer(r"\b(I{1,3}|IV|V)\b", page_text or "")}
    return sorted(numbers_in(description) - have)


def check_description(d: dict, page_text: str, context: str = "") -> dict:
    """Adds flags: unverified_numbers, n_words, language_ok, ok (kept for the index)."""
    desc = d.get("description", "")
    nw = len(desc.split())
    bad = check_numbers(desc, page_text, context)
    non_ascii = sum(1 for ch in desc if ord(ch) > 127 and ch not in "–—’‘“”…×·°")
    lang_ok = non_ascii <= max(2, len(desc) * 0.03)
    return {**d, "unverified_numbers": bad, "n_words": nw, "language_ok": lang_ok,
            "number_check": not bad,
            "keep": bool(d.get("relevant")) and MIN_WORDS <= nw <= MAX_WORDS and lang_ok}


def chunk_text(page: int, description: str) -> str:
    return LABEL.format(page=page) + "\n" + description.strip()

"""Smoke test of follow-up rewriting (SPEC 6.2a) on 6 invented dialogues (Catan / Dominion, uk + en).
Real service-model calls: 6 x <=0.7k tokens. Not the gold set (annotations/followups) - never tune against that.

  python scripts/system_followup_smoke.py            # needs keys in .env
Checks per case: rewritten != followup, contains all `must` substrings (case-insensitive), language matches.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))

CASES = [
    ("Catan", "uk", "Мені випало 7, а в мене 11 карт. Скільки скидати?", "Півкарт, округлено вниз: 5.",
     "а якщо в мене 8?", ["8", "7"]),
    ("Catan", "en", "How many resources can I take from a 2:1 harbor?", "You trade 2 of one resource for 1 of any.",
     "and a generic harbor?", ["harbor", "3"]),
    ("Dominion", "uk", "Скільки дій я можу зіграти за хід?", "Одну, якщо картки не дають додаткових дій.",
     "а що з купівлями?", ["купів"]),
    ("Dominion", "en", "When does the game end?", "When the Province pile is empty or any three Supply piles are empty.",
     "what if it is a two-player game?", ["two", "end"]),
    ("Catan", "uk", "Скільки очок перемоги дає найдовша дорога?", "Два очки, потрібно мінімум 5 доріг.",
     "А найбільше військо?", ["військ", "очк"]),
    ("Dominion", "en", "Can I play Militia on my turn?", "Yes, it is an Action card with an Attack effect.",
     "Is it blocked by a Moat?", ["Militia", "Moat"]),
]


def lang_ok(text: str, lang: str) -> bool:
    cyr = any("а" <= ch.lower() <= "я" or ch in "іїєґ" for ch in text)
    return cyr == (lang == "uk")


def main() -> int:
    from rulesapp.deps import make_router
    from rulesapp.qa.service import rewrite_question
    router = make_router()
    ok_all = 0
    for game, lang, q, a, fu, must in CASES:
        out = rewrite_question(router, fu, [(q, a)])
        checks = {"changed": out.strip() != fu.strip(), "terms": all(t.lower() in out.lower() for t in must),
                  "lang": lang_ok(out, lang)}
        ok = all(checks.values())
        ok_all += ok
        print(f"[{'OK' if ok else 'FAIL'}] {game}/{lang}: {fu!r} -> {out!r} {checks}")
    print(f"{ok_all}/{len(CASES)} passed")
    return 0 if ok_all == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())

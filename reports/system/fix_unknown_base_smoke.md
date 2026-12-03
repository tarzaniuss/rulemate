# Fix: game created from an `unknown` document has no base (smoke, 2026-10-10)

Game 6 (The Witcher: Old World): its only document was `kind=unknown`, `role=unknown`, so scope was empty.
Fix: `create_game` makes the source document the base when no base is found; `scope_for` falls back to the first
usable document if no base exists; `python -m rulesapp.fix_roles` (idempotent) repaired existing games.

- fix_roles run 1: `game 6 (the-witcher-old-world): document the-witcher-old-world -> role base`; run 2: `nothing to change`.
- GET /api/games/6: `documents.base` = [the-witcher-old-world] (kind stays `unknown`), `documents.unknown` = [].
- POST /api/games/6/ask "Яка мета гри?" (document_ids=[]): answer with 1 verified citation (p. 9), mode=general,
  gemini-3.5-flash-lite, prompt 2747 + completion 141 tokens.
- GET /api/games/6/content/overview: status=ready, 5 paragraphs with sources (pp. 9, 30, 12, 7, 29), openai/gpt-oss-120b via groq.
  (Overview may have been served from the generated-content cache; no "not indexed" error.)
- Tests: `pytest app/backend/tests -q -m "not slow"` -> 147 passed.

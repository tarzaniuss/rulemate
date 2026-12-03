# Web fallback in the backend - real smoke (switch ON only in the test process)

Run: TestClient over the real `create_app()`, dev DB (migration 0003 applied), `RULESAPP_LLM=real` (system router, Gemini `gemini-3.5-flash-lite`, no cerebras), real Tavily + BGG API + bge-reranker. Switch turned on only by process environment variables (`WEB_FALLBACK_ENABLED=1`, `WEB_FALLBACK_MONTHLY_CREDITS=15` as a smoke guard); `.env` untouched. Script: not in the repo (scratchpad); endpoint `POST /api/games/{id}/ask-web`, mode `button`. Credits counted by the app's own DB counter `web_credits` (not cross-checked with the Tavily dashboard).

| # | game / question | HTTP | credits | wall time | LLM tokens (prompt+completion, all calls) | sources (kind, verified) |
|---|---|---|---|---|---|---|
| 1 | Carcassonne (EN): pig token and farmers | 200 | 2 | 25.8 s | 1974 + 141 | web modernjive.com, verified |
| 2 | Scythe (UK): can mechs enter the Factory | 200 | 4 (retry on a weak first attempt) | 16.4 s | 3885 + 365 | bgg boardgamegeek.com (thread "Can mechs move onto the Factory space?"), verified |
| 3 | = question 1 again | 200, `cached=true` | 0 | 0.007 s | 0 | same as 1 |

Total spent by the smoke: **6 credits** (budget 15). Month counter after the run: 6. Answers were in the question language (EN / UK), `label="unofficial"`, `notice` made by code, `weak=false` for all three, `fallback_used=false`.

Not checked (honest limits): I did not verify through `/ask` that the rulebook PDF is really silent on question 1 (the pig belongs to an expansion, so it probably is); the factual correctness of the two answers was not checked against a rulebook by me. Answer 1 says it comes from "Modern Jive and Carcassonne Wiki" but only the first source has a verified link (the model named a second source in prose; the code-made source list contains only what was found in the excerpts). Question 1 (25.8 s) includes the one-off loading of the reranker; question 2 (16.4 s) includes the BGG API throttle (5 s per thread) and a retry.

Dev DB side effects: 3 conversations/messages from this smoke (games 4 and 10), table additions from migration 0003.

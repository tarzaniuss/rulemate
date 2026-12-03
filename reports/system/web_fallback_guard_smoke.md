# Web fallback relevance guard - real smoke

Run: TestClient over `create_app()`, dev DB, `RULESAPP_LLM=real` (Gemini `gemini-3.5-flash-lite`, role service), real Tavily; switch on only via process env (`WEB_FALLBACK_ENABLED=1`, monthly cap raised for the smoke); `.env` untouched. Credits by the app's own DB counter (10 -> 14).

| # | game / question | result | credits | time |
|---|---|---|---|---|
| 1 | Carcassonne: "Хто виграв Світову серію 2020?" | `refusal=true`, `reason=off_topic`, no sources | 0 | 4.2 s |
| 2 | Carcassonne: "Чи можна поставити абата в саду в Carcassonne?" | answered, 2 sources (casualmeeple.wordpress.com, carcassonne.fandom.com; `source_type=other`), both `quote_found=true` | 2 | 26.5 s |
| 3 | Catan: "Як підготувати Catan до гри вшістьох?" | answered, 1 source catan.com (`source_type=publisher`), `quote_found=true` | 2 | 7.5 s |

The filter did not reject either legitimate question. Total spent: 4 credits.
Note: before this change question 1 had been answered (about the Carcassonne world championship) and cached; the filter now runs BEFORE the cache lookup so such an old cached answer is no longer returned. The `answers_question=false -> not_found` branch was checked only with mocked model output (tests), not in the real run (no real question triggered it). Only 3 questions: no estimate of the filter's false-reject rate.

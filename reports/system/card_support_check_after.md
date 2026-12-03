# Card support check (card_support_check_after)

No LLM. Score = cosine(bge-m3) between a sentence and the citations of its own section/item (quote_translation, else quote); threshold 0.6 (`cite_align.SUPPORT_THRESHOLD`, the chat's weak_support). Rows: latest stored `uk` row per game and kind (3 rows).

## Summary

- sentences judged: 22; below threshold: 0 (0.0%); unchecked (no verified quote / too short): 0
- sentence score quantiles (all judged): p5=0.706, p10=0.712, p25=0.767, p50=0.856, p75=0.884, p90=0.899
- share of sentences below the threshold per card: p10=0.0%, p25=0.0%, p50=0.0%, p75=0.0%, p90=0.0%, max=0.0%
- sensitivity (share of judged sentences below): 0.45: 0.0%, 0.5: 0.0%, 0.55: 0.0%, 0.6: 0.0%, 0.65: 0.0%, 0.7: 4.5%

## Per row

| row | prompt | model | sentences | judged | below | share below | before share | unchecked |
|---|---|---|--:|--:|--:|--:|--:|--:|
| ark-nova:overview | app-overview-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 35.7% (5/14) | 0 |
| catan:overview | app-overview-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 33.3% (3/9) | 0 |
| wingspan:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 10 | 10 | 0 | 0.0% | 0.0% (0/10) | 0 |

## Worst sentences (up to 10 per row, lowest support first)


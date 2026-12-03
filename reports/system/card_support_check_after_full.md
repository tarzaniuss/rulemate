# Card support check (card_support_check_after_full)

No LLM. Score = cosine(bge-m3) between a sentence and the citations of its own section/item (quote_translation, else quote); threshold 0.6 (`cite_align.SUPPORT_THRESHOLD`, the chat's weak_support). Rows: latest stored `uk` row per game and kind (24 rows).

## Summary

- sentences judged: 215; below threshold: 0 (0.0%); unchecked (no verified quote / too short): 6
- sentence score quantiles (all judged): p5=0.658, p10=0.694, p25=0.746, p50=0.812, p75=0.896, p90=0.931
- share of sentences below the threshold per card: p10=0.0%, p25=0.0%, p50=0.0%, p75=0.0%, p90=0.0%, max=0.0%
- sensitivity (share of judged sentences below): 0.45: 0.0%, 0.5: 0.0%, 0.55: 0.0%, 0.6: 0.0%, 0.65: 4.2%, 0.7: 12.6%

## Per row

| row | prompt | model | sentences | judged | below | share below | before share | unchecked |
|---|---|---|--:|--:|--:|--:|--:|--:|
| ark-nova:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 10 | 10 | 0 | 0.0% | 0.0% (0/11) | 0 |
| ark-nova:overview | app-overview-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 0.0% (0/6) | 0 |
| carcassonne:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 7 | 7 | 0 | 0.0% | 0.0% (0/7) | 0 |
| carcassonne:overview | app-overview-v8 | gemini-3.5-flash-lite | 5 | 5 | 0 | 0.0% | 22.2% (2/9) | 0 |
| catan:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 10 | 10 | 0 | 0.0% | 0.0% (0/8) | 0 |
| catan:overview | app-overview-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 0.0% (0/6) | 0 |
| dominion:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 0.0% (0/6) | 0 |
| dominion:overview | app-overview-v8 | gemini-3.5-flash-lite | 8 | 6 | 0 | 0.0% | 0.0% (0/3) | 2 |
| game:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 8 | 8 | 0 | 0.0% | 0.0% (0/8) | 0 |
| game:overview | app-overview-v8 | gemini-3.1-flash-lite | 8 | 7 | 0 | 0.0% | 0.0% (0/7) | 1 |
| game-of-thrones-hbo:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 12 | 12 | 0 | 0.0% | 0.0% (0/7) | 0 |
| game-of-thrones-hbo:overview | app-overview-v8 | gemini-3.1-flash-lite | 9 | 9 | 0 | 0.0% | 0.0% (0/8) | 0 |
| pandemic:checklist | app-checklist-v9 | gemini-3.1-flash-lite | 10 | 10 | 0 | 0.0% | 0.0% (0/8) | 0 |
| pandemic:overview | app-overview-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 33.3% (3/9) | 0 |
| rules-uno-colors-rule-mattel:checklist | app-checklist-v8 | gemini-3.1-flash-lite | 9 | 9 | 0 | 0.0% | 0.0% (0/9) | 0 |
| rules-uno-colors-rule-mattel:overview | app-overview-v8 | gemini-3.1-flash-lite | 10 | 10 | 0 | 0.0% | 10.0% (1/10) | 0 |
| scythe:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 12 | 12 | 0 | 0.0% | 9.1% (1/11) | 0 |
| scythe:overview | app-overview-v8 | gemini-3.5-flash-lite | 10 | 9 | 0 | 0.0% | 11.1% (1/9) | 1 |
| terraforming-mars:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 11 | 11 | 0 | 0.0% | 0.0% (0/11) | 0 |
| terraforming-mars:overview | app-overview-v8 | gemini-3.1-flash-lite | 9 | 9 | 0 | 0.0% | 9.1% (1/11) | 0 |
| the-witcher-old-world:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 22 | 22 | 0 | 0.0% | 0.0% (0/8) | 0 |
| the-witcher-old-world:overview | app-overview-v8 | gemini-3.5-flash-lite | 7 | 7 | 0 | 0.0% | 10.0% (1/10) | 0 |
| wingspan:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 10 | 10 | 0 | 0.0% | 0.0% (0/10) | 0 |
| wingspan:overview | app-overview-v8 | gemini-3.5-flash-lite | 10 | 8 | 0 | 0.0% | 12.5% (1/8) | 2 |

## Worst sentences (up to 10 per row, lowest support first)


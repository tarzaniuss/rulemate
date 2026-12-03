# P6 enrich: 2026-10-08_p6_enrich_dry

Mode: DRY RUN (no LLM calls; LLM parts only planned). Run: `scripts/run_enrich.py`, config in config.yaml. Counts only, no rule text.

## Block typing: share closed by rules

| document | typable blocks | closed by rules | share | needs LLM | LLM requests (plan) | prompt tokens est | by rule_id |
|---|---|---|---|---|---|---|---|
| carcassonne | 83 | 51 | 61.5% | 32 | 13 | 3304 | section_end_game=16, section_scoring=18, section_setup=17 |
| wingspan | 165 | 42 | 25.4% | 123 | 33 | 8954 | example_prefix=4, section_end_game=10, section_scoring=6, section_setup=20, sidebar_fill=2 |
| catan | 290 | 50 | 17.2% | 240 | 63 | 18757 | example_prefix=15, section_end_game=4, section_setup=27, sidebar_fill=4 |

Total: 143 of 538 blocks closed by rules (26.6%).

## Type counts (rules only in a dry run)

- carcassonne: {"setup": 17, "scoring": 18, "end_game": 16, "?": 32}; fills found 54 (common/background 54); italic blocks 22; exception-hint blocks 4
- wingspan: {"sidebar": 2, "setup": 20, "end_game": 10, "example": 4, "scoring": 6, "?": 123}; fills found 2 (common/background 0); italic blocks 11; exception-hint blocks 1
- catan: {"setup": 27, "example": 15, "end_game": 4, "sidebar": 4, "?": 240}; fills found 9 (common/background 0); italic blocks 39; exception-hint blocks 20

## Contextualization variants

| document | chunks | none | path | llm |
|---|---|---|---|---|
| carcassonne | 24 | 0 with context | 24 with context | 0 with context; plan 22 req, ~5530 prompt tok |
| wingspan | 39 | 0 with context | 39 with context | 0 with context; plan 37 req, ~8919 prompt tok |
| catan | 96 | 0 with context | 96 with context | 0 with context; plan 85 req, ~21187 prompt tok |

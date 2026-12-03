# Demo run `crit_A`

- items: 45 (cached: 0); skipped (game not in library): 9
- models used: gemini-3.1-flash-lite x3, gemini-3.5-flash-lite x42; requested: app default
- refusals: 0/45; refusal where pdf_has_answer=true: 0 (-)
- verified citation share: 115/115
- coverage step: repair calls 12, repaired 6
- answers with numbers not in sources: 6
- gold facts in the model context: 100/100 (100%)
- mean answer length: 452 chars; continues label: 1; auto-included docs: 5

Compare with: python scripts/system_demo_compare.py RUN_A RUN_B

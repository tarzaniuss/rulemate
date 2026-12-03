# Demo run `crit_B2`

- items: 45 (cached: 0); skipped (game not in library): 9
- models used: gemini-3.1-flash-lite x5, gemini-3.5-flash-lite x40; requested: app default
- refusals: 0/45; refusal where pdf_has_answer=true: 0 (-)
- verified citation share: 133/137
- coverage step: repair calls 11, repaired 9
- answers with numbers not in sources: 7
- gold facts in the model context: 100/100 (100%)
- mean answer length: 502 chars; continues label: 1; auto-included docs: 5

Compare with: python scripts/system_demo_compare.py RUN_A RUN_B

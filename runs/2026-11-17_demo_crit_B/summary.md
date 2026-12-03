# Demo run `crit_B`

- items: 45 (cached: 0); skipped (game not in library): 9
- models used: gemini-3.1-flash-lite x5, gemini-3.5-flash-lite x40; requested: app default
- refusals: 0/45; refusal where pdf_has_answer=true: 0 (-)
- verified citation share: 123/125
- coverage step: repair calls 10, repaired 7
- answers with numbers not in sources: 5
- gold facts in the model context: 100/100 (100%)
- mean answer length: 455 chars; continues label: 1; auto-included docs: 5

Compare with: python scripts/system_demo_compare.py RUN_A RUN_B

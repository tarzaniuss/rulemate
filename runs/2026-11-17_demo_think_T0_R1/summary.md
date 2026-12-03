# Demo run `think_T0_R1`

- items: 10 (cached: 0); skipped (game not in library): 0
- models used: gemini-3.1-flash-lite x1, gemini-3.5-flash-lite x9; requested: app default
- refusals: 0/10; refusal where pdf_has_answer=true: 0 (-)
- verified citation share: 33/33
- coverage step: repair calls 3, repaired 3
- answers with numbers not in sources: 1
- gold facts in the model context: 32/32 (100%)
- mean answer length: 572 chars; continues label: 0; auto-included docs: 1

Compare with: python scripts/system_demo_compare.py RUN_A RUN_B

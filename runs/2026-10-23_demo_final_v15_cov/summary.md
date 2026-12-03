# Demo run `final_v15_cov`

- items: 36 (cached: 0); skipped (game not in library): 0
- models used: gemini-3.5-flash-lite x36; requested: ['gemini-3.5-flash-lite']
- refusals: 2/36; refusal where pdf_has_answer=true: 0 (-)
- verified citation share: 107/107
- coverage step: repair calls 12, repaired 10
- answers with numbers not in sources: 1
- gold facts in the model context: 97/100 (97%)
- mean answer length: 531 chars; continues label: 1; auto-included docs: 5

Compare with: python scripts/system_demo_compare.py RUN_A RUN_B

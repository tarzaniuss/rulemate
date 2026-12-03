# E2 answers: Ukrainian vs English originals (gemini-3.5-flash-lite, judge qwen-3.8-27b on Cerebras)

Run `2026-10-10_e2_answers`. Retrieval = E2 choice (dense + bge-reranker-v2-m3, structural, 2500 tok, scope A). Pairs: 57; both sides judged: 57. Bootstrap 95% CI (2000, seed 0) over pairs (`paired_with`). Correct = share of verdict `correct`; score = correct 1, partial 0.5, incorrect 0.

| | value (95% CI) |
|---|---|
| UA correct | 73.7% [61.4, 86.0] |
| EN correct | 70.2% [57.9, 82.5] |
| paired diff UA - EN, correct | +3.5 pp [-7.0, +14.0] |
| paired diff UA - EN, score | +1.8 pp [-6.1, +8.8] |

Pairs: both correct 36, only UA 6, only EN 4, neither 11.

Planned load: 114 generations + 114 judgments; estimated Cerebras cost $0.249.

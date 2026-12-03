# Judge agreement: 2026-10-09_p10_gptoss120b

Primary judge: `gemini-3.1-flash-lite`; common judge: `qwen-3.8-27b`. Items judged by both: 76. 95% bootstrap CI (2000 resamples, seed 0). Computed by `scripts/judge_agreement.py`.

| measure | value | 95% CI |
|---|---|---|
| agreement, 3 classes | 0.934 | [0.868, 0.987] |
| Cohen's kappa, 3 classes | 0.709 | [0.401, 0.916] |
| agreement, correct vs not | 0.934 | [0.868, 0.987] |
| Cohen's kappa, correct vs not | 0.702 | [0.391, 0.916] |

Confusion matrix (rows = primary judge, columns = common judge):

| primary (rows) / common (cols) | correct | partial | incorrect |
|---|---|---|---|
| correct | 64 | 4 | 1 |
| partial | 0 | 0 | 0 |
| incorrect | 0 | 0 | 7 |

Verdict shares on these items: primary correct 91%, partial 0%, incorrect 9%; common correct 84%, partial 5%, incorrect 11%.

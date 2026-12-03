# Judge agreement: 2026-10-09_p10_gemini

Primary judge: `gpt-oss-120b`; common judge: `qwen-3.8-27b`. Items judged by both: 76. 95% bootstrap CI (2000 resamples, seed 0). Computed by `scripts/judge_agreement.py`.

| measure | value | 95% CI |
|---|---|---|
| agreement, 3 classes | 0.895 | [0.816, 0.961] |
| Cohen's kappa, 3 classes | 0.678 | [0.457, 0.863] |
| agreement, correct vs not | 0.908 | [0.842, 0.961] |
| Cohen's kappa, correct vs not | 0.704 | [0.464, 0.884] |

Confusion matrix (rows = primary judge, columns = common judge):

| primary (rows) / common (cols) | correct | partial | incorrect |
|---|---|---|---|
| correct | 58 | 6 | 0 |
| partial | 0 | 6 | 1 |
| incorrect | 1 | 0 | 4 |

Verdict shares on these items: primary correct 84%, partial 9%, incorrect 7%; common correct 78%, partial 16%, incorrect 7%.

# Forum trigger threshold calibration (run `2026-10-18_forum_calibration`)

Best bge-reranker-v2-m3 logit of the E2 retrieval per question. Rule: threshold = 10th percentile of answerable questions, rounded down to 0.5.

- answerable (with evidence): n=114, quantiles 5/10/25/50/75: -3.37, -2.20, -0.53, 1.20, 2.94
- unanswerable: n=18, scores: -7.21, -6.02, -5.31, -4.43, -4.38, -4.31, -4.17, -3.59, -3.56, -3.26, -3.14, -3.07, -2.15, -0.88, -0.68, -0.56, -0.43, 0.01
- p10 of answerable = -2.20 -> **threshold -2.5**
- answerable below threshold: 10/114; unanswerable below threshold: 12/18

# Term hint confidence (variant B), offline calibration

Config: `experiments/term_hint_confidence.yaml` (written before the search). Script: `scripts/term_hint_confidence.py`. Features: `reports/tables/term_hint_features.csv`. No LLM calls. Labels = verifier grades of the explanation (strict: right = 'так'). Train = iteration 1 (28 pairs), heldout = iteration 2 (38 pairs).

Baseline (show for every term with a verified quote): train 22/28, heldout 25/38.

Reranker: query `<term> definition meaning`, dense retrieval of the pilot stack (top-30, bge-reranker-v2-m3), `rr_top1` = best candidate, `rr_quote` = the candidate containing the quote.

## Single feature -> precision / coverage (right = strict)

| condition | train shown | train precision | train cov | heldout shown | heldout precision | heldout cov |
|---|---|---|---|---|---|---|
| term_in_quote | 26 | 21/26 = 81% | 93% | 35 | 23/35 = 66% | 92% |
| def_pattern | 11 | 9/11 = 82% | 39% | 13 | 11/13 = 85% | 34% |
| single_sentence | 28 | 22/28 = 79% | 100% | 36 | 23/36 = 64% | 95% |
| quote_words<=20 | 23 | 17/23 = 74% | 82% | 33 | 21/33 = 64% | 87% |
| quote_words<=30 | 27 | 21/27 = 78% | 96% | 38 | 25/38 = 66% | 100% |
| quote_words<=40 | 28 | 22/28 = 79% | 100% | 38 | 25/38 = 66% | 100% |
| quote_words<=60 | 28 | 22/28 = 79% | 100% | 38 | 25/38 = 66% | 100% |
| rr_top1>=-2.03(q0.2) | 22 | 17/22 = 77% | 79% | 27 | 20/27 = 74% | 71% |
| rr_quote>=-2.09(q0.2) | 22 | 17/22 = 77% | 79% | 24 | 18/24 = 75% | 63% |
| rr_top1>=-1.79(q0.4) | 17 | 13/17 = 76% | 61% | 24 | 18/24 = 75% | 63% |
| rr_quote>=-1.86(q0.4) | 17 | 13/17 = 76% | 61% | 23 | 18/23 = 78% | 61% |
| rr_top1>=-1.41(q0.5) | 14 | 11/14 = 79% | 50% | 21 | 17/21 = 81% | 55% |
| rr_quote>=-1.48(q0.5) | 14 | 11/14 = 79% | 50% | 18 | 17/18 = 94% | 47% |
| rr_top1>=-0.85(q0.6) | 11 | 8/11 = 73% | 39% | 14 | 14/14 = 100% | 37% |
| rr_quote>=-0.85(q0.6) | 11 | 8/11 = 73% | 39% | 14 | 14/14 = 100% | 37% |
| rr_top1>=1.09(q0.8) | 6 | 5/6 = 83% | 21% | 8 | 8/8 = 100% | 21% |
| rr_quote>=1.03(q0.8) | 6 | 5/6 = 83% | 21% | 8 | 8/8 = 100% | 21% |
| mentions>=1 | 28 | 22/28 = 79% | 100% | 38 | 25/38 = 66% | 100% |
| mentions>=2 | 27 | 21/27 = 78% | 96% | 34 | 22/34 = 65% | 89% |
| mentions>=3 | 23 | 17/23 = 74% | 82% | 29 | 19/29 = 66% | 76% |
| mentions>=5 | 19 | 15/19 = 79% | 68% | 19 | 14/19 = 74% | 50% |

Rules of the family satisfying the yaml (prec train >= 90% and heldout >= 85%): **0** of 232.


Best-effort rules by min(precision) regardless of coverage (for context):

| rule | train | heldout |
|---|---|---|
| rr_top1>=1.09(q0.8) | 5/6 (21%) | 8/8 (21%) |
| rr_quote>=1.03(q0.8) | 5/6 (21%) | 8/8 (21%) |
| term_in_quote AND rr_top1>=1.09(q0.8) | 5/6 (21%) | 8/8 (21%) |
| term_in_quote AND rr_quote>=1.03(q0.8) | 5/6 (21%) | 8/8 (21%) |
| single_sentence AND rr_top1>=1.09(q0.8) | 5/6 (21%) | 7/7 (18%) |

## Chosen rule

No rule of the declared family satisfies the yaml.

## Extra: explanation quality pass vs fail

No rule was chosen; the table below is ILLUSTRATIVE for the two reranker thresholds with coverage >= 25% / ~21% (NOT selected; train precision < 90%). strict = share 'so'; half = so + 0.5 part.

| rule | set | group | n | right | part | wrong | strict | half |
|---|---|---|---|---|---|---|---|---|
| rr_top1>=-0.85(q0.6) | train | pass | 11 | 8 | 3 | 0 | 73% | 86% |
| rr_top1>=-0.85(q0.6) | train | fail | 17 | 14 | 3 | 0 | 82% | 91% |
| rr_top1>=-0.85(q0.6) | heldout | pass | 14 | 14 | 0 | 0 | 100% | 100% |
| rr_top1>=-0.85(q0.6) | heldout | fail | 24 | 11 | 9 | 4 | 46% | 65% |
| rr_top1>=1.09(q0.8) | train | pass | 6 | 5 | 1 | 0 | 83% | 92% |
| rr_top1>=1.09(q0.8) | train | fail | 22 | 17 | 5 | 0 | 77% | 89% |
| rr_top1>=1.09(q0.8) | heldout | pass | 8 | 8 | 0 | 0 | 100% | 100% |
| rr_top1>=1.09(q0.8) | heldout | fail | 30 | 17 | 9 | 4 | 57% | 72% |

## Conclusion

Rule satisfying the yaml: **no**; feature accepted (coverage >= 25%): **NO**.

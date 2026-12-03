# P8 stage `contextualization`

Questions with evidence: 67 (unanswerable/without evidence skipped; 0 dropped for missing documents). Documents indexed: 19. Parser blocks: `runs/2026-10-07_parse_pymupdf_layout/blocks`. Hit = chunk of ev.document_id, page and >=80% quote words (evidence_check.chunk_hits). Rank metrics use the top-10 list (MRR@10). Brackets = bootstrap 95% CI (2000 resamples, seed 0). Scope A = Question.scope (main), B = all documents of the game. Tokens = est_tokens (words/0.75).


## Recommendation

Recommendation by the rule (stage contextualization; best all-evidence Recall@5, group all, scope A; ties within the paired CI -> simpler/faster): **none** (best by mean: none; tied with best: none, path). Means: none=0.672, path=0.672. The evaluator decides and updates experiments/p8_selected.yaml.

## Contextualization (indexing `dense`, chunking `structural`, embedding `bge-m3`)

No llm-context store found (runs/.../store/<doc>_ctx_llm.json): variant `llm` skipped; none/path on all questions.

### Scope A, group `all` (n=67)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 0.940 [0.881, 0.985] | 1.000 [1.000, 1.000] | 0.672 [0.552, 0.776] | 0.793 [0.718, 0.864] | 0.714 [0.661, 0.769] | 1138 (p95 1508) |
| path | 0.925 [0.851, 0.985] | 1.000 [1.000, 1.000] | 0.672 [0.552, 0.776] | 0.745 [0.661, 0.825] | 0.683 [0.625, 0.741] | 1158 (p95 1543) |

### Scope A, group `uk` (n=10)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.600 [0.300, 0.900] | 0.825 [0.650, 0.950] | 0.722 [0.603, 0.847] | 1098 (p95 1424) |
| path | 0.900 [0.700, 1.000] | 1.000 [1.000, 1.000] | 0.500 [0.200, 0.800] | 0.742 [0.525, 0.950] | 0.687 [0.528, 0.837] | 1145 (p95 1499) |

### Scope A, group `en` (n=57)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 0.930 [0.860, 0.982] | 1.000 [1.000, 1.000] | 0.684 [0.561, 0.807] | 0.787 [0.705, 0.867] | 0.712 [0.654, 0.773] | 1145 (p95 1522) |
| path | 0.930 [0.860, 0.982] | 1.000 [1.000, 1.000] | 0.702 [0.579, 0.825] | 0.746 [0.660, 0.829] | 0.682 [0.620, 0.743] | 1161 (p95 1554) |

### Scope A, group `qtype=cross_ref` (n=12)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 0.917 [0.750, 1.000] | 1.000 [1.000, 1.000] | 0.583 [0.333, 0.833] | 0.833 [0.653, 1.000] | 0.760 [0.660, 0.848] | 1199 (p95 1577) |
| path | 0.917 [0.750, 1.000] | 1.000 [1.000, 1.000] | 0.583 [0.333, 0.833] | 0.767 [0.562, 0.944] | 0.683 [0.549, 0.797] | 1243 (p95 1579) |

### Scope A, group `qtype=expansion` (n=13)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.692 [0.462, 0.923] | 0.810 [0.638, 0.962] | 0.650 [0.523, 0.788] | 1093 (p95 1474) |
| path | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.615 [0.385, 0.846] | 0.774 [0.579, 0.949] | 0.640 [0.505, 0.787] | 1136 (p95 1492) |

### Scope A, group `qtype=fact` (n=22)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 0.864 [0.682, 1.000] | 1.000 [1.000, 1.000] | 0.727 [0.545, 0.909] | 0.738 [0.594, 0.877] | 0.707 [0.600, 0.814] | 1160 (p95 1554) |
| path | 0.864 [0.682, 1.000] | 1.000 [1.000, 1.000] | 0.773 [0.591, 0.909] | 0.712 [0.565, 0.852] | 0.687 [0.580, 0.791] | 1146 (p95 1548) |

### Scope A, group `qtype=rule_exception` (n=10)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.700 [0.400, 1.000] | 0.808 [0.608, 1.000] | 0.750 [0.645, 0.859] | 1112 (p95 1385) |
| path | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.758 [0.567, 0.933] | 0.723 [0.621, 0.832] | 1126 (p95 1437) |

### Scope A, group `qtype=ukrainian` (n=10)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.600 [0.300, 0.900] | 0.825 [0.650, 0.950] | 0.722 [0.603, 0.847] | 1098 (p95 1424) |
| path | 0.900 [0.700, 1.000] | 1.000 [1.000, 1.000] | 0.500 [0.200, 0.800] | 0.742 [0.525, 0.950] | 0.687 [0.528, 0.837] | 1145 (p95 1499) |

### Scope B, group `all` (n=67)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 0.866 [0.776, 0.940] | 0.955 [0.896, 1.000] | 0.552 [0.433, 0.672] | 0.691 [0.611, 0.775] | 0.608 [0.548, 0.666] | 1104 (p95 1513) |
| path | 0.881 [0.791, 0.955] | 0.955 [0.896, 1.000] | 0.552 [0.433, 0.672] | 0.672 [0.586, 0.762] | 0.610 [0.546, 0.672] | 1128 (p95 1524) |

### Scope B, group `uk` (n=10)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 0.900 [0.700, 1.000] | 1.000 [1.000, 1.000] | 0.500 [0.200, 0.800] | 0.767 [0.567, 0.950] | 0.673 [0.560, 0.793] | 1160 (p95 1544) |
| path | 0.800 [0.500, 1.000] | 1.000 [1.000, 1.000] | 0.400 [0.100, 0.700] | 0.714 [0.483, 0.933] | 0.660 [0.504, 0.815] | 1170 (p95 1553) |

### Scope B, group `en` (n=57)

| variant | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 | ctx tokens top-5 |
|---|---|---|---|---|---|---|
| none | 0.860 [0.772, 0.947] | 0.947 [0.877, 1.000] | 0.561 [0.439, 0.684] | 0.678 [0.585, 0.767] | 0.597 [0.530, 0.666] | 1094 (p95 1499) |
| path | 0.895 [0.807, 0.965] | 0.947 [0.877, 1.000] | 0.579 [0.439, 0.702] | 0.664 [0.572, 0.756] | 0.601 [0.532, 0.670] | 1121 (p95 1522) |

### Paired differences vs none

| scope | group | pair | n | Recall@5 | Recall@10 | all-evid Recall@5 | MRR@10 | nDCG@10 |
|---|---|---|---|---|---|---|---|---|
| A | all | path - none | 67 | -0.015 [-0.045, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [-0.060, +0.060] | -0.047 [-0.104, +0.006] | -0.031 [-0.058, -0.004] |
| A | uk | path - none | 10 | -0.100 [-0.300, +0.000] | +0.000 [+0.000, +0.000] | -0.100 [-0.300, +0.000] | -0.083 [-0.250, +0.000] | -0.035 [-0.095, +0.000] |
| A | en | path - none | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.018 [-0.035, +0.070] | -0.041 [-0.105, +0.013] | -0.031 [-0.063, -0.002] |
| B | all | path - none | 67 | +0.015 [-0.045, +0.075] | +0.000 [+0.000, +0.000] | +0.000 [-0.075, +0.075] | -0.020 [-0.083, +0.043] | +0.002 [-0.033, +0.041] |
| B | uk | path - none | 10 | -0.100 [-0.300, +0.000] | +0.000 [+0.000, +0.000] | -0.100 [-0.300, +0.000] | -0.052 [-0.255, +0.131] | -0.013 [-0.103, +0.095] |
| B | en | path - none | 57 | +0.035 [-0.035, +0.105] | +0.000 [+0.000, +0.000] | +0.018 [-0.053, +0.088] | -0.014 [-0.083, +0.046] | +0.004 [-0.035, +0.041] |


Runtime: 33 s, device=cuda.

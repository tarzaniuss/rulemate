# P8 stage `strategy`

Questions with evidence: 67 (unanswerable/without evidence skipped; 0 dropped for missing documents). Documents indexed: 19. Parser blocks: `runs/2026-10-07_parse_pymupdf_layout/blocks`. Hit = chunk of ev.document_id, page and >=80% quote words (evidence_check.chunk_hits). Rank metrics use the top-10 list (MRR@10). Brackets = bootstrap 95% CI (2000 resamples, seed 0). Scope A = Question.scope (main), B = all documents of the game. Tokens = est_tokens (words/0.75).


## Recommendation

Recommendation by the rule (stage strategy; best all-evidence recall in the context, group all, scope A; ties within the paired CI -> simpler/faster): **topk** (best by mean: rerank; tied with best: rerank, topk, parent). Means: topk=0.761, rerank=0.776, parent=0.761. The evaluator decides and updates experiments/p8_selected.yaml.

## Strategy at equal context budget 1500 est. tokens (whole chunks), chunking `structural`, embedding `bge-m3`, indexing `hybrid`, reranker `bge-reranker-v2-m3`

Graph expansion is not in this stand (P9).

### Scope A, group `all` (n=67)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| topk | 0.955 [0.896, 1.000] | 0.761 [0.657, 0.851] | 1378 (p95 1485) | 6.09 |
| rerank | 0.955 [0.896, 1.000] | 0.776 [0.672, 0.866] | 1375 (p95 1493) | 5.96 |
| parent | 0.970 [0.925, 1.000] | 0.761 [0.657, 0.851] | 1363 (p95 1486) | 6.30 |

### Scope A, group `uk` (n=10)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| topk | 0.900 [0.700, 1.000] | 0.500 [0.200, 0.800] | 1359 (p95 1462) | 6.20 |
| rerank | 0.900 [0.700, 1.000] | 0.600 [0.300, 0.900] | 1386 (p95 1466) | 6.10 |
| parent | 0.900 [0.700, 1.000] | 0.600 [0.300, 0.900] | 1395 (p95 1489) | 6.60 |

### Scope A, group `en` (n=57)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| topk | 0.965 [0.912, 1.000] | 0.807 [0.702, 0.912] | 1381 (p95 1488) | 6.07 |
| rerank | 0.965 [0.912, 1.000] | 0.807 [0.702, 0.912] | 1373 (p95 1494) | 5.93 |
| parent | 0.982 [0.947, 1.000] | 0.789 [0.667, 0.895] | 1357 (p95 1486) | 6.25 |

### Scope A, group `simple (fact)` (n=22)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| topk | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 1402 (p95 1497) | 6.32 |
| rerank | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 1373 (p95 1498) | 6.09 |
| parent | 1.000 [1.000, 1.000] | 0.955 [0.864, 1.000] | 1351 (p95 1485) | 6.27 |

### Scope A, group `complex (exception/cross_ref/expansion)` (n=35)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| topk | 0.971 [0.914, 1.000] | 0.771 [0.629, 0.914] | 1368 (p95 1475) | 5.91 |
| rerank | 0.971 [0.914, 1.000] | 0.771 [0.629, 0.914] | 1373 (p95 1485) | 5.83 |
| parent | 0.971 [0.914, 1.000] | 0.686 [0.514, 0.829] | 1361 (p95 1485) | 6.23 |

### Scope B, group `all` (n=67)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| topk | 0.881 [0.791, 0.955] | 0.612 [0.493, 0.716] | 1352 (p95 1494) | 6.12 |
| rerank | 0.955 [0.896, 1.000] | 0.701 [0.597, 0.806] | 1359 (p95 1484) | 5.90 |
| parent | 0.866 [0.776, 0.940] | 0.552 [0.433, 0.672] | 1360 (p95 1483) | 6.31 |

### Scope B, group `simple (fact)` (n=22)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| topk | 0.818 [0.636, 0.955] | 0.682 [0.500, 0.864] | 1358 (p95 1497) | 6.14 |
| rerank | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 1352 (p95 1478) | 6.00 |
| parent | 0.909 [0.773, 1.000] | 0.818 [0.636, 0.955] | 1351 (p95 1461) | 6.23 |

### Scope B, group `complex (exception/cross_ref/expansion)` (n=35)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| topk | 0.914 [0.800, 1.000] | 0.686 [0.514, 0.829] | 1341 (p95 1462) | 6.03 |
| rerank | 0.971 [0.914, 1.000] | 0.657 [0.486, 0.800] | 1352 (p95 1482) | 5.83 |
| parent | 0.857 [0.742, 0.971] | 0.429 [0.257, 0.600] | 1374 (p95 1487) | 6.43 |

### Paired differences vs topk

| scope | group | pair | n | Recall (in context) | all-evid (in context) |
|---|---|---|---|---|---|
| A | all | rerank - topk | 67 | +0.000 [-0.045, +0.045] | +0.015 [-0.045, +0.075] |
| A | all | parent - topk | 67 | +0.015 [-0.030, +0.060] | +0.000 [-0.090, +0.090] |
| A | simple (fact) | rerank - topk | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | simple (fact) | parent - topk | 22 | +0.045 [+0.000, +0.136] | +0.091 [+0.000, +0.227] |
| A | complex (exception/cross_ref/expansion) | rerank - topk | 35 | +0.000 [+0.000, +0.000] | +0.000 [-0.114, +0.114] |
| A | complex (exception/cross_ref/expansion) | parent - topk | 35 | +0.000 [+0.000, +0.000] | -0.086 [-0.229, +0.057] |
| B | all | rerank - topk | 67 | +0.075 [+0.000, +0.149] | +0.090 [-0.015, +0.194] |
| B | all | parent - topk | 67 | -0.015 [-0.104, +0.090] | -0.060 [-0.179, +0.060] |
| B | simple (fact) | rerank - topk | 22 | +0.136 [+0.000, +0.273] | +0.182 [+0.045, +0.364] |
| B | simple (fact) | parent - topk | 22 | +0.091 [-0.091, +0.273] | +0.136 [-0.045, +0.318] |
| B | complex (exception/cross_ref/expansion) | rerank - topk | 35 | +0.057 [+0.000, +0.143] | -0.029 [-0.171, +0.114] |
| B | complex (exception/cross_ref/expansion) | parent - topk | 35 | -0.057 [-0.171, +0.057] | -0.257 [-0.400, -0.114] |


Runtime: 23 s, device=cuda.

# E2 retrieval variants (bge-m3 + bge-reranker-v2-m3, structural, budget 2500 tok, scope A)


Questions: en=57, uk=57, pl=9; documents indexed: 19. Metrics: all-evidence recall in the context, Recall@5 and MRR of the reranked list. Brackets = bootstrap 95% CI (2000, seed 0). Polish is reported only, it is not in the rule.

## Decision by the rule fixed in experiments/e2.yaml

**Choice: `dense`** (best by min(EN, UA) = `dense`; tied with best within the CI: dense, hybrid, hybrid_w05, switch; tie -> simplest). The architect records the decision.

| variant | min(EN, UA) all-evidence | diff to best [95% CI] |
|---|---|---|
| dense | 0.860 | +0.000 [-0.000, -0.000] |
| hybrid | 0.842 | -0.018 [-0.053, -0.000] |
| hybrid_w05 | 0.860 | +0.000 [-0.000, -0.000] |
| switch | 0.860 | +0.000 [-0.000, -0.000] |

## Set `en` (n=57)

### Scope A, group `all` (n=57)

| variant | all-evid (in context) | Recall@5 | MRR | context tokens |
|---|---|---|---|---|
| dense | 0.877 [0.789, 0.947] | 0.982 [0.947, 1.000] | 0.849 [0.775, 0.915] | 2381 (p95 2496) |
| hybrid | 0.877 [0.789, 0.947] | 0.982 [0.947, 1.000] | 0.849 [0.775, 0.915] | 2384 (p95 2496) |
| hybrid_w05 | 0.877 [0.789, 0.947] | 0.982 [0.947, 1.000] | 0.849 [0.775, 0.915] | 2381 (p95 2496) |
| switch | 0.877 [0.789, 0.947] | 0.982 [0.947, 1.000] | 0.849 [0.775, 0.915] | 2384 (p95 2496) |

### Scope A, group `en` (n=57)

| variant | all-evid (in context) | Recall@5 | MRR | context tokens |
|---|---|---|---|---|
| dense | 0.877 [0.789, 0.947] | 0.982 [0.947, 1.000] | 0.849 [0.775, 0.915] | 2381 (p95 2496) |
| hybrid | 0.877 [0.789, 0.947] | 0.982 [0.947, 1.000] | 0.849 [0.775, 0.915] | 2384 (p95 2496) |
| hybrid_w05 | 0.877 [0.789, 0.947] | 0.982 [0.947, 1.000] | 0.849 [0.775, 0.915] | 2381 (p95 2496) |
| switch | 0.877 [0.789, 0.947] | 0.982 [0.947, 1.000] | 0.849 [0.775, 0.915] | 2384 (p95 2496) |

### Paired differences vs dense, set `en`

| scope | group | pair | n | all-evid (in context) | Recall@5 | MRR |
|---|---|---|---|---|---|---|
| A | all | hybrid - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | all | hybrid_w05 - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | all | switch - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | en | hybrid - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | en | hybrid_w05 - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | en | switch - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |

## Set `uk` (n=57)

### Scope A, group `all` (n=57)

| variant | all-evid (in context) | Recall@5 | MRR | context tokens |
|---|---|---|---|---|
| dense | 0.860 [0.772, 0.947] | 0.965 [0.912, 1.000] | 0.838 [0.762, 0.908] | 2388 (p95 2493) |
| hybrid | 0.842 [0.754, 0.930] | 0.965 [0.912, 1.000] | 0.835 [0.758, 0.906] | 2388 (p95 2487) |
| hybrid_w05 | 0.860 [0.772, 0.947] | 0.965 [0.912, 1.000] | 0.838 [0.762, 0.908] | 2388 (p95 2493) |
| switch | 0.860 [0.772, 0.947] | 0.965 [0.912, 1.000] | 0.838 [0.762, 0.908] | 2388 (p95 2493) |

### Scope A, group `uk` (n=57)

| variant | all-evid (in context) | Recall@5 | MRR | context tokens |
|---|---|---|---|---|
| dense | 0.860 [0.772, 0.947] | 0.965 [0.912, 1.000] | 0.838 [0.762, 0.908] | 2388 (p95 2493) |
| hybrid | 0.842 [0.754, 0.930] | 0.965 [0.912, 1.000] | 0.835 [0.758, 0.906] | 2388 (p95 2487) |
| hybrid_w05 | 0.860 [0.772, 0.947] | 0.965 [0.912, 1.000] | 0.838 [0.762, 0.908] | 2388 (p95 2493) |
| switch | 0.860 [0.772, 0.947] | 0.965 [0.912, 1.000] | 0.838 [0.762, 0.908] | 2388 (p95 2493) |

### Paired differences vs dense, set `uk`

| scope | group | pair | n | all-evid (in context) | Recall@5 | MRR |
|---|---|---|---|---|---|---|
| A | all | hybrid - dense | 57 | -0.018 [-0.053, +0.000] | +0.000 [+0.000, +0.000] | -0.003 [-0.009, +0.000] |
| A | all | hybrid_w05 - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | all | switch - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | uk | hybrid - dense | 57 | -0.018 [-0.053, +0.000] | +0.000 [+0.000, +0.000] | -0.003 [-0.009, +0.000] |
| A | uk | hybrid_w05 - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | uk | switch - dense | 57 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |

## Set `pl` (n=9)

### Scope A, group `all` (n=9)

| variant | all-evid (in context) | Recall@5 | MRR | context tokens |
|---|---|---|---|---|
| dense | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.704 [0.537, 0.889] | 2404 (p95 2483) |
| hybrid | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.685 [0.500, 0.889] | 2382 (p95 2460) |
| hybrid_w05 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.704 [0.537, 0.889] | 2404 (p95 2483) |
| switch | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.704 [0.537, 0.889] | 2404 (p95 2483) |

### Paired differences vs dense, set `pl`

| scope | group | pair | n | all-evid (in context) | Recall@5 | MRR |
|---|---|---|---|---|---|---|
| A | all | hybrid - dense | 9 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | -0.019 [-0.056, +0.000] |
| A | all | hybrid_w05 - dense | 9 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | all | switch - dense | 9 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |

| index (chunking, ctx, docs, embedding) | chunks | newly embedded | reused index | seconds | chunks/s (new) |
|---|---|---|---|---|---|
| ('structural', 'none', 'all', 'bge-m3') | 585 | 0 | True | 1.0 | None |

Runtime: 33 s, device=cuda.

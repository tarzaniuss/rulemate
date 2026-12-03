# S2.6 regression of the system against the pilot

Run `2026-10-10_s2_regression`. Pilot reference: `runs/2026-10-08_p8_context_curve` (variant `tok2500`, scope A, 67 questions with evidence, bge-m3 + bge-reranker-v2-m3, structural chunking, 2500-token budget). Bootstrap 95% CI (2000 resamples, seed 0).

## Part 1: retrieval through the service (no LLM)

Questions: {'hybrid': 67, 'dense': 67}. Documents: 19; chunk fidelity DB vs pilot: {'pilot_chunks': 585, 'db_chunks': 585, 'same_ids': 585, 'same_text': 572}. `hybrid` = pilot configuration (BM25 over the same document set, RRF k=60, 30 candidates); `dense` = system configuration (DECISIONS 29).

| mode | all-evidence in context | Recall in context | Recall@5 | MRR@10 | mean ctx tokens |
|---|---|---|---|---|---|
| hybrid | 0.851 [0.761, 0.925] | 0.985 [0.955, 1.000] | 0.985 [0.955, 1.000] | 0.844 [0.776, 0.906] | 2392 |
| dense | 0.851 [0.761, 0.925] | 0.985 [0.955, 1.000] | 0.985 [0.955, 1.000] | 0.844 [0.776, 0.906] | 2385 |

### Criterion (hybrid vs pilot, tolerance +-0.02), 67 questions

| metric | system hybrid | pilot | diff | within tolerance |
|---|---|---|---|---|
| all-evidence in context | 0.851 | 0.851 | +0.000 | yes |
| Recall@5 (recomputed by pilot code) | 0.985 | 0.985 | +0.000 | yes |
| Recall in context (info, no criterion) | 0.985 | 0.985 | +0.000 | yes (info) |

Identical selected context to the pilot (same chunk ids in the same order): 62/67 questions. Paired difference system hybrid minus pilot run: all-evidence +0.000 [+0.000, +0.000], Recall in context +0.000 [+0.000, +0.000].

**Part 1 verdict: PASS**

### dense minus hybrid (paired, n=67; reported, no criterion)

| metric | diff [95% CI] |
|---|---|
| allrec | +0.000 [+0.000, +0.000] |
| rec | +0.000 [+0.000, +0.000] |
| r5 | +0.000 [+0.000, +0.000] |
| mrr | +0.000 [+0.000, +0.000] |


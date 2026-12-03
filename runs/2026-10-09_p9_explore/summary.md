# P9 EXPLORATORY: reserved graph places (E2 vs A0skip)

**EXPLORATORY / POST-HOC (not a criterion; does not change H5)**

Config fixed before the run: `experiments/p9_explore.yaml`. Mode reserved_slots: K = chunks packed by A0skip; K-2 seeds (greedy skip, reranker order) + 2 places reserved for the best-scored (own bge-reranker score) 1-hop graph candidates from the active seeds; if fewer fit, the next seeds fill the places. Equal budget. Scope A, retrieval only. Edges: `runs\2026-10-08_p6_enrich` (428 edges {'parent': 247, 'explicit_ref': 15, 'term_def': 70, 'exception_of': 71, 'expansion_modifies': 25}); edge files: 15 documents; pandemic-on-the-brink edges present: True; documents without edge file: carcassonne-over-hill-and-dale, carcassonne-south-seas, catan-starfarers, pandemic-iberia. Questions with evidence 96 (dev 67, control 20, control2 9). Wins/losses = all-evidence recall (over the whole context) false->true / true->false for E2 vs A0skip. Recall@5 = any evidence in the first 5 chunks of the context (ordered by reranker score); Recall@k = any evidence in the whole context. Differences with a paired bootstrap 95% CI (2000 resamples, seed 0); no significance claim.

## Budget 2500 (main)

| group | n | wins | losses | all-evid A0skip | all-evid E2 | Recall@5 diff [CI] | Recall@k diff [CI] | all-evid diff [CI] |
|---|---|---|---|---|---|---|---|---|
| all | 96 | 1 | 1 | 0.854 | 0.854 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [-0.031, +0.031] |
| dataset=dev | 67 | 1 | 0 | 0.866 | 0.881 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.015 [+0.000, +0.045] |
| dataset=control | 20 | 0 | 0 | 0.800 | 0.800 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| dataset=control2 | 9 | 0 | 1 | 0.889 | 0.778 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | -0.111 [-0.333, +0.000] |
| qtype=fact | 25 | 0 | 0 | 0.920 | 0.920 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| qtype=rule_exception | 19 | 0 | 0 | 0.895 | 0.895 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| qtype=cross_ref | 19 | 1 | 0 | 0.684 | 0.737 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.053 [+0.000, +0.158] |
| qtype=expansion | 23 | 0 | 1 | 0.913 | 0.870 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | -0.043 [-0.130, +0.000] |
| qtype=unanswerable | 0 | - | - | - | - | - | - | - |
| qtype=ukrainian | 10 | 0 | 0 | 0.800 | 0.800 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |

Questions without evidence (unanswerable) have no recall metric (n=0 above); their contexts are included in the graph-fill statistics below.

### Changed questions, budget 2500

All-evidence wins (1): ag_dominion_04 [dev, cross_ref]

All-evidence losses (1): ctl2_wingspan_02 [control2, expansion]

Context differs from A0skip on 68 of 96 questions with evidence. Per-question direction (all-evidence A0skip->E2; Recall@5; Recall@k; evidence chunk-set changed):

| question | dataset | qtype | all-evid | Recall@5 | Recall@k | direction |
|---|---|---|---|---|---|---|
| bgg_wingspan_01 | dev | fact | 0->0 | 1->1 | 1->1 | same metrics |
| bgg_wingspan_02 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_wingspan_04 | dev | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| bgg_carcassonne_02 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_catan_01 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_catan_03 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_catan_05 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_catan_06 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_pandemic_03 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_pandemic_04 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_pandemic_05 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_02 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_05 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_06 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_07 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_carcassonne_04 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ag_carcassonne_05 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_carcassonne_06 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ag_carcassonne_07 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_01 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_02 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_03 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_04 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_05 | dev | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ag_catan_06 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_07 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_dominion_01 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_dominion_02 | dev | fact | 0->0 | 0->0 | 0->0 | same metrics |
| ag_dominion_04 | dev | cross_ref | 0->1 | 1->1 | 1->1 | WIN |
| ag_dominion_05 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ag_dominion_06 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_dominion_07 | dev | expansion | 0->0 | 1->1 | 1->1 | same metrics |
| ag_pandemic_01 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_pandemic_02 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_pandemic_03 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_carcassonne_04_uk | dev | ukrainian | 1->1 | 1->1 | 1->1 | same metrics |
| ag_carcassonne_07_uk | dev | ukrainian | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_01_uk | dev | ukrainian | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_05_uk | dev | ukrainian | 1->1 | 1->1 | 1->1 | same metrics |
| ag_dominion_03_uk | dev | ukrainian | 0->0 | 1->1 | 1->1 | same metrics |
| ag_dominion_07_uk | dev | ukrainian | 0->0 | 1->1 | 1->1 | same metrics |
| ag_pandemic_05_uk | dev | ukrainian | 1->1 | 1->1 | 1->1 | same metrics |
| ag_pandemic_04_uk | dev | ukrainian | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_carcassonne_01 | control | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_carcassonne_02 | control | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_carcassonne_03 | control | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_carcassonne_04 | control | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_wingspan_01 | control | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_wingspan_02 | control | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_wingspan_03 | control | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_wingspan_04 | control | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_catan_01 | control | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_catan_02 | control | rule_exception | 0->0 | 1->1 | 1->1 | same metrics |
| ctl_catan_03 | control | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_dominion_01 | control | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_dominion_02 | control | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ctl_dominion_03 | control | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_pandemic_02 | control | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_pandemic_03 | control | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ctl_pandemic_04 | control | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_wingspan_01 | control2 | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ctl2_wingspan_02 | control2 | expansion | 1->0 | 1->1 | 1->1 | LOSS |
| ctl2_carcassonne_01 | control2 | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_carcassonne_02 | control2 | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_catan_01 | control2 | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_catan_02 | control2 | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_dominion_02 | control2 | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_pandemic_02 | control2 | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |

### Graph fill, budget 2500 (E2)

Questions where at least one reserved place was filled by a graph candidate: 95 of 105 (90.5%); graph chunks placed in total: 149 (max 2 per question). Questions per edge type (a question counts once per type): exception_of=71, expansion_modifies=6, explicit_ref=25, term_def=17.

- dev: 67 of 76 questions with a graph place
- control: 20 of 20 questions with a graph place
- control2: 8 of 9 questions with a graph place

Questions without evidence with a graph place: bgg_wingspan_05, bgg_carcassonne_05, bgg_dominion_04, bgg_pandemic_06, ag_wingspan_08, ag_carcassonne_08, ag_catan_08, ag_dominion_08, ag_pandemic_08

## Budget 1500

| group | n | wins | losses | all-evid A0skip | all-evid E2 | Recall@5 diff [CI] | Recall@k diff [CI] | all-evid diff [CI] |
|---|---|---|---|---|---|---|---|---|
| all | 96 | 2 | 1 | 0.740 | 0.750 | +0.021 [+0.000, +0.052] | +0.021 [+0.000, +0.052] | +0.010 [-0.021, +0.052] |
| dataset=dev | 67 | 2 | 0 | 0.776 | 0.806 | +0.030 [+0.000, +0.075] | +0.030 [+0.000, +0.075] | +0.030 [+0.000, +0.075] |
| dataset=control | 20 | 0 | 1 | 0.650 | 0.600 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | -0.050 [-0.150, +0.000] |
| dataset=control2 | 9 | 0 | 0 | 0.667 | 0.667 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| qtype=fact | 25 | 0 | 0 | 0.880 | 0.880 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| qtype=rule_exception | 19 | 2 | 0 | 0.737 | 0.842 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.105 [+0.000, +0.263] |
| qtype=cross_ref | 19 | 0 | 0 | 0.526 | 0.526 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| qtype=expansion | 23 | 0 | 1 | 0.826 | 0.783 | +0.043 [+0.000, +0.130] | +0.043 [+0.000, +0.130] | -0.043 [-0.130, +0.000] |
| qtype=unanswerable | 0 | - | - | - | - | - | - | - |
| qtype=ukrainian | 10 | 0 | 0 | 0.600 | 0.600 | +0.100 [+0.000, +0.300] | +0.100 [+0.000, +0.300] | +0.000 [+0.000, +0.000] |

Questions without evidence (unanswerable) have no recall metric (n=0 above); their contexts are included in the graph-fill statistics below.

### Changed questions, budget 1500

All-evidence wins (2): ag_carcassonne_03 [dev, rule_exception], ag_catan_04 [dev, rule_exception]

All-evidence losses (1): ctl_dominion_03 [control, expansion]

Context differs from A0skip on 68 of 96 questions with evidence. Per-question direction (all-evidence A0skip->E2; Recall@5; Recall@k; evidence chunk-set changed):

| question | dataset | qtype | all-evid | Recall@5 | Recall@k | direction |
|---|---|---|---|---|---|---|
| bgg_wingspan_01 | dev | fact | 0->0 | 1->1 | 1->1 | same metrics |
| bgg_wingspan_04 | dev | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| bgg_carcassonne_04 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_catan_02 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_catan_03 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_catan_04 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_catan_05 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_catan_06 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_dominion_01 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_dominion_02 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_pandemic_01 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_pandemic_02 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_pandemic_03 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_pandemic_04 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| bgg_pandemic_05 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_01 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_03 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_04 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_05 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_06 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_07 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_carcassonne_03 | dev | rule_exception | 0->1 | 1->1 | 1->1 | WIN |
| ag_carcassonne_04 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ag_carcassonne_07 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_01 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_02 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_03 | dev | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_04 | dev | rule_exception | 0->1 | 1->1 | 1->1 | WIN |
| ag_catan_05 | dev | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ag_catan_07 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_dominion_01 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_dominion_02 | dev | fact | 0->0 | 0->0 | 0->0 | same metrics |
| ag_dominion_03 | dev | rule_exception | 0->0 | 1->1 | 1->1 | same metrics |
| ag_dominion_04 | dev | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ag_dominion_05 | dev | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ag_dominion_06 | dev | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ag_dominion_07 | dev | expansion | 0->0 | 0->1 | 0->1 | recall@k up |
| ag_pandemic_02 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_pandemic_03 | dev | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ag_pandemic_05 | dev | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ag_wingspan_04_uk | dev | ukrainian | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_01_uk | dev | ukrainian | 1->1 | 1->1 | 1->1 | same metrics |
| ag_catan_05_uk | dev | ukrainian | 0->0 | 1->1 | 1->1 | same metrics |
| ag_dominion_03_uk | dev | ukrainian | 0->0 | 1->1 | 1->1 | same metrics |
| ag_dominion_07_uk | dev | ukrainian | 0->0 | 0->1 | 0->1 | recall@k up |
| ctl_carcassonne_01 | control | expansion | 0->0 | 1->1 | 1->1 | same metrics |
| ctl_carcassonne_02 | control | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_carcassonne_04 | control | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_wingspan_01 | control | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_wingspan_02 | control | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ctl_wingspan_03 | control | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_wingspan_04 | control | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_catan_01 | control | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_catan_02 | control | rule_exception | 0->0 | 1->1 | 1->1 | same metrics |
| ctl_catan_03 | control | cross_ref | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_dominion_01 | control | rule_exception | 0->0 | 1->1 | 1->1 | same metrics |
| ctl_dominion_02 | control | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ctl_dominion_03 | control | expansion | 1->0 | 1->1 | 1->1 | LOSS |
| ctl_dominion_04 | control | fact | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_pandemic_02 | control | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |
| ctl_pandemic_03 | control | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ctl_pandemic_04 | control | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_wingspan_02 | control2 | expansion | 0->0 | 1->1 | 1->1 | same metrics |
| ctl2_catan_01 | control2 | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_catan_02 | control2 | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_dominion_02 | control2 | cross_ref | 0->0 | 1->1 | 1->1 | same metrics |
| ctl2_pandemic_01 | control2 | expansion | 1->1 | 1->1 | 1->1 | same metrics |
| ctl2_pandemic_02 | control2 | rule_exception | 1->1 | 1->1 | 1->1 | same metrics |

### Graph fill, budget 1500 (E2)

Questions where at least one reserved place was filled by a graph candidate: 93 of 105 (88.6%); graph chunks placed in total: 131 (max 2 per question). Questions per edge type (a question counts once per type): exception_of=67, expansion_modifies=7, explicit_ref=19, term_def=17.

- dev: 66 of 76 questions with a graph place
- control: 18 of 20 questions with a graph place
- control2: 9 of 9 questions with a graph place

Questions without evidence with a graph place: bgg_wingspan_05, bgg_carcassonne_05, bgg_dominion_04, bgg_pandemic_06, ag_wingspan_08, ag_carcassonne_08, ag_catan_08, ag_dominion_08, ag_pandemic_08

Runtime: 20 s, device=cuda. Per-question rows: results.jsonl.

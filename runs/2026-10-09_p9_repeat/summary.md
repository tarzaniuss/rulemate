# P9 REPEAT (pool mode): graph vs no graph at an equal context budget

Retrieval only, no LLM. Seed = hybrid(30+30) -> `bge-reranker-v2-m3` top-30; chunking `structural`, embedding `bge-m3`; whole chunks; budgets [2500, 1500] est. tokens (main 2500). Edges: `runs\2026-10-08_p6_enrich` (391 edges {'parent': 221, 'explicit_ref': 13, 'term_def': 70, 'exception_of': 68, 'expansion_modifies': 19}; documents without an edge file: carcassonne-over-hill-and-dale, carcassonne-south-seas, catan-starfarers, pandemic-iberia, pandemic-on-the-brink). Graph parameters = constants of `retrieve/graph_expand.py` (max_hops 1, per_seed_limit 3, decay 0.5, preserve_top_n 3), not tuned. Questions with evidence 87 (dev: complex 35, fact 22; control: complex 17, fact 3); unanswerable questions get contexts only. Brackets = bootstrap 95% CI (2000, seed 0). Hit = chunk of the evidence document, page, >=80% quote words. MRR/nDCG are over the displayed context order (graph chunks sit by their normalised score). Control `A0skip`: no edges, same seed packing as the graph arms (a seed that does not fit is skipped), so `A1p - A0skip` isolates the graph itself. Over-budget cases (group all, all arms/scopes/budgets; must be 0): 0.

Arms (edge types): `A0skip` none; `A1p` ['exception_of', 'expansion_modifies', 'explicit_ref', 'term_def']; `A1p_all` ['exception_of', 'expansion_modifies', 'explicit_ref', 'parent', 'term_def']; `ablp_ref_exp` ['expansion_modifies', 'explicit_ref']; `ablp_exception` ['exception_of']; `ablp_termdef` ['term_def']. Config fixed before the run: `experiments/p9_repeat.yaml`. **MAIN conclusion = dataset `control`; `dev` is diagnostics only** (the changes were motivated by dev questions).



Control reserve: 4 of 17 multi-evidence control questions are incomplete in A0skip: ctl_catan_02, ctl_catan_04, ctl_dominion_02, ctl_pandemic_03.

## P9 criterion (control, scope A, budget 2500, A1p vs A0skip, all-evidence recall)

**Verdict: не виконано.** Complex (17): A1p finds all evidence on 0 more questions and on 2 fewer (net -2; criterion: net >= 3). Fact (3): +0/-0 (net +0; must be >= 0).

- complex wins: -
- complex losses: ctl_wingspan_02, ctl_dominion_01
- fact wins: -
- fact losses: -

Other datasets / scopes / budgets:

- dev, scope A, budget 2500: не виконано (complex net +0 [+0/-0], fact net +0); complex wins -; losses -
- dev, scope A, budget 1500: проміжно (complex net +1 [+1/-0], fact net +0); complex wins ag_carcassonne_03; losses -
- dev, scope B, budget 2500: проміжно (complex net +1 [+1/-0], fact net +0); complex wins ag_wingspan_05; losses -
- dev, scope B, budget 1500: не виконано (complex net +0 [+0/-0], fact net +0); complex wins -; losses -
- control, scope A, budget 1500: не виконано (complex net +0 [+0/-0], fact net +0); complex wins -; losses -
- control, scope B, budget 2500: проміжно (complex net +1 [+1/-0], fact net +0); complex wins ctl_catan_03; losses -
- control, scope B, budget 1500: не виконано (complex net +0 [+0/-0], fact net +0); complex wins -; losses -

## Paired differences (all-evidence recall; wins/losses = number of questions)

| dataset | scope | budget | group | pair | n | all-evid diff [CI] | Recall diff [CI] | wins | losses |
|---|---|---|---|---|---|---|---|---|---|
| dev | A | 2500 | all | A1p-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | all | A1p_all-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | all | ablp_ref_exp-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | all | ablp_exception-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | all | ablp_termdef-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex (rule_exception+cross_ref+expansion) | A1p-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex (rule_exception+cross_ref+expansion) | A1p_all-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_ref_exp-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_exception-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_termdef-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | simple (fact) | A1p-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | simple (fact) | A1p_all-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | simple (fact) | ablp_ref_exp-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | simple (fact) | ablp_exception-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | simple (fact) | ablp_termdef-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex, without pandemic-on-the-brink scope | A1p-minus-A0skip | 33 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex, without pandemic-on-the-brink scope | A1p_all-minus-A0skip | 33 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex, without pandemic-on-the-brink scope | ablp_ref_exp-minus-A0skip | 33 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex, without pandemic-on-the-brink scope | ablp_exception-minus-A0skip | 33 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 2500 | complex, without pandemic-on-the-brink scope | ablp_termdef-minus-A0skip | 33 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | all | A1p-minus-A0skip | 67 | +0.015 [+0.000, +0.045] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | A | 1500 | all | A1p_all-minus-A0skip | 67 | +0.015 [+0.000, +0.045] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | A | 1500 | all | ablp_ref_exp-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | all | ablp_exception-minus-A0skip | 67 | +0.015 [+0.000, +0.045] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | A | 1500 | all | ablp_termdef-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | complex (rule_exception+cross_ref+expansion) | A1p-minus-A0skip | 35 | +0.029 [+0.000, +0.086] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | A | 1500 | complex (rule_exception+cross_ref+expansion) | A1p_all-minus-A0skip | 35 | +0.029 [+0.000, +0.086] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | A | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_ref_exp-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_exception-minus-A0skip | 35 | +0.029 [+0.000, +0.086] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | A | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_termdef-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | simple (fact) | A1p-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | simple (fact) | A1p_all-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | simple (fact) | ablp_ref_exp-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | simple (fact) | ablp_exception-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | simple (fact) | ablp_termdef-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | complex, without pandemic-on-the-brink scope | A1p-minus-A0skip | 33 | +0.030 [+0.000, +0.091] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | A | 1500 | complex, without pandemic-on-the-brink scope | A1p_all-minus-A0skip | 33 | +0.030 [+0.000, +0.091] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | A | 1500 | complex, without pandemic-on-the-brink scope | ablp_ref_exp-minus-A0skip | 33 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | A | 1500 | complex, without pandemic-on-the-brink scope | ablp_exception-minus-A0skip | 33 | +0.030 [+0.000, +0.091] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | A | 1500 | complex, without pandemic-on-the-brink scope | ablp_termdef-minus-A0skip | 33 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 2500 | all | A1p-minus-A0skip | 67 | +0.015 [+0.000, +0.045] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | all | A1p_all-minus-A0skip | 67 | +0.015 [+0.000, +0.045] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | all | ablp_ref_exp-minus-A0skip | 67 | +0.015 [+0.000, +0.045] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | all | ablp_exception-minus-A0skip | 67 | +0.015 [+0.000, +0.045] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | all | ablp_termdef-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 2500 | complex (rule_exception+cross_ref+expansion) | A1p-minus-A0skip | 35 | +0.029 [+0.000, +0.086] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | complex (rule_exception+cross_ref+expansion) | A1p_all-minus-A0skip | 35 | +0.029 [+0.000, +0.086] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_ref_exp-minus-A0skip | 35 | +0.029 [+0.000, +0.086] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_exception-minus-A0skip | 35 | +0.029 [+0.000, +0.086] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_termdef-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 2500 | simple (fact) | A1p-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 2500 | simple (fact) | A1p_all-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 2500 | simple (fact) | ablp_ref_exp-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 2500 | simple (fact) | ablp_exception-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 2500 | simple (fact) | ablp_termdef-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 2500 | complex, without pandemic-on-the-brink scope | A1p-minus-A0skip | 14 | +0.071 [+0.000, +0.214] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | complex, without pandemic-on-the-brink scope | A1p_all-minus-A0skip | 14 | +0.071 [+0.000, +0.214] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | complex, without pandemic-on-the-brink scope | ablp_ref_exp-minus-A0skip | 14 | +0.071 [+0.000, +0.214] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | complex, without pandemic-on-the-brink scope | ablp_exception-minus-A0skip | 14 | +0.071 [+0.000, +0.214] | +0.000 [+0.000, +0.000] | 1 | 0 |
| dev | B | 2500 | complex, without pandemic-on-the-brink scope | ablp_termdef-minus-A0skip | 14 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | all | A1p-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | all | A1p_all-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | all | ablp_ref_exp-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | all | ablp_exception-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | all | ablp_termdef-minus-A0skip | 67 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex (rule_exception+cross_ref+expansion) | A1p-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex (rule_exception+cross_ref+expansion) | A1p_all-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_ref_exp-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_exception-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_termdef-minus-A0skip | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | simple (fact) | A1p-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | simple (fact) | A1p_all-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | simple (fact) | ablp_ref_exp-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | simple (fact) | ablp_exception-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | simple (fact) | ablp_termdef-minus-A0skip | 22 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex, without pandemic-on-the-brink scope | A1p-minus-A0skip | 14 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex, without pandemic-on-the-brink scope | A1p_all-minus-A0skip | 14 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex, without pandemic-on-the-brink scope | ablp_ref_exp-minus-A0skip | 14 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex, without pandemic-on-the-brink scope | ablp_exception-minus-A0skip | 14 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| dev | B | 1500 | complex, without pandemic-on-the-brink scope | ablp_termdef-minus-A0skip | 14 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 2500 | all | A1p-minus-A0skip | 20 | -0.100 [-0.250, +0.000] | +0.000 [+0.000, +0.000] | 0 | 2 |
| control | A | 2500 | all | A1p_all-minus-A0skip | 20 | -0.100 [-0.250, +0.000] | +0.000 [+0.000, +0.000] | 0 | 2 |
| control | A | 2500 | all | ablp_ref_exp-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 2500 | all | ablp_exception-minus-A0skip | 20 | -0.050 [-0.150, +0.000] | +0.000 [+0.000, +0.000] | 0 | 1 |
| control | A | 2500 | all | ablp_termdef-minus-A0skip | 20 | -0.050 [-0.150, +0.000] | +0.000 [+0.000, +0.000] | 0 | 1 |
| control | A | 2500 | complex (rule_exception+cross_ref+expansion) | A1p-minus-A0skip | 17 | -0.118 [-0.294, +0.000] | +0.000 [+0.000, +0.000] | 0 | 2 |
| control | A | 2500 | complex (rule_exception+cross_ref+expansion) | A1p_all-minus-A0skip | 17 | -0.118 [-0.294, +0.000] | +0.000 [+0.000, +0.000] | 0 | 2 |
| control | A | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_ref_exp-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_exception-minus-A0skip | 17 | -0.059 [-0.176, +0.000] | +0.000 [+0.000, +0.000] | 0 | 1 |
| control | A | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_termdef-minus-A0skip | 17 | -0.059 [-0.176, +0.000] | +0.000 [+0.000, +0.000] | 0 | 1 |
| control | A | 2500 | simple (fact) | A1p-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 2500 | simple (fact) | A1p_all-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 2500 | simple (fact) | ablp_ref_exp-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 2500 | simple (fact) | ablp_exception-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 2500 | simple (fact) | ablp_termdef-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 2500 | complex, without pandemic-on-the-brink scope | A1p-minus-A0skip | 16 | -0.125 [-0.312, +0.000] | +0.000 [+0.000, +0.000] | 0 | 2 |
| control | A | 2500 | complex, without pandemic-on-the-brink scope | A1p_all-minus-A0skip | 16 | -0.125 [-0.312, +0.000] | +0.000 [+0.000, +0.000] | 0 | 2 |
| control | A | 2500 | complex, without pandemic-on-the-brink scope | ablp_ref_exp-minus-A0skip | 16 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 2500 | complex, without pandemic-on-the-brink scope | ablp_exception-minus-A0skip | 16 | -0.062 [-0.188, +0.000] | +0.000 [+0.000, +0.000] | 0 | 1 |
| control | A | 2500 | complex, without pandemic-on-the-brink scope | ablp_termdef-minus-A0skip | 16 | -0.062 [-0.188, +0.000] | +0.000 [+0.000, +0.000] | 0 | 1 |
| control | A | 1500 | all | A1p-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | all | A1p_all-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | all | ablp_ref_exp-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | all | ablp_exception-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | all | ablp_termdef-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex (rule_exception+cross_ref+expansion) | A1p-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex (rule_exception+cross_ref+expansion) | A1p_all-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_ref_exp-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_exception-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_termdef-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | simple (fact) | A1p-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | simple (fact) | A1p_all-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | simple (fact) | ablp_ref_exp-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | simple (fact) | ablp_exception-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | simple (fact) | ablp_termdef-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex, without pandemic-on-the-brink scope | A1p-minus-A0skip | 16 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex, without pandemic-on-the-brink scope | A1p_all-minus-A0skip | 16 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex, without pandemic-on-the-brink scope | ablp_ref_exp-minus-A0skip | 16 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex, without pandemic-on-the-brink scope | ablp_exception-minus-A0skip | 16 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | A | 1500 | complex, without pandemic-on-the-brink scope | ablp_termdef-minus-A0skip | 16 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | all | A1p-minus-A0skip | 20 | +0.050 [+0.000, +0.150] | +0.000 [+0.000, +0.000] | 1 | 0 |
| control | B | 2500 | all | A1p_all-minus-A0skip | 20 | +0.050 [+0.000, +0.150] | +0.000 [+0.000, +0.000] | 1 | 0 |
| control | B | 2500 | all | ablp_ref_exp-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | all | ablp_exception-minus-A0skip | 20 | +0.050 [+0.000, +0.150] | +0.000 [+0.000, +0.000] | 1 | 0 |
| control | B | 2500 | all | ablp_termdef-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | complex (rule_exception+cross_ref+expansion) | A1p-minus-A0skip | 17 | +0.059 [+0.000, +0.176] | +0.000 [+0.000, +0.000] | 1 | 0 |
| control | B | 2500 | complex (rule_exception+cross_ref+expansion) | A1p_all-minus-A0skip | 17 | +0.059 [+0.000, +0.176] | +0.000 [+0.000, +0.000] | 1 | 0 |
| control | B | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_ref_exp-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_exception-minus-A0skip | 17 | +0.059 [+0.000, +0.176] | +0.000 [+0.000, +0.000] | 1 | 0 |
| control | B | 2500 | complex (rule_exception+cross_ref+expansion) | ablp_termdef-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | simple (fact) | A1p-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | simple (fact) | A1p_all-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | simple (fact) | ablp_ref_exp-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | simple (fact) | ablp_exception-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | simple (fact) | ablp_termdef-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | complex, without pandemic-on-the-brink scope | A1p-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | complex, without pandemic-on-the-brink scope | A1p_all-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | complex, without pandemic-on-the-brink scope | ablp_ref_exp-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | complex, without pandemic-on-the-brink scope | ablp_exception-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 2500 | complex, without pandemic-on-the-brink scope | ablp_termdef-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | all | A1p-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | all | A1p_all-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | all | ablp_ref_exp-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | all | ablp_exception-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | all | ablp_termdef-minus-A0skip | 20 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex (rule_exception+cross_ref+expansion) | A1p-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex (rule_exception+cross_ref+expansion) | A1p_all-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_ref_exp-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_exception-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex (rule_exception+cross_ref+expansion) | ablp_termdef-minus-A0skip | 17 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | simple (fact) | A1p-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | simple (fact) | A1p_all-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | simple (fact) | ablp_ref_exp-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | simple (fact) | ablp_exception-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | simple (fact) | ablp_termdef-minus-A0skip | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex, without pandemic-on-the-brink scope | A1p-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex, without pandemic-on-the-brink scope | A1p_all-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex, without pandemic-on-the-brink scope | ablp_ref_exp-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex, without pandemic-on-the-brink scope | ablp_exception-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |
| control | B | 1500 | complex, without pandemic-on-the-brink scope | ablp_termdef-minus-A0skip | 6 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | 0 | 0 |

## Tables

#### [dev] scope A, budget 2500, group `all` (n=67)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.985 [0.955, 1.000] | 0.866 [0.776, 0.940] | 0.844 [0.775, 0.905] | 0.769 [0.709, 0.822] | 2470 (2497) | 2500 | 0 |
| A1p | 0.985 [0.955, 1.000] | 0.866 [0.776, 0.940] | 0.844 [0.775, 0.905] | 0.767 [0.707, 0.822] | 2457 (2497) | 2500 | 0 |
| A1p_all | 0.985 [0.955, 1.000] | 0.866 [0.776, 0.940] | 0.844 [0.775, 0.905] | 0.767 [0.707, 0.822] | 2462 (2497) | 2500 | 0 |
| ablp_ref_exp | 0.985 [0.955, 1.000] | 0.866 [0.776, 0.940] | 0.844 [0.775, 0.905] | 0.769 [0.709, 0.822] | 2466 (2498) | 2500 | 0 |
| ablp_exception | 0.985 [0.955, 1.000] | 0.866 [0.776, 0.940] | 0.844 [0.775, 0.905] | 0.767 [0.707, 0.821] | 2462 (2497) | 2500 | 0 |
| ablp_termdef | 0.985 [0.955, 1.000] | 0.866 [0.776, 0.940] | 0.844 [0.775, 0.905] | 0.769 [0.709, 0.822] | 2464 (2497) | 2500 | 0 |

#### [dev] scope A, budget 2500, group `en` (n=57)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.982 [0.947, 1.000] | 0.877 [0.789, 0.947] | 0.849 [0.775, 0.915] | 0.778 [0.716, 0.835] | 2468 (2497) | 2500 | 0 |
| A1p | 0.982 [0.947, 1.000] | 0.877 [0.789, 0.947] | 0.849 [0.775, 0.915] | 0.776 [0.713, 0.834] | 2455 (2497) | 2500 | 0 |
| A1p_all | 0.982 [0.947, 1.000] | 0.877 [0.789, 0.947] | 0.849 [0.775, 0.915] | 0.776 [0.713, 0.834] | 2460 (2497) | 2500 | 0 |
| ablp_ref_exp | 0.982 [0.947, 1.000] | 0.877 [0.789, 0.947] | 0.849 [0.775, 0.915] | 0.778 [0.716, 0.836] | 2464 (2498) | 2500 | 0 |
| ablp_exception | 0.982 [0.947, 1.000] | 0.877 [0.789, 0.947] | 0.849 [0.775, 0.915] | 0.776 [0.712, 0.834] | 2459 (2497) | 2500 | 0 |
| ablp_termdef | 0.982 [0.947, 1.000] | 0.877 [0.789, 0.947] | 0.849 [0.775, 0.915] | 0.778 [0.716, 0.835] | 2464 (2497) | 2500 | 0 |

#### [dev] scope A, budget 2500, group `uk` (n=10)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2480 (2492) | 2493 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2468 (2492) | 2493 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2468 (2492) | 2493 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2480 (2492) | 2493 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2480 (2492) | 2493 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2468 (2492) | 2493 | 0 |

#### [dev] scope A, budget 2500, group `qtype=fact` (n=22)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2465 (2497) | 2498 | 0 |
| A1p | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2452 (2497) | 2498 | 0 |
| A1p_all | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2455 (2497) | 2498 | 0 |
| ablp_ref_exp | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2469 (2498) | 2500 | 0 |
| ablp_exception | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2456 (2497) | 2498 | 0 |
| ablp_termdef | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2458 (2497) | 2498 | 0 |

#### [dev] scope A, budget 2500, group `qtype=rule_exception` (n=10)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.900 [0.700, 1.000] | 0.733 [0.567, 0.900] | 0.736 [0.648, 0.830] | 2473 (2499) | 2500 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.900 [0.700, 1.000] | 0.733 [0.567, 0.900] | 0.736 [0.648, 0.830] | 2466 (2498) | 2500 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.900 [0.700, 1.000] | 0.733 [0.567, 0.900] | 0.736 [0.648, 0.830] | 2462 (2492) | 2496 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.900 [0.700, 1.000] | 0.733 [0.567, 0.900] | 0.736 [0.648, 0.830] | 2473 (2499) | 2500 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.900 [0.700, 1.000] | 0.733 [0.567, 0.900] | 0.736 [0.648, 0.830] | 2473 (2499) | 2500 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.900 [0.700, 1.000] | 0.733 [0.567, 0.900] | 0.736 [0.648, 0.830] | 2466 (2498) | 2500 | 0 |

#### [dev] scope A, budget 2500, group `qtype=cross_ref` (n=12)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.750 [0.500, 1.000] | 0.903 [0.764, 1.000] | 0.797 [0.704, 0.888] | 2466 (2497) | 2500 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.750 [0.500, 1.000] | 0.903 [0.764, 1.000] | 0.789 [0.693, 0.884] | 2443 (2497) | 2500 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.750 [0.500, 1.000] | 0.903 [0.764, 1.000] | 0.789 [0.693, 0.884] | 2460 (2497) | 2500 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.750 [0.500, 1.000] | 0.903 [0.764, 1.000] | 0.799 [0.706, 0.890] | 2449 (2497) | 2500 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.750 [0.500, 1.000] | 0.903 [0.764, 1.000] | 0.787 [0.691, 0.880] | 2449 (2497) | 2500 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.750 [0.500, 1.000] | 0.903 [0.764, 1.000] | 0.797 [0.704, 0.888] | 2466 (2497) | 2500 | 0 |

#### [dev] scope A, budget 2500, group `qtype=expansion` (n=13)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.923 [0.769, 1.000] | 0.862 [0.700, 1.000] | 0.740 [0.624, 0.853] | 2471 (2495) | 2497 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.923 [0.769, 1.000] | 0.862 [0.700, 1.000] | 0.740 [0.624, 0.853] | 2461 (2495) | 2497 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.923 [0.769, 1.000] | 0.862 [0.700, 1.000] | 0.740 [0.624, 0.853] | 2468 (2495) | 2497 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.923 [0.769, 1.000] | 0.862 [0.700, 1.000] | 0.740 [0.624, 0.853] | 2459 (2495) | 2497 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.923 [0.769, 1.000] | 0.862 [0.700, 1.000] | 0.740 [0.624, 0.853] | 2461 (2495) | 2497 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.923 [0.769, 1.000] | 0.862 [0.700, 1.000] | 0.740 [0.624, 0.853] | 2471 (2495) | 2497 | 0 |

#### [dev] scope A, budget 2500, group `qtype=ukrainian` (n=10)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2480 (2492) | 2493 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2468 (2492) | 2493 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2468 (2492) | 2493 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2480 (2492) | 2493 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2480 (2492) | 2493 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] | 0.715 [0.568, 0.845] | 2468 (2492) | 2493 | 0 |

#### [dev] scope A, budget 2500, group `complex (rule_exception+cross_ref+expansion)` (n=35)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 0.839 [0.745, 0.924] | 0.758 [0.695, 0.819] | 2470 (2498) | 2500 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 0.839 [0.745, 0.924] | 0.756 [0.693, 0.817] | 2456 (2498) | 2500 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 0.839 [0.745, 0.924] | 0.756 [0.693, 0.817] | 2464 (2496) | 2500 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 0.839 [0.745, 0.924] | 0.759 [0.695, 0.820] | 2460 (2498) | 2500 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 0.839 [0.745, 0.924] | 0.755 [0.692, 0.816] | 2461 (2498) | 2500 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 0.839 [0.745, 0.924] | 0.758 [0.695, 0.819] | 2468 (2498) | 2500 | 0 |

#### [dev] scope A, budget 2500, group `simple (fact)` (n=22)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2465 (2497) | 2498 | 0 |
| A1p | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2452 (2497) | 2498 | 0 |
| A1p_all | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2455 (2497) | 2498 | 0 |
| ablp_ref_exp | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2469 (2498) | 2500 | 0 |
| ablp_exception | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2456 (2497) | 2498 | 0 |
| ablp_termdef | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 0.864 [0.750, 0.955] | 0.809 [0.684, 0.913] | 2458 (2497) | 2498 | 0 |

#### [dev] scope A, budget 2500, group `all, without pandemic-on-the-brink scope` (n=65)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.985 [0.954, 1.000] | 0.862 [0.769, 0.938] | 0.839 [0.773, 0.903] | 0.774 [0.719, 0.828] | 2469 (2497) | 2500 | 0 |
| A1p | 0.985 [0.954, 1.000] | 0.862 [0.769, 0.938] | 0.839 [0.773, 0.903] | 0.773 [0.718, 0.828] | 2456 (2497) | 2500 | 0 |
| A1p_all | 0.985 [0.954, 1.000] | 0.862 [0.769, 0.938] | 0.839 [0.773, 0.903] | 0.773 [0.718, 0.828] | 2461 (2497) | 2500 | 0 |
| ablp_ref_exp | 0.985 [0.954, 1.000] | 0.862 [0.769, 0.938] | 0.839 [0.773, 0.903] | 0.775 [0.719, 0.829] | 2465 (2498) | 2500 | 0 |
| ablp_exception | 0.985 [0.954, 1.000] | 0.862 [0.769, 0.938] | 0.839 [0.773, 0.903] | 0.772 [0.717, 0.827] | 2461 (2497) | 2500 | 0 |
| ablp_termdef | 0.985 [0.954, 1.000] | 0.862 [0.769, 0.938] | 0.839 [0.773, 0.903] | 0.774 [0.719, 0.828] | 2464 (2497) | 2500 | 0 |

#### [dev] scope A, budget 2500, group `complex, without pandemic-on-the-brink scope` (n=33)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.848 [0.697, 0.939] | 0.829 [0.735, 0.910] | 0.769 [0.703, 0.829] | 2469 (2498) | 2500 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.848 [0.697, 0.939] | 0.829 [0.735, 0.910] | 0.766 [0.700, 0.828] | 2454 (2498) | 2500 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.848 [0.697, 0.939] | 0.829 [0.735, 0.910] | 0.766 [0.700, 0.828] | 2462 (2495) | 2500 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.848 [0.697, 0.939] | 0.829 [0.735, 0.910] | 0.770 [0.704, 0.831] | 2458 (2498) | 2500 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.848 [0.697, 0.939] | 0.829 [0.735, 0.910] | 0.765 [0.700, 0.827] | 2459 (2498) | 2500 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.848 [0.697, 0.939] | 0.829 [0.735, 0.910] | 0.769 [0.703, 0.829] | 2466 (2498) | 2500 | 0 |

#### [dev] scope A, budget 2500, group `only pandemic-on-the-brink scope (no edges)` (n=2)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.587 [0.469, 0.704] | 2488 (2496) | 2497 | 0 |
| A1p | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.587 [0.469, 0.704] | 2488 (2496) | 2497 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.587 [0.469, 0.704] | 2488 (2496) | 2497 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.587 [0.469, 0.704] | 2488 (2496) | 2497 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.587 [0.469, 0.704] | 2488 (2496) | 2497 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.587 [0.469, 0.704] | 2488 (2496) | 2497 | 0 |

#### [dev] scope A, budget 1500, group `all` (n=67)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.955 [0.896, 1.000] | 0.776 [0.672, 0.866] | 0.838 [0.764, 0.903] | 0.745 [0.676, 0.808] | 1464 (1498) | 1500 | 0 |
| A1p | 0.955 [0.896, 1.000] | 0.791 [0.687, 0.881] | 0.838 [0.764, 0.903] | 0.748 [0.678, 0.809] | 1463 (1498) | 1500 | 0 |
| A1p_all | 0.955 [0.896, 1.000] | 0.791 [0.687, 0.881] | 0.838 [0.764, 0.903] | 0.748 [0.678, 0.809] | 1464 (1497) | 1500 | 0 |
| ablp_ref_exp | 0.955 [0.896, 1.000] | 0.776 [0.672, 0.866] | 0.838 [0.764, 0.903] | 0.745 [0.677, 0.808] | 1463 (1498) | 1500 | 0 |
| ablp_exception | 0.955 [0.896, 1.000] | 0.791 [0.687, 0.881] | 0.838 [0.764, 0.903] | 0.747 [0.678, 0.809] | 1464 (1498) | 1500 | 0 |
| ablp_termdef | 0.955 [0.896, 1.000] | 0.776 [0.672, 0.866] | 0.838 [0.764, 0.903] | 0.745 [0.676, 0.808] | 1464 (1498) | 1500 | 0 |

#### [dev] scope A, budget 1500, group `complex (rule_exception+cross_ref+expansion)` (n=35)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.971 [0.914, 1.000] | 0.771 [0.629, 0.914] | 0.833 [0.733, 0.924] | 0.730 [0.650, 0.808] | 1464 (1499) | 1500 | 0 |
| A1p | 0.971 [0.914, 1.000] | 0.800 [0.657, 0.914] | 0.833 [0.733, 0.924] | 0.736 [0.655, 0.811] | 1462 (1499) | 1500 | 0 |
| A1p_all | 0.971 [0.914, 1.000] | 0.800 [0.657, 0.914] | 0.833 [0.733, 0.924] | 0.736 [0.655, 0.811] | 1464 (1493) | 1500 | 0 |
| ablp_ref_exp | 0.971 [0.914, 1.000] | 0.771 [0.629, 0.914] | 0.833 [0.733, 0.924] | 0.731 [0.650, 0.808] | 1463 (1499) | 1500 | 0 |
| ablp_exception | 0.971 [0.914, 1.000] | 0.800 [0.657, 0.914] | 0.833 [0.733, 0.924] | 0.735 [0.655, 0.810] | 1462 (1499) | 1500 | 0 |
| ablp_termdef | 0.971 [0.914, 1.000] | 0.771 [0.629, 0.914] | 0.833 [0.733, 0.924] | 0.730 [0.650, 0.808] | 1464 (1499) | 1500 | 0 |

#### [dev] scope A, budget 1500, group `simple (fact)` (n=22)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.864 [0.750, 0.955] | 0.801 [0.676, 0.909] | 1463 (1498) | 1500 | 0 |
| A1p | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.864 [0.750, 0.955] | 0.801 [0.676, 0.909] | 1463 (1498) | 1500 | 0 |
| A1p_all | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.864 [0.750, 0.955] | 0.801 [0.676, 0.909] | 1463 (1498) | 1500 | 0 |
| ablp_ref_exp | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.864 [0.750, 0.955] | 0.801 [0.676, 0.909] | 1463 (1498) | 1500 | 0 |
| ablp_exception | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.864 [0.750, 0.955] | 0.801 [0.676, 0.909] | 1463 (1498) | 1500 | 0 |
| ablp_termdef | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.864 [0.750, 0.955] | 0.801 [0.676, 0.909] | 1463 (1498) | 1500 | 0 |

#### [dev] scope B, budget 2500, group `all` (n=67)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.985 [0.955, 1.000] | 0.791 [0.687, 0.881] | 0.772 [0.694, 0.845] | 0.696 [0.637, 0.753] | 2470 (2498) | 2500 | 0 |
| A1p | 0.985 [0.955, 1.000] | 0.806 [0.701, 0.896] | 0.772 [0.694, 0.845] | 0.697 [0.638, 0.755] | 2466 (2498) | 2500 | 0 |
| A1p_all | 0.985 [0.955, 1.000] | 0.806 [0.701, 0.896] | 0.772 [0.694, 0.845] | 0.697 [0.638, 0.755] | 2469 (2498) | 2500 | 0 |
| ablp_ref_exp | 0.985 [0.955, 1.000] | 0.806 [0.701, 0.896] | 0.772 [0.694, 0.845] | 0.699 [0.640, 0.756] | 2468 (2498) | 2500 | 0 |
| ablp_exception | 0.985 [0.955, 1.000] | 0.806 [0.701, 0.896] | 0.772 [0.694, 0.845] | 0.697 [0.638, 0.755] | 2466 (2498) | 2500 | 0 |
| ablp_termdef | 0.985 [0.955, 1.000] | 0.791 [0.687, 0.881] | 0.772 [0.694, 0.845] | 0.696 [0.637, 0.753] | 2470 (2498) | 2500 | 0 |

#### [dev] scope B, budget 2500, group `complex (rule_exception+cross_ref+expansion)` (n=35)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.800 [0.657, 0.914] | 0.776 [0.662, 0.879] | 0.689 [0.619, 0.761] | 2473 (2497) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.829 [0.686, 0.943] | 0.776 [0.662, 0.879] | 0.691 [0.620, 0.762] | 2468 (2497) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.829 [0.686, 0.943] | 0.776 [0.662, 0.879] | 0.691 [0.620, 0.762] | 2475 (2498) | 2500 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.829 [0.686, 0.943] | 0.776 [0.662, 0.879] | 0.695 [0.624, 0.765] | 2469 (2497) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.829 [0.686, 0.943] | 0.776 [0.662, 0.879] | 0.691 [0.620, 0.762] | 2469 (2497) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.800 [0.657, 0.914] | 0.776 [0.662, 0.879] | 0.689 [0.619, 0.761] | 2473 (2497) | 2499 | 0 |

#### [dev] scope B, budget 2500, group `simple (fact)` (n=22)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 2471 (2498) | 2500 | 0 |
| A1p | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 2464 (2498) | 2500 | 0 |
| A1p_all | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 2464 (2498) | 2500 | 0 |
| ablp_ref_exp | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 2471 (2498) | 2500 | 0 |
| ablp_exception | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 2463 (2498) | 2500 | 0 |
| ablp_termdef | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 2471 (2498) | 2500 | 0 |

#### [dev] scope B, budget 1500, group `all` (n=67)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.955 [0.896, 1.000] | 0.701 [0.597, 0.806] | 0.766 [0.684, 0.844] | 0.671 [0.601, 0.736] | 1467 (1498) | 1500 | 0 |
| A1p | 0.955 [0.896, 1.000] | 0.701 [0.597, 0.806] | 0.766 [0.684, 0.844] | 0.671 [0.601, 0.736] | 1466 (1498) | 1500 | 0 |
| A1p_all | 0.955 [0.896, 1.000] | 0.701 [0.597, 0.806] | 0.766 [0.684, 0.844] | 0.671 [0.601, 0.736] | 1467 (1498) | 1500 | 0 |
| ablp_ref_exp | 0.955 [0.896, 1.000] | 0.701 [0.597, 0.806] | 0.766 [0.684, 0.844] | 0.671 [0.601, 0.736] | 1467 (1498) | 1500 | 0 |
| ablp_exception | 0.955 [0.896, 1.000] | 0.701 [0.597, 0.806] | 0.766 [0.684, 0.844] | 0.671 [0.601, 0.736] | 1464 (1498) | 1500 | 0 |
| ablp_termdef | 0.955 [0.896, 1.000] | 0.701 [0.597, 0.806] | 0.766 [0.684, 0.844] | 0.671 [0.601, 0.736] | 1467 (1498) | 1500 | 0 |

#### [dev] scope B, budget 1500, group `complex (rule_exception+cross_ref+expansion)` (n=35)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.971 [0.914, 1.000] | 0.657 [0.486, 0.800] | 0.771 [0.652, 0.876] | 0.652 [0.566, 0.739] | 1468 (1499) | 1500 | 0 |
| A1p | 0.971 [0.914, 1.000] | 0.657 [0.486, 0.800] | 0.771 [0.652, 0.876] | 0.652 [0.566, 0.739] | 1468 (1499) | 1500 | 0 |
| A1p_all | 0.971 [0.914, 1.000] | 0.657 [0.486, 0.800] | 0.771 [0.652, 0.876] | 0.652 [0.566, 0.739] | 1469 (1499) | 1500 | 0 |
| ablp_ref_exp | 0.971 [0.914, 1.000] | 0.657 [0.486, 0.800] | 0.771 [0.652, 0.876] | 0.652 [0.566, 0.739] | 1468 (1499) | 1500 | 0 |
| ablp_exception | 0.971 [0.914, 1.000] | 0.657 [0.486, 0.800] | 0.771 [0.652, 0.876] | 0.652 [0.566, 0.739] | 1468 (1499) | 1500 | 0 |
| ablp_termdef | 0.971 [0.914, 1.000] | 0.657 [0.486, 0.800] | 0.771 [0.652, 0.876] | 0.652 [0.566, 0.739] | 1468 (1499) | 1500 | 0 |

#### [dev] scope B, budget 1500, group `simple (fact)` (n=22)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 1466 (1495) | 1496 | 0 |
| A1p | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 1465 (1496) | 1497 | 0 |
| A1p_all | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 1465 (1496) | 1497 | 0 |
| ablp_ref_exp | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 1466 (1495) | 1496 | 0 |
| ablp_exception | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 1457 (1496) | 1497 | 0 |
| ablp_termdef | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 0.752 [0.615, 0.879] | 0.721 [0.597, 0.835] | 1466 (1495) | 1496 | 0 |

#### [control] scope A, budget 2500, group `all` (n=20)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.800 [0.600, 0.950] | 0.875 [0.762, 0.975] | 0.759 [0.659, 0.852] | 2466 (2499) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.700 [0.500, 0.900] | 0.875 [0.762, 0.975] | 0.743 [0.641, 0.840] | 2470 (2499) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.700 [0.500, 0.900] | 0.875 [0.762, 0.975] | 0.743 [0.641, 0.840] | 2472 (2499) | 2499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.800 [0.600, 0.950] | 0.875 [0.762, 0.975] | 0.759 [0.659, 0.852] | 2464 (2499) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.750 [0.550, 0.900] | 0.875 [0.762, 0.975] | 0.752 [0.649, 0.847] | 2466 (2499) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.750 [0.550, 0.901] | 0.875 [0.762, 0.975] | 0.749 [0.651, 0.844] | 2466 (2499) | 2499 | 0 |

#### [control] scope A, budget 2500, group `en` (n=16)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.750 [0.562, 0.938] | 0.844 [0.703, 0.969] | 0.728 [0.617, 0.828] | 2462 (2498) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.625 [0.375, 0.812] | 0.844 [0.703, 0.969] | 0.708 [0.590, 0.810] | 2467 (2498) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.625 [0.375, 0.812] | 0.844 [0.703, 0.969] | 0.708 [0.590, 0.810] | 2470 (2498) | 2499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.750 [0.562, 0.938] | 0.844 [0.703, 0.969] | 0.728 [0.617, 0.828] | 2460 (2499) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.688 [0.438, 0.875] | 0.844 [0.703, 0.969] | 0.720 [0.607, 0.823] | 2462 (2498) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.688 [0.438, 0.875] | 0.844 [0.703, 0.969] | 0.716 [0.603, 0.816] | 2462 (2498) | 2499 | 0 |

#### [control] scope A, budget 2500, group `uk` (n=4)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.880 [0.754, 1.000] | 2480 (2498) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.880 [0.754, 1.000] | 2480 (2498) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.880 [0.754, 1.000] | 2480 (2498) | 2499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.880 [0.754, 1.000] | 2480 (2498) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.880 [0.754, 1.000] | 2480 (2498) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.880 [0.754, 1.000] | 2480 (2498) | 2499 | 0 |

#### [control] scope A, budget 2500, group `qtype=fact` (n=3)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |

#### [control] scope A, budget 2500, group `qtype=rule_exception` (n=7)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.857 [0.571, 1.000] | 0.821 [0.607, 1.000] | 0.785 [0.592, 0.934] | 2477 (2498) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.714 [0.425, 1.000] | 0.821 [0.607, 1.000] | 0.759 [0.561, 0.921] | 2474 (2498) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.714 [0.425, 1.000] | 0.821 [0.607, 1.000] | 0.759 [0.561, 0.921] | 2472 (2498) | 2499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.857 [0.571, 1.000] | 0.821 [0.607, 1.000] | 0.785 [0.592, 0.934] | 2473 (2497) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.857 [0.571, 1.000] | 0.821 [0.607, 1.000] | 0.785 [0.592, 0.934] | 2477 (2498) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.714 [0.425, 1.000] | 0.821 [0.607, 1.000] | 0.759 [0.561, 0.921] | 2477 (2498) | 2499 | 0 |

#### [control] scope A, budget 2500, group `qtype=cross_ref` (n=5)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.600 [0.200, 1.000] | 0.900 [0.700, 1.000] | 0.660 [0.575, 0.762] | 2462 (2484) | 2487 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.400 [0.000, 0.800] | 0.900 [0.700, 1.000] | 0.633 [0.527, 0.757] | 2466 (2486) | 2487 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.400 [0.000, 0.800] | 0.900 [0.700, 1.000] | 0.633 [0.527, 0.757] | 2479 (2486) | 2487 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.600 [0.200, 1.000] | 0.900 [0.700, 1.000] | 0.660 [0.575, 0.762] | 2443 (2497) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.400 [0.000, 0.800] | 0.900 [0.700, 1.000] | 0.633 [0.527, 0.757] | 2462 (2484) | 2487 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.600 [0.200, 1.000] | 0.900 [0.700, 1.000] | 0.660 [0.575, 0.762] | 2462 (2484) | 2487 | 0 |

#### [control] scope A, budget 2500, group `qtype=expansion` (n=5)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.800 [0.400, 1.000] | 0.850 [0.550, 1.000] | 0.675 [0.465, 0.830] | 2440 (2485) | 2497 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.800 [0.400, 1.000] | 0.850 [0.550, 1.000] | 0.675 [0.465, 0.830] | 2456 (2497) | 2497 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.800 [0.400, 1.000] | 0.850 [0.550, 1.000] | 0.675 [0.465, 0.830] | 2456 (2497) | 2497 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.800 [0.400, 1.000] | 0.850 [0.550, 1.000] | 0.675 [0.465, 0.830] | 2456 (2497) | 2497 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.800 [0.400, 1.000] | 0.850 [0.550, 1.000] | 0.675 [0.465, 0.830] | 2440 (2485) | 2497 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.800 [0.400, 1.000] | 0.850 [0.550, 1.000] | 0.675 [0.465, 0.830] | 2440 (2485) | 2497 | 0 |

#### [control] scope A, budget 2500, group `complex (rule_exception+cross_ref+expansion)` (n=17)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.765 [0.529, 0.941] | 0.853 [0.706, 0.971] | 0.716 [0.611, 0.811] | 2462 (2497) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.647 [0.412, 0.882] | 0.853 [0.706, 0.971] | 0.697 [0.593, 0.796] | 2466 (2497) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.647 [0.412, 0.882] | 0.853 [0.706, 0.971] | 0.697 [0.593, 0.796] | 2469 (2497) | 2499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.765 [0.529, 0.941] | 0.853 [0.706, 0.971] | 0.716 [0.611, 0.811] | 2459 (2499) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.706 [0.471, 0.882] | 0.853 [0.706, 0.971] | 0.708 [0.602, 0.806] | 2461 (2497) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.706 [0.471, 0.882] | 0.853 [0.706, 0.971] | 0.705 [0.602, 0.800] | 2462 (2497) | 2499 | 0 |

#### [control] scope A, budget 2500, group `simple (fact)` (n=3)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2489 (2498) | 2499 | 0 |

#### [control] scope A, budget 2500, group `all, without pandemic-on-the-brink scope` (n=19)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.789 [0.579, 0.947] | 0.868 [0.737, 0.974] | 0.752 [0.649, 0.848] | 2468 (2499) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.684 [0.474, 0.895] | 0.868 [0.737, 0.974] | 0.736 [0.631, 0.836] | 2472 (2499) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.684 [0.474, 0.895] | 0.868 [0.737, 0.974] | 0.736 [0.631, 0.836] | 2475 (2499) | 2499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.789 [0.579, 0.947] | 0.868 [0.737, 0.974] | 0.752 [0.649, 0.848] | 2466 (2499) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.737 [0.526, 0.947] | 0.868 [0.737, 0.974] | 0.745 [0.640, 0.845] | 2468 (2499) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.737 [0.526, 0.895] | 0.868 [0.737, 0.974] | 0.743 [0.639, 0.841] | 2468 (2499) | 2499 | 0 |

#### [control] scope A, budget 2500, group `complex, without pandemic-on-the-brink scope` (n=16)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.750 [0.500, 0.938] | 0.844 [0.703, 0.969] | 0.706 [0.593, 0.810] | 2464 (2498) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.625 [0.375, 0.875] | 0.844 [0.703, 0.969] | 0.686 [0.574, 0.795] | 2469 (2498) | 2499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.625 [0.375, 0.875] | 0.844 [0.703, 0.969] | 0.686 [0.574, 0.795] | 2472 (2498) | 2499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.750 [0.500, 0.938] | 0.844 [0.703, 0.969] | 0.706 [0.593, 0.810] | 2462 (2499) | 2499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.688 [0.438, 0.877] | 0.844 [0.703, 0.969] | 0.698 [0.583, 0.806] | 2464 (2498) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.688 [0.438, 0.875] | 0.844 [0.703, 0.969] | 0.694 [0.584, 0.799] | 2464 (2498) | 2499 | 0 |

#### [control] scope A, budget 2500, group `only pandemic-on-the-brink scope (no edges)` (n=1)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.877 [0.877, 0.877] | 2422 (2422) | 2422 | 0 |
| A1p | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.877 [0.877, 0.877] | 2422 (2422) | 2422 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.877 [0.877, 0.877] | 2422 (2422) | 2422 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.877 [0.877, 0.877] | 2422 (2422) | 2422 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.877 [0.877, 0.877] | 2422 (2422) | 2422 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.877 [0.877, 0.877] | 2422 (2422) | 2422 | 0 |

#### [control] scope A, budget 1500, group `all` (n=20)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 0.875 [0.762, 0.975] | 0.733 [0.630, 0.829] | 1471 (1495) | 1497 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 0.875 [0.762, 0.975] | 0.733 [0.630, 0.829] | 1471 (1495) | 1497 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 0.875 [0.762, 0.975] | 0.733 [0.630, 0.829] | 1471 (1494) | 1495 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 0.875 [0.762, 0.975] | 0.733 [0.630, 0.829] | 1471 (1495) | 1497 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 0.875 [0.762, 0.975] | 0.733 [0.630, 0.829] | 1471 (1495) | 1497 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 0.875 [0.762, 0.975] | 0.733 [0.630, 0.829] | 1471 (1495) | 1497 | 0 |

#### [control] scope A, budget 1500, group `complex (rule_exception+cross_ref+expansion)` (n=17)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 0.853 [0.706, 0.971] | 0.686 [0.582, 0.787] | 1468 (1495) | 1497 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 0.853 [0.706, 0.971] | 0.686 [0.582, 0.787] | 1468 (1495) | 1497 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 0.853 [0.706, 0.971] | 0.686 [0.582, 0.787] | 1467 (1489) | 1494 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 0.853 [0.706, 0.971] | 0.686 [0.582, 0.787] | 1468 (1495) | 1497 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 0.853 [0.706, 0.971] | 0.686 [0.582, 0.787] | 1468 (1495) | 1497 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 0.853 [0.706, 0.971] | 0.686 [0.582, 0.787] | 1468 (1495) | 1497 | 0 |

#### [control] scope A, budget 1500, group `simple (fact)` (n=3)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1490 (1494) | 1495 | 0 |
| A1p | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1490 (1494) | 1495 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1490 (1494) | 1495 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1490 (1494) | 1495 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1490 (1494) | 1495 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1490 (1494) | 1495 | 0 |

#### [control] scope B, budget 2500, group `all` (n=20)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 0.806 [0.662, 0.927] | 0.676 [0.564, 0.787] | 2457 (2497) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.700 [0.500, 0.900] | 0.806 [0.662, 0.927] | 0.684 [0.576, 0.793] | 2461 (2500) | 2500 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.700 [0.500, 0.900] | 0.806 [0.662, 0.927] | 0.684 [0.576, 0.793] | 2469 (2500) | 2500 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 0.806 [0.662, 0.927] | 0.676 [0.564, 0.787] | 2464 (2500) | 2500 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.700 [0.500, 0.900] | 0.806 [0.662, 0.927] | 0.684 [0.576, 0.793] | 2453 (2497) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 0.806 [0.662, 0.927] | 0.676 [0.564, 0.787] | 2457 (2497) | 2499 | 0 |

#### [control] scope B, budget 2500, group `complex (rule_exception+cross_ref+expansion)` (n=17)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 0.772 [0.620, 0.912] | 0.619 [0.511, 0.734] | 2460 (2497) | 2499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.647 [0.412, 0.882] | 0.772 [0.620, 0.912] | 0.629 [0.524, 0.738] | 2460 (2499) | 2500 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.647 [0.412, 0.882] | 0.772 [0.620, 0.912] | 0.629 [0.524, 0.738] | 2470 (2499) | 2500 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 0.772 [0.620, 0.912] | 0.619 [0.511, 0.734] | 2464 (2499) | 2500 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.647 [0.412, 0.882] | 0.772 [0.620, 0.912] | 0.629 [0.524, 0.738] | 2456 (2497) | 2499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 0.772 [0.620, 0.912] | 0.619 [0.511, 0.734] | 2460 (2497) | 2499 | 0 |

#### [control] scope B, budget 2500, group `simple (fact)` (n=3)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2439 (2478) | 2485 | 0 |
| A1p | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2466 (2498) | 2500 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2466 (2498) | 2500 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2466 (2498) | 2500 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2439 (2478) | 2485 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2439 (2478) | 2485 | 0 |

#### [control] scope B, budget 1500, group `all` (n=20)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.600 [0.399, 0.800] | 0.806 [0.662, 0.927] | 0.667 [0.555, 0.776] | 1468 (1497) | 1499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.600 [0.399, 0.800] | 0.806 [0.662, 0.927] | 0.667 [0.555, 0.776] | 1467 (1497) | 1499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.600 [0.399, 0.800] | 0.806 [0.662, 0.927] | 0.667 [0.555, 0.776] | 1467 (1497) | 1499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.600 [0.399, 0.800] | 0.806 [0.662, 0.927] | 0.667 [0.555, 0.776] | 1467 (1497) | 1499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.600 [0.399, 0.800] | 0.806 [0.662, 0.927] | 0.667 [0.555, 0.776] | 1468 (1497) | 1499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.600 [0.399, 0.800] | 0.806 [0.662, 0.927] | 0.667 [0.555, 0.776] | 1468 (1497) | 1499 | 0 |

#### [control] scope B, budget 1500, group `complex (rule_exception+cross_ref+expansion)` (n=17)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 0.529 [0.294, 0.765] | 0.772 [0.620, 0.912] | 0.608 [0.500, 0.720] | 1464 (1495) | 1497 | 0 |
| A1p | 1.000 [1.000, 1.000] | 0.529 [0.294, 0.765] | 0.772 [0.620, 0.912] | 0.608 [0.500, 0.720] | 1464 (1495) | 1497 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 0.529 [0.294, 0.765] | 0.772 [0.620, 0.912] | 0.608 [0.500, 0.720] | 1464 (1495) | 1497 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 0.529 [0.294, 0.765] | 0.772 [0.620, 0.912] | 0.608 [0.500, 0.720] | 1464 (1495) | 1497 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 0.529 [0.294, 0.765] | 0.772 [0.620, 0.912] | 0.608 [0.500, 0.720] | 1464 (1495) | 1497 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 0.529 [0.294, 0.765] | 0.772 [0.620, 0.912] | 0.608 [0.500, 0.720] | 1464 (1495) | 1497 | 0 |

#### [control] scope B, budget 1500, group `simple (fact)` (n=3)

| arm | Recall | all-evidence | MRR | nDCG | tokens mean (p95) | max | over budget |
|---|---|---|---|---|---|---|---|
| A0skip | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1490 (1498) | 1499 | 0 |
| A1p | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1486 (1497) | 1499 | 0 |
| A1p_all | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1486 (1497) | 1499 | 0 |
| ablp_ref_exp | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1486 (1497) | 1499 | 0 |
| ablp_exception | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1490 (1498) | 1499 | 0 |
| ablp_termdef | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1490 (1498) | 1499 | 0 |


Runtime: 39 s, device=cuda. Wins/losses by question id: results.jsonl (records `paired`, `verdict`).

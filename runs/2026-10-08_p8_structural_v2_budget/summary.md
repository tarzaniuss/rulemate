# P8 stage `structural_v2_budget`

Questions with evidence: 67 (unanswerable/without evidence skipped; 0 dropped for missing documents). Documents indexed: 19. Parser blocks: `runs/2026-10-07_parse_pymupdf_layout/blocks`. Hit = chunk of ev.document_id, page and >=80% quote words (evidence_check.chunk_hits). Rank metrics use the top-10 list (MRR@10). Brackets = bootstrap 95% CI (2000 resamples, seed 0). Scope A = Question.scope (main), B = all documents of the game. Tokens = est_tokens (words/0.75).


## Recommendation

No recommendation printed for this stage (conclusion on v2 is the evaluator's).

## structural vs structural_v2 at equal budget (embedding `bge-m3`, indexing `hybrid`, reranker `bge-reranker-v2-m3`, context `none`)

Same budget = same k, or same token budget with whole chunks (tokens per query are reported because chunks of the two methods have different sizes). No automatic conclusion about v2 is drawn here.

### Scope A, group `all` (n=67)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|k3 | 0.955 [0.896, 1.000] | 0.627 [0.507, 0.731] | 716 (p95 980) | 3.00 |
| structural_v2\|k3 | 0.985 [0.955, 1.000] | 0.612 [0.493, 0.716] | 663 (p95 978) | 3.00 |
| structural\|k5 | 0.985 [0.955, 1.000] | 0.776 [0.672, 0.866] | 1190 (p95 1593) | 5.00 |
| structural_v2\|k5 | 0.985 [0.955, 1.000] | 0.821 [0.731, 0.910] | 1110 (p95 1591) | 5.00 |
| structural\|k8 | 0.985 [0.955, 1.000] | 0.821 [0.716, 0.910] | 1900 (p95 2483) | 8.00 |
| structural_v2\|k8 | 0.985 [0.955, 1.000] | 0.836 [0.746, 0.925] | 1734 (p95 2459) | 8.00 |
| structural\|tok1000 | 0.955 [0.896, 1.000] | 0.687 [0.582, 0.791] | 865 (p95 978) | 3.85 |
| structural_v2\|tok1000 | 0.970 [0.925, 1.000] | 0.776 [0.672, 0.866] | 881 (p95 983) | 4.33 |
| structural\|tok1500 | 0.955 [0.896, 1.000] | 0.776 [0.672, 0.866] | 1375 (p95 1493) | 5.96 |
| structural_v2\|tok1500 | 0.985 [0.955, 1.000] | 0.836 [0.746, 0.925] | 1353 (p95 1481) | 6.57 |
| structural\|tok2500 | 0.985 [0.955, 1.000] | 0.851 [0.761, 0.925] | 2394 (p95 2496) | 10.42 |
| structural_v2\|tok2500 | 0.985 [0.955, 1.000] | 0.866 [0.776, 0.940] | 2386 (p95 2495) | 11.72 |

### Scope A, group `simple (fact)` (n=22)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|k3 | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 681 (p95 918) | 3.00 |
| structural_v2\|k3 | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 601 (p95 889) | 3.00 |
| structural\|k5 | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 1141 (p95 1460) | 5.00 |
| structural_v2\|k5 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 1070 (p95 1504) | 5.00 |
| structural\|k8 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 1846 (p95 2188) | 8.00 |
| structural_v2\|k8 | 0.955 [0.864, 1.000] | 0.955 [0.864, 1.000] | 1700 (p95 2115) | 8.00 |
| structural\|tok1000 | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 863 (p95 944) | 3.95 |
| structural_v2\|tok1000 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 858 (p95 960) | 4.27 |
| structural\|tok1500 | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 1373 (p95 1498) | 6.09 |
| structural_v2\|tok1500 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 1337 (p95 1488) | 6.45 |
| structural\|tok2500 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 2363 (p95 2495) | 10.50 |
| structural_v2\|tok2500 | 0.955 [0.864, 1.000] | 0.955 [0.864, 1.000] | 2373 (p95 2490) | 11.64 |

### Scope A, group `complex (exception/cross_ref/expansion)` (n=35)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|k3 | 0.971 [0.914, 1.000] | 0.571 [0.400, 0.743] | 735 (p95 989) | 3.00 |
| structural_v2\|k3 | 1.000 [1.000, 1.000] | 0.514 [0.343, 0.686] | 689 (p95 984) | 3.00 |
| structural\|k5 | 1.000 [1.000, 1.000] | 0.771 [0.629, 0.914] | 1227 (p95 1618) | 5.00 |
| structural_v2\|k5 | 1.000 [1.000, 1.000] | 0.829 [0.686, 0.943] | 1141 (p95 1628) | 5.00 |
| structural\|k8 | 1.000 [1.000, 1.000] | 0.829 [0.686, 0.943] | 1951 (p95 2506) | 8.00 |
| structural_v2\|k8 | 1.000 [1.000, 1.000] | 0.829 [0.686, 0.943] | 1756 (p95 2472) | 8.00 |
| structural\|tok1000 | 0.971 [0.914, 1.000] | 0.657 [0.486, 0.800] | 866 (p95 979) | 3.74 |
| structural_v2\|tok1000 | 1.000 [1.000, 1.000] | 0.800 [0.657, 0.914] | 903 (p95 987) | 4.40 |
| structural\|tok1500 | 0.971 [0.914, 1.000] | 0.771 [0.629, 0.914] | 1373 (p95 1485) | 5.83 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.829 [0.686, 0.943] | 1362 (p95 1480) | 6.54 |
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 2397 (p95 2496) | 10.23 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 2382 (p95 2492) | 11.74 |

### Scope B, group `all` (n=67)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|k3 | 0.866 [0.776, 0.940] | 0.478 [0.358, 0.597] | 713 (p95 995) | 3.00 |
| structural_v2\|k3 | 0.896 [0.821, 0.955] | 0.478 [0.358, 0.597] | 648 (p95 995) | 3.00 |
| structural\|k5 | 0.955 [0.896, 1.000] | 0.612 [0.493, 0.731] | 1204 (p95 1631) | 5.00 |
| structural_v2\|k5 | 0.970 [0.925, 1.000] | 0.672 [0.567, 0.776] | 1076 (p95 1614) | 5.00 |
| structural\|k8 | 0.985 [0.955, 1.000] | 0.746 [0.642, 0.851] | 1897 (p95 2507) | 8.00 |
| structural_v2\|k8 | 0.970 [0.925, 1.000] | 0.746 [0.642, 0.836] | 1683 (p95 2487) | 8.00 |
| structural\|tok1000 | 0.896 [0.806, 0.955] | 0.522 [0.403, 0.642] | 877 (p95 993) | 3.87 |
| structural_v2\|tok1000 | 0.925 [0.851, 0.985] | 0.612 [0.493, 0.731] | 884 (p95 990) | 4.55 |
| structural\|tok1500 | 0.955 [0.896, 1.000] | 0.701 [0.597, 0.806] | 1359 (p95 1484) | 5.90 |
| structural_v2\|tok1500 | 0.970 [0.925, 1.000] | 0.731 [0.627, 0.836] | 1370 (p95 1482) | 7.07 |
| structural\|tok2500 | 0.985 [0.955, 1.000] | 0.776 [0.672, 0.866] | 2366 (p95 2487) | 10.55 |
| structural_v2\|tok2500 | 0.985 [0.955, 1.000] | 0.851 [0.761, 0.925] | 2371 (p95 2494) | 12.15 |

### Scope B, group `simple (fact)` (n=22)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|k3 | 0.909 [0.773, 1.000] | 0.773 [0.591, 0.955] | 680 (p95 918) | 3.00 |
| structural_v2\|k3 | 0.864 [0.727, 1.000] | 0.636 [0.455, 0.818] | 586 (p95 919) | 3.00 |
| structural\|k5 | 0.955 [0.864, 1.000] | 0.818 [0.636, 0.955] | 1153 (p95 1515) | 5.00 |
| structural_v2\|k5 | 0.955 [0.864, 1.000] | 0.864 [0.727, 1.000] | 964 (p95 1415) | 5.00 |
| structural\|k8 | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 1847 (p95 2376) | 8.00 |
| structural_v2\|k8 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 1569 (p95 2256) | 8.00 |
| structural\|tok1000 | 0.909 [0.773, 1.000] | 0.773 [0.591, 0.955] | 889 (p95 988) | 4.05 |
| structural_v2\|tok1000 | 0.955 [0.864, 1.000] | 0.818 [0.636, 0.955] | 887 (p95 982) | 5.00 |
| structural\|tok1500 | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 1352 (p95 1478) | 6.00 |
| structural_v2\|tok1500 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 1354 (p95 1483) | 7.45 |
| structural\|tok2500 | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 2367 (p95 2481) | 10.77 |
| structural_v2\|tok2500 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 2364 (p95 2495) | 12.23 |

### Scope B, group `complex (exception/cross_ref/expansion)` (n=35)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|k3 | 0.829 [0.686, 0.943] | 0.371 [0.200, 0.543] | 726 (p95 1001) | 3.00 |
| structural_v2\|k3 | 0.886 [0.771, 0.971] | 0.400 [0.229, 0.571] | 673 (p95 1000) | 3.00 |
| structural\|k5 | 0.943 [0.857, 1.000] | 0.543 [0.371, 0.714] | 1223 (p95 1649) | 5.00 |
| structural_v2\|k5 | 0.971 [0.914, 1.000] | 0.600 [0.429, 0.771] | 1129 (p95 1630) | 5.00 |
| structural\|k8 | 1.000 [1.000, 1.000] | 0.714 [0.543, 0.857] | 1920 (p95 2513) | 8.00 |
| structural_v2\|k8 | 0.971 [0.914, 1.000] | 0.714 [0.543, 0.857] | 1750 (p95 2492) | 8.00 |
| structural\|tok1000 | 0.886 [0.771, 0.971] | 0.457 [0.286, 0.629] | 880 (p95 997) | 3.80 |
| structural_v2\|tok1000 | 0.914 [0.800, 1.000] | 0.543 [0.371, 0.714] | 883 (p95 989) | 4.37 |
| structural\|tok1500 | 0.971 [0.914, 1.000] | 0.657 [0.486, 0.800] | 1352 (p95 1482) | 5.83 |
| structural_v2\|tok1500 | 0.971 [0.914, 1.000] | 0.686 [0.514, 0.829] | 1369 (p95 1476) | 6.86 |
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.771 [0.629, 0.914] | 2367 (p95 2490) | 10.31 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.886 [0.771, 0.971] | 2376 (p95 2490) | 11.89 |

### Paired differences structural_v2 minus structural

| scope | group | pair | n | Recall (in context) | all-evid (in context) |
|---|---|---|---|---|---|
| A | all | structural_v2\|k3 - structural\|k3 | 67 | +0.030 [+0.000, +0.075] | -0.015 [-0.075, +0.045] |
| A | all | structural_v2\|k5 - structural\|k5 | 67 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.090] |
| A | all | structural_v2\|k8 - structural\|k8 | 67 | +0.000 [+0.000, +0.000] | +0.015 [-0.030, +0.075] |
| A | all | structural_v2\|tok1000 - structural\|tok1000 | 67 | +0.015 [+0.000, +0.045] | +0.090 [+0.015, +0.164] |
| A | all | structural_v2\|tok1500 - structural\|tok1500 | 67 | +0.030 [+0.000, +0.075] | +0.060 [+0.015, +0.119] |
| A | all | structural_v2\|tok2500 - structural\|tok2500 | 67 | +0.000 [+0.000, +0.000] | +0.015 [+0.000, +0.045] |
| A | simple (fact) | structural_v2\|k3 - structural\|k3 | 22 | +0.000 [+0.000, +0.000] | +0.000 [-0.136, +0.136] |
| A | simple (fact) | structural_v2\|k5 - structural\|k5 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| A | simple (fact) | structural_v2\|k8 - structural\|k8 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| A | simple (fact) | structural_v2\|tok1000 - structural\|tok1000 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| A | simple (fact) | structural_v2\|tok1500 - structural\|tok1500 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| A | simple (fact) | structural_v2\|tok2500 - structural\|tok2500 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|k3 - structural\|k3 | 35 | +0.029 [+0.000, +0.086] | -0.057 [-0.143, +0.000] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|k5 - structural\|k5 | 35 | +0.000 [+0.000, +0.000] | +0.057 [+0.000, +0.143] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|k8 - structural\|k8 | 35 | +0.000 [+0.000, +0.000] | +0.000 [-0.086, +0.086] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok1000 - structural\|tok1000 | 35 | +0.029 [+0.000, +0.086] | +0.143 [+0.029, +0.257] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok1500 - structural\|tok1500 | 35 | +0.029 [+0.000, +0.086] | +0.057 [+0.000, +0.143] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok2500 - structural\|tok2500 | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| B | all | structural_v2\|k3 - structural\|k3 | 67 | +0.030 [-0.030, +0.090] | +0.000 [-0.075, +0.090] |
| B | all | structural_v2\|k5 - structural\|k5 | 67 | +0.015 [+0.000, +0.045] | +0.060 [+0.015, +0.119] |
| B | all | structural_v2\|k8 - structural\|k8 | 67 | -0.015 [-0.045, +0.000] | +0.000 [-0.060, +0.060] |
| B | all | structural_v2\|tok1000 - structural\|tok1000 | 67 | +0.030 [-0.030, +0.090] | +0.090 [+0.015, +0.165] |
| B | all | structural_v2\|tok1500 - structural\|tok1500 | 67 | +0.015 [-0.030, +0.060] | +0.030 [-0.030, +0.090] |
| B | all | structural_v2\|tok2500 - structural\|tok2500 | 67 | +0.000 [+0.000, +0.000] | +0.075 [+0.015, +0.134] |
| B | simple (fact) | structural_v2\|k3 - structural\|k3 | 22 | -0.045 [-0.136, +0.000] | -0.136 [-0.273, +0.000] |
| B | simple (fact) | structural_v2\|k5 - structural\|k5 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| B | simple (fact) | structural_v2\|k8 - structural\|k8 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| B | simple (fact) | structural_v2\|tok1000 - structural\|tok1000 | 22 | +0.045 [+0.000, +0.136] | +0.045 [+0.000, +0.136] |
| B | simple (fact) | structural_v2\|tok1500 - structural\|tok1500 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| B | simple (fact) | structural_v2\|tok2500 - structural\|tok2500 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| B | complex (exception/cross_ref/expansion) | structural_v2\|k3 - structural\|k3 | 35 | +0.057 [+0.000, +0.143] | +0.029 [-0.057, +0.143] |
| B | complex (exception/cross_ref/expansion) | structural_v2\|k5 - structural\|k5 | 35 | +0.029 [+0.000, +0.086] | +0.057 [+0.000, +0.143] |
| B | complex (exception/cross_ref/expansion) | structural_v2\|k8 - structural\|k8 | 35 | -0.029 [-0.086, +0.000] | +0.000 [-0.086, +0.086] |
| B | complex (exception/cross_ref/expansion) | structural_v2\|tok1000 - structural\|tok1000 | 35 | +0.029 [-0.057, +0.143] | +0.086 [-0.029, +0.229] |
| B | complex (exception/cross_ref/expansion) | structural_v2\|tok1500 - structural\|tok1500 | 35 | +0.000 [-0.086, +0.086] | +0.029 [-0.057, +0.114] |
| B | complex (exception/cross_ref/expansion) | structural_v2\|tok2500 - structural\|tok2500 | 35 | +0.000 [+0.000, +0.000] | +0.114 [+0.029, +0.229] |


Runtime: 29 s, device=cuda.

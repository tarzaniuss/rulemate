# E3 structural vs structural_v2 (equal token budgets [2500, 1500], scope A)


Questions with evidence: 96; documents: 19; stack: bge-m3 + hybrid + bge-reranker-v2-m3, context `none`, whole chunks by rank under the budget. Metric: all-evidence recall in the context. Brackets = paired bootstrap 95% CI (2000, seed 0).

## Decision by the rule fixed in experiments/e3.yaml (pooled dev + control + control2)

**Choice: `structural`** (v2 worse in some cell). Cells where v2 is worse: [('2500', 'all'), ('2500', 'complex'), ('2500', 'en')]. Cells where v2 is better: [('1500', 'all'), ('1500', 'complex'), ('1500', 'en'), ('1500', 'simple'), ('1500', 'uk'), ('2500', 'simple')]. (The architect records the decision.)

| budget | group | n | v2 - structural |
|---|---|---|---|
| 2500 | all | 96 | -0.010 [-0.052, +0.021] |
| 2500 | en | 82 | -0.012 [-0.061, +0.024] |
| 2500 | uk | 14 | +0.000 [+0.000, +0.000] |
| 2500 | simple | 25 | +0.040 [+0.000, +0.120] |
| 2500 | complex | 61 | -0.033 [-0.082, +0.000] |
| 1500 | all | 96 | +0.062 [+0.021, +0.115] |
| 1500 | en | 82 | +0.061 [+0.012, +0.122] |
| 1500 | uk | 14 | +0.071 [+0.000, +0.214] |
| 1500 | simple | 25 | +0.040 [+0.000, +0.120] |
| 1500 | complex | 61 | +0.066 [+0.016, +0.131] |

## Set `pooled` (n=96)

### Scope A, group `all` (n=96)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 0.990 [0.969, 1.000] | 0.844 [0.771, 0.917] | 2382 (p95 2495) | 10.52 |
| structural_v2\|tok2500 | 0.990 [0.969, 1.000] | 0.833 [0.750, 0.906] | 2384 (p95 2493) | 11.84 |
| structural\|tok1500 | 0.969 [0.927, 1.000] | 0.740 [0.646, 0.823] | 1375 (p95 1491) | 6.01 |
| structural_v2\|tok1500 | 0.990 [0.969, 1.000] | 0.802 [0.719, 0.875] | 1365 (p95 1490) | 6.76 |

### Scope A, group `uk` (n=14)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.786 [0.571, 1.000] | 2453 (p95 2493) | 10.86 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.786 [0.571, 1.000] | 2422 (p95 2497) | 11.57 |
| structural\|tok1500 | 0.929 [0.786, 1.000] | 0.714 [0.500, 0.929] | 1387 (p95 1475) | 6.14 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.786 [0.571, 1.000] | 1342 (p95 1465) | 6.79 |

### Scope A, group `en` (n=82)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 0.988 [0.963, 1.000] | 0.854 [0.780, 0.927] | 2370 (p95 2496) | 10.46 |
| structural_v2\|tok2500 | 0.988 [0.963, 1.000] | 0.841 [0.756, 0.915] | 2378 (p95 2492) | 11.89 |
| structural\|tok1500 | 0.976 [0.939, 1.000] | 0.744 [0.646, 0.829] | 1373 (p95 1492) | 5.99 |
| structural_v2\|tok1500 | 0.988 [0.963, 1.000] | 0.805 [0.707, 0.890] | 1369 (p95 1491) | 6.76 |

### Scope A, group `simple (fact)` (n=25)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 0.960 [0.880, 1.000] | 0.920 [0.800, 1.000] | 2361 (p95 2495) | 10.52 |
| structural_v2\|tok2500 | 0.960 [0.880, 1.000] | 0.960 [0.880, 1.000] | 2371 (p95 2486) | 11.60 |
| structural\|tok1500 | 0.960 [0.880, 1.000] | 0.880 [0.720, 1.000] | 1376 (p95 1497) | 6.08 |
| structural_v2\|tok1500 | 0.960 [0.880, 1.000] | 0.920 [0.800, 1.000] | 1331 (p95 1484) | 6.48 |

### Scope A, group `complex (exception/cross_ref/expansion)` (n=61)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.836 [0.738, 0.918] | 2379 (p95 2495) | 10.46 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.803 [0.705, 0.902] | 2383 (p95 2491) | 11.95 |
| structural\|tok1500 | 0.984 [0.951, 1.000] | 0.705 [0.574, 0.820] | 1373 (p95 1491) | 5.97 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.770 [0.672, 0.869] | 1381 (p95 1491) | 6.85 |

### Paired differences v2 - structural, set `pooled`

| scope | group | pair | n | Recall (in context) | all-evid (in context) |
|---|---|---|---|---|---|
| A | all | structural_v2\|tok2500 - structural\|tok2500 | 96 | +0.000 [+0.000, +0.000] | -0.010 [-0.052, +0.021] |
| A | all | structural_v2\|tok1500 - structural\|tok1500 | 96 | +0.021 [+0.000, +0.052] | +0.062 [+0.021, +0.115] |
| A | uk | structural_v2\|tok2500 - structural\|tok2500 | 14 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | uk | structural_v2\|tok1500 - structural\|tok1500 | 14 | +0.071 [+0.000, +0.214] | +0.071 [+0.000, +0.214] |
| A | en | structural_v2\|tok2500 - structural\|tok2500 | 82 | +0.000 [+0.000, +0.000] | -0.012 [-0.061, +0.024] |
| A | en | structural_v2\|tok1500 - structural\|tok1500 | 82 | +0.012 [+0.000, +0.037] | +0.061 [+0.012, +0.122] |
| A | simple (fact) | structural_v2\|tok2500 - structural\|tok2500 | 25 | +0.000 [+0.000, +0.000] | +0.040 [+0.000, +0.120] |
| A | simple (fact) | structural_v2\|tok1500 - structural\|tok1500 | 25 | +0.000 [+0.000, +0.000] | +0.040 [+0.000, +0.120] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok2500 - structural\|tok2500 | 61 | +0.000 [+0.000, +0.000] | -0.033 [-0.082, +0.000] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok1500 - structural\|tok1500 | 61 | +0.016 [+0.000, +0.049] | +0.066 [+0.016, +0.131] |

## Set `dev` (n=67)

### Scope A, group `all` (n=67)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 0.985 [0.955, 1.000] | 0.851 [0.761, 0.925] | 2394 (p95 2496) | 10.42 |
| structural_v2\|tok2500 | 0.985 [0.955, 1.000] | 0.866 [0.776, 0.940] | 2386 (p95 2495) | 11.72 |
| structural\|tok1500 | 0.955 [0.896, 1.000] | 0.776 [0.672, 0.866] | 1375 (p95 1493) | 5.96 |
| structural_v2\|tok1500 | 0.985 [0.955, 1.000] | 0.836 [0.746, 0.925] | 1353 (p95 1481) | 6.57 |

### Scope A, group `uk` (n=10)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.700 [0.400, 1.000] | 2453 (p95 2489) | 10.90 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.700 [0.400, 1.000] | 2429 (p95 2498) | 11.80 |
| structural\|tok1500 | 0.900 [0.700, 1.000] | 0.600 [0.300, 0.900] | 1386 (p95 1466) | 6.10 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.700 [0.400, 1.000] | 1357 (p95 1466) | 6.90 |

### Scope A, group `en` (n=57)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 0.982 [0.947, 1.000] | 0.877 [0.789, 0.947] | 2384 (p95 2496) | 10.33 |
| structural_v2\|tok2500 | 0.982 [0.947, 1.000] | 0.895 [0.807, 0.965] | 2379 (p95 2492) | 11.70 |
| structural\|tok1500 | 0.965 [0.912, 1.000] | 0.807 [0.702, 0.912] | 1373 (p95 1494) | 5.93 |
| structural_v2\|tok1500 | 0.982 [0.947, 1.000] | 0.860 [0.754, 0.947] | 1352 (p95 1483) | 6.51 |

### Scope A, group `simple (fact)` (n=22)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 2363 (p95 2495) | 10.50 |
| structural_v2\|tok2500 | 0.955 [0.864, 1.000] | 0.955 [0.864, 1.000] | 2373 (p95 2490) | 11.64 |
| structural\|tok1500 | 0.955 [0.864, 1.000] | 0.864 [0.682, 1.000] | 1373 (p95 1498) | 6.09 |
| structural_v2\|tok1500 | 0.955 [0.864, 1.000] | 0.909 [0.773, 1.000] | 1337 (p95 1488) | 6.45 |

### Scope A, group `complex (exception/cross_ref/expansion)` (n=35)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 2397 (p95 2496) | 10.23 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.857 [0.743, 0.971] | 2382 (p95 2492) | 11.74 |
| structural\|tok1500 | 0.971 [0.914, 1.000] | 0.771 [0.629, 0.914] | 1373 (p95 1485) | 5.83 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.829 [0.686, 0.943] | 1362 (p95 1480) | 6.54 |

### Paired differences v2 - structural, set `dev`

| scope | group | pair | n | Recall (in context) | all-evid (in context) |
|---|---|---|---|---|---|
| A | all | structural_v2\|tok2500 - structural\|tok2500 | 67 | +0.000 [+0.000, +0.000] | +0.015 [+0.000, +0.045] |
| A | all | structural_v2\|tok1500 - structural\|tok1500 | 67 | +0.030 [+0.000, +0.075] | +0.060 [+0.015, +0.119] |
| A | uk | structural_v2\|tok2500 - structural\|tok2500 | 10 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | uk | structural_v2\|tok1500 - structural\|tok1500 | 10 | +0.100 [+0.000, +0.300] | +0.100 [+0.000, +0.300] |
| A | en | structural_v2\|tok2500 - structural\|tok2500 | 57 | +0.000 [+0.000, +0.000] | +0.018 [+0.000, +0.053] |
| A | en | structural_v2\|tok1500 - structural\|tok1500 | 57 | +0.018 [+0.000, +0.053] | +0.053 [+0.000, +0.123] |
| A | simple (fact) | structural_v2\|tok2500 - structural\|tok2500 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| A | simple (fact) | structural_v2\|tok1500 - structural\|tok1500 | 22 | +0.000 [+0.000, +0.000] | +0.045 [+0.000, +0.136] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok2500 - structural\|tok2500 | 35 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok1500 - structural\|tok1500 | 35 | +0.029 [+0.000, +0.086] | +0.057 [+0.000, +0.143] |

## Set `control` (n=20)

### Scope A, group `all` (n=20)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.800 [0.600, 0.950] | 2352 (p95 2487) | 11.00 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.750 [0.550, 0.900] | 2397 (p95 2491) | 12.30 |
| structural\|tok1500 | 1.000 [1.000, 1.000] | 0.650 [0.450, 0.850] | 1379 (p95 1483) | 6.35 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.700 [0.500, 0.900] | 1388 (p95 1483) | 7.45 |

### Scope A, group `uk` (n=4)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2455 (p95 2492) | 10.75 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2406 (p95 2482) | 11.00 |
| structural\|tok1500 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1387 (p95 1471) | 6.25 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1306 (p95 1371) | 6.50 |

### Scope A, group `en` (n=16)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.750 [0.562, 0.938] | 2327 (p95 2469) | 11.06 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.688 [0.438, 0.875] | 2395 (p95 2490) | 12.62 |
| structural\|tok1500 | 1.000 [1.000, 1.000] | 0.562 [0.312, 0.812] | 1376 (p95 1470) | 6.38 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.625 [0.375, 0.812] | 1409 (p95 1484) | 7.69 |

### Scope A, group `simple (fact)` (n=3)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2351 (p95 2483) | 10.67 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 2355 (p95 2390) | 11.33 |
| structural\|tok1500 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1400 (p95 1477) | 6.00 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1286 (p95 1340) | 6.67 |

### Scope A, group `complex (exception/cross_ref/expansion)` (n=17)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.765 [0.529, 0.941] | 2353 (p95 2477) | 11.06 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.706 [0.471, 0.882] | 2404 (p95 2491) | 12.47 |
| structural\|tok1500 | 1.000 [1.000, 1.000] | 0.588 [0.353, 0.824] | 1375 (p95 1469) | 6.41 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.647 [0.412, 0.882] | 1407 (p95 1483) | 7.59 |

### Paired differences v2 - structural, set `control`

| scope | group | pair | n | Recall (in context) | all-evid (in context) |
|---|---|---|---|---|---|
| A | all | structural_v2\|tok2500 - structural\|tok2500 | 20 | +0.000 [+0.000, +0.000] | -0.050 [-0.150, +0.000] |
| A | all | structural_v2\|tok1500 - structural\|tok1500 | 20 | +0.000 [+0.000, +0.000] | +0.050 [+0.000, +0.150] |
| A | uk | structural_v2\|tok2500 - structural\|tok2500 | 4 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | uk | structural_v2\|tok1500 - structural\|tok1500 | 4 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | en | structural_v2\|tok2500 - structural\|tok2500 | 16 | +0.000 [+0.000, +0.000] | -0.062 [-0.188, +0.000] |
| A | en | structural_v2\|tok1500 - structural\|tok1500 | 16 | +0.000 [+0.000, +0.000] | +0.062 [+0.000, +0.188] |
| A | simple (fact) | structural_v2\|tok2500 - structural\|tok2500 | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | simple (fact) | structural_v2\|tok1500 - structural\|tok1500 | 3 | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok2500 - structural\|tok2500 | 17 | +0.000 [+0.000, +0.000] | -0.059 [-0.176, +0.000] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok1500 - structural\|tok1500 | 17 | +0.000 [+0.000, +0.000] | +0.059 [+0.000, +0.176] |

## Set `control2` (n=9)

### Scope A, group `all` (n=9)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.889 [0.667, 1.000] | 2360 (p95 2463) | 10.22 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.778 [0.444, 1.000] | 2343 (p95 2467) | 11.78 |
| structural\|tok1500 | 1.000 [1.000, 1.000] | 0.667 [0.333, 0.889] | 1366 (p95 1491) | 5.67 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.778 [0.444, 1.000] | 1405 (p95 1500) | 6.67 |

### Scope A, group `en` (n=9)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.889 [0.667, 1.000] | 2360 (p95 2463) | 10.22 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.778 [0.444, 1.000] | 2343 (p95 2467) | 11.78 |
| structural\|tok1500 | 1.000 [1.000, 1.000] | 0.667 [0.333, 0.889] | 1366 (p95 1491) | 5.67 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.778 [0.444, 1.000] | 1405 (p95 1500) | 6.67 |

### Scope A, group `complex (exception/cross_ref/expansion)` (n=9)

| variant | Recall (in context) | all-evid (in context) | context tokens | chunks |
|---|---|---|---|---|
| structural\|tok2500 | 1.000 [1.000, 1.000] | 0.889 [0.667, 1.000] | 2360 (p95 2463) | 10.22 |
| structural_v2\|tok2500 | 1.000 [1.000, 1.000] | 0.778 [0.444, 1.000] | 2343 (p95 2467) | 11.78 |
| structural\|tok1500 | 1.000 [1.000, 1.000] | 0.667 [0.333, 0.889] | 1366 (p95 1491) | 5.67 |
| structural_v2\|tok1500 | 1.000 [1.000, 1.000] | 0.778 [0.444, 1.000] | 1405 (p95 1500) | 6.67 |

### Paired differences v2 - structural, set `control2`

| scope | group | pair | n | Recall (in context) | all-evid (in context) |
|---|---|---|---|---|---|
| A | all | structural_v2\|tok2500 - structural\|tok2500 | 9 | +0.000 [+0.000, +0.000] | -0.111 [-0.333, +0.000] |
| A | all | structural_v2\|tok1500 - structural\|tok1500 | 9 | +0.000 [+0.000, +0.000] | +0.111 [+0.000, +0.333] |
| A | en | structural_v2\|tok2500 - structural\|tok2500 | 9 | +0.000 [+0.000, +0.000] | -0.111 [-0.333, +0.000] |
| A | en | structural_v2\|tok1500 - structural\|tok1500 | 9 | +0.000 [+0.000, +0.000] | +0.111 [+0.000, +0.333] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok2500 - structural\|tok2500 | 9 | +0.000 [+0.000, +0.000] | -0.111 [-0.333, +0.000] |
| A | complex (exception/cross_ref/expansion) | structural_v2\|tok1500 - structural\|tok1500 | 9 | +0.000 [+0.000, +0.000] | +0.111 [+0.000, +0.333] |

## Cost of structural_v2 (separate report, not part of the rule)

| method | chunks | total tokens | mean | median | p95 | share < 40 tok | chunking s (fresh, CPU) |
|---|---|---|---|---|---|---|---|
| structural | 585 | 114987 | 197 | 176 | 343 | 0.0% | 0.09 |
| structural_v2 | 872 | 114982 | 132 | 104 | 333 | 23.9% | 0.11 |

v2 / structural chunks ratio: 1.49 (embedding work scales with chunk count).

| index (chunking, ctx, docs, embedding) | chunks | newly embedded | reused index | seconds | chunks/s (new) |
|---|---|---|---|---|---|
| ('structural', 'none', 'all', 'bge-m3') | 585 | 0 | True | 1.0 | None |
| ('structural_v2', 'none', 'all', 'bge-m3') | 872 | 0 | True | 0.4 | None |

Runtime: 23 s, device=cuda.

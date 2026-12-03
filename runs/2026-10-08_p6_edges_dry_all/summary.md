# P6 edges: 2026-10-08_p6_edges_dry_all

Mode: DRY RUN (no LLM calls; exception_of only planned). Run: `scripts/run_enrich.py --edges`, parameters in config.yaml. Counts only.

| document | kind | chunks | parent | explicit_ref | term_def | exception_of | expansion_modifies | refs found | unresolved | cross-doc refs (ambiguous) | exception requests (plan) | prompt tok est | max request tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| wingspan | standalone | 25 | 13 | 2 | 0 | 0 | 0 | 3 | 0 | 2 (0) | 1 | 1013 | 2213 |
| wingspan-european-expansion | expansion | 15 | 4 | 0 | 0 | 0 | 4 | 0 | 0 | 0 (0) | 2 | 3138 | 2771 |
| wingspan-appendix | appendix | 21 | 9 | 0 | 0 | 0 | 3 | 1 | 1 | 0 (0) | 0 | 0 | 0 |
| wingspan-automa | appendix | 12 | 6 | 0 | 0 | 0 | 3 | 0 | 0 | 0 (0) | 1 | 1012 | 2212 |
| carcassonne | standalone | 16 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 (0) | 2 | 2018 | 2209 |
| carcassonne-expansion-3--the-princess--the-dragon | expansion | 15 | 5 | 3 | 0 | 0 | 1 | 3 | 0 | 0 (0) | 0 | 0 | 0 |
| catan | standalone | 59 | 34 | 4 | 116 | 0 | 0 | 5 | 0 | 0 (0) | 17 | 18568 | 2398 |
| catan-seafarers | expansion | 83 | 55 | 2 | 0 | 0 | 6 | 3 | 1 | 0 (0) | 8 | 8021 | 2306 |
| catan-5-6-player-extension | expansion | 7 | 2 | 0 | 0 | 0 | 2 | 1 | 0 | 0 (0) | 2 | 1917 | 2303 |
| dominion | standalone | 31 | 17 | 0 | 63 | 0 | 0 | 0 | 0 | 0 (0) | 4 | 4610 | 2445 |
| dominion-intrigue | standalone_compatible | 37 | 24 | 0 | 0 | 0 | 0 | 0 | 0 | 0 (0) | 2 | 2277 | 2344 |
| dominion-seaside | expansion | 24 | 16 | 0 | 7 | 0 | 0 | 0 | 0 | 0 (0) | 1 | 1205 | 2405 |
| dominion-alchemy | expansion | 21 | 16 | 0 | 0 | 0 | 0 | 0 | 0 | 0 (0) | 0 | 0 | 0 |
| pandemic | standalone | 27 | 14 | 3 | 0 | 0 | 0 | 3 | 0 | 0 (0) | 3 | 3300 | 2438 |
| pandemic-on-the-brink | expansion | 48 | 26 | 2 | 0 | 0 | 6 | 2 | 0 | 0 (0) | 0 | 0 | 0 |

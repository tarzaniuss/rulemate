# Parse coverage: mineru_fallback

| metric | value |
|---|---|
| pages | 560 |
| failures | 0 |
| empty_pages | 10 |
| scored_pages | 550 |
| lost_pct_mean | 1.341 |
| lost_pct_median | 0.420 |
| share_pages_lost_le_1pct | 0.660 |
| share_pages_lost_le_1pct_all | 0.660 |
| lost_total_pct | 1.378 |
| invented_total_pct | 1.700 |
| picture_total_pct | 0.113 |
| sec_per_page_mean | 3.503 |
| sec_per_page_p95 | 6.867 |

## 10 worst pages by lost_pct

| document | page | ref_words | lost | lost_pct | invented_pct |
|---|---|---|---|---|---|
| azul-stained-glass-of-sintra | 6 | 9 | 4 | 44.44 | 0.00 |
| pandemic-on-the-brink | 1 | 1788 | 552 | 30.87 | 5.76 |
| pans-island | 1 | 88 | 20 | 22.73 | 0.00 |
| pandemic | 5 | 464 | 83 | 17.89 | 12.50 |
| kingdomino-rgle-multilingue | 1 | 24 | 4 | 16.67 | 0.00 |
| space-gate-odyssey | 1 | 30 | 4 | 13.33 | 30.00 |
| space-planets-rgle | 1 | 17 | 2 | 11.76 | 0.00 |
| pandemic | 1 | 629 | 73 | 11.61 | 6.68 |
| pandemic-on-the-brink | 2 | 1014 | 115 | 11.34 | 4.24 |
| pans-island | 8 | 170 | 16 | 9.41 | 0.00 |

## Fallback usage (threshold lost_pct > 2.0)

Pages on fallback (2026-10-08_parse_pymupdf_layout2): 341 of 560 (60.9%).

### Top-10 documents by share of fallback pages

| document | fallback pages | pages | share |
|---|---|---|---|
| meadow-card-index | 12 | 12 | 100% |
| pandemic | 8 | 8 | 100% |
| pandemic-the-cure--experimental-meds | 8 | 8 | 100% |
| unlock--star-wars-rulbook | 8 | 8 | 100% |
| wingspan-automa | 4 | 4 | 100% |
| 7-wonders-leaders | 11 | 12 | 92% |
| pandemic-iberia | 11 | 12 | 92% |
| wingspan | 11 | 12 | 92% |
| wingspan-appendix | 11 | 12 | 92% |
| wingspan-european-expansion | 11 | 12 | 92% |

### Text completeness (same functions as T2.5)

| metric | mineru_fallback | mineru | pymupdf_layout2 |
|---|---|---|---|
| lost % per page, mean | 1.341 | 12.374 | 1.108 |
| lost % per page, median | 0.420 | 4.238 | 0.000 |
| lost % total | 1.378 | 12.453 | 1.125 |
| invented % total | 1.700 | 2.814 | 1.330 |
| share pages lost<=1% | 0.660 | 0.240 | 0.784 |
| duplicates % total (invented_dup) | 0.460 | - | 0.404 |
| invented new (not in text layer) % total | 1.240 | - | 0.926 |

### Sensitivity (counts only): pages that would go to fallback

| threshold | pages | share |
|---|---|---|
| 1% | 418 | 74.6% |
| 2% | 341 | 60.9% |
| 5% | 254 | 45.4% |
| 10% | 171 | 30.5% |

# P8 coverage check: evidence on pages where MinerU loses text

Questions with evidence: 67. Per question: maximum lost_pct over its evidence pages (MinerU results: runs/2026-10-08_parse_mineru/results.jsonl). Questions with no scored evidence page: 0.

## MinerU lost_pct > 5%: 38 of 67 questions

| game | lossy | total |
|---|---|---|
| Carcassonne | 0 | 13 |
| Catan | 10 | 15 |
| Dominion | 2 | 13 |
| Pandemic | 14 | 14 |
| Wingspan | 12 | 12 |

| qtype | lossy | total |
|---|---|---|
| cross_ref | 8 | 12 |
| expansion | 6 | 13 |
| fact | 12 | 22 |
| rule_exception | 6 | 10 |
| ukrainian | 6 | 10 |

## MinerU lost_pct > 2%: 46 of 67 questions

| game | lossy | total |
|---|---|---|
| Carcassonne | 1 | 13 |
| Catan | 10 | 15 |
| Dominion | 9 | 13 |
| Pandemic | 14 | 14 |
| Wingspan | 12 | 12 |

| qtype | lossy | total |
|---|---|---|
| cross_ref | 10 | 12 |
| expansion | 10 | 13 |
| fact | 14 | 22 |
| rule_exception | 6 | 10 |
| ukrainian | 6 | 10 |

## Recall@5 (scope A) on questions with MinerU-lossy (> 5%) evidence vs the rest

| group | n | mineru R@5 | pymupdf_layout R@5 |
|---|---|---|---|
| lossy >5% | 38 | 0.974 | 0.789 |
| others | 29 | 0.931 | 0.793 |

Lossy questions (id, game, qtype, MinerU max lost_pct, pymupdf_layout max lost_pct, R@5 mineru/pymupdf_layout):

- `ag_wingspan_04` Wingspan, cross_ref, 99.5%, 0.2%, 1.0/1.0
- `ag_wingspan_04_uk` Wingspan, ukrainian, 99.5%, 0.2%, 1.0/0.0
- `bgg_wingspan_04` Wingspan, cross_ref, 82.1%, 2.9%, 1.0/0.0
- `bgg_pandemic_05` Pandemic, expansion, 53.0%, 1.9%, 1.0/1.0
- `ag_pandemic_07` Pandemic, expansion, 53.0%, 1.9%, 1.0/1.0
- `ag_pandemic_03` Pandemic, fact, 45.1%, 2.4%, 1.0/1.0
- `ag_catan_06` Catan, cross_ref, 33.6%, 0.8%, 1.0/0.0
- `ag_wingspan_06` Wingspan, expansion, 33.1%, 0.4%, 1.0/1.0
- `ag_wingspan_07` Wingspan, expansion, 33.1%, 8.5%, 1.0/1.0
- `bgg_wingspan_01` Wingspan, fact, 28.4%, 0.5%, 1.0/1.0
- `bgg_catan_02` Catan, fact, 27.9%, 0.4%, 0.0/0.0
- `bgg_catan_04` Catan, fact, 27.9%, 1.1%, 1.0/1.0
- `ag_dominion_07` Dominion, expansion, 24.1%, 0.3%, 1.0/1.0
- `ag_dominion_07_uk` Dominion, ukrainian, 24.1%, 0.3%, 1.0/0.0
- `bgg_pandemic_01` Pandemic, fact, 24.1%, 0.8%, 1.0/0.0
- `bgg_pandemic_03` Pandemic, fact, 24.1%, 0.8%, 1.0/1.0
- `ag_pandemic_06` Pandemic, fact, 24.1%, 7.5%, 1.0/1.0
- `ag_wingspan_02` Wingspan, fact, 20.6%, 0.0%, 1.0/1.0
- `ag_wingspan_05` Wingspan, cross_ref, 20.6%, 0.3%, 1.0/1.0
- `ag_wingspan_02_uk` Wingspan, ukrainian, 20.6%, 0.0%, 1.0/1.0
- `bgg_pandemic_04` Pandemic, cross_ref, 16.9%, 5.9%, 1.0/1.0
- `ag_pandemic_04` Pandemic, rule_exception, 16.9%, 5.9%, 1.0/1.0
- `ag_pandemic_04_uk` Pandemic, ukrainian, 16.9%, 5.9%, 1.0/1.0
- `ag_wingspan_03` Wingspan, rule_exception, 13.5%, 0.7%, 1.0/1.0
- `bgg_catan_01` Catan, cross_ref, 13.3%, 1.1%, 1.0/1.0
- `ag_catan_03` Catan, rule_exception, 13.3%, 1.1%, 1.0/1.0
- `ag_catan_05` Catan, cross_ref, 13.3%, 1.1%, 1.0/1.0
- `ag_catan_07` Catan, expansion, 13.3%, 1.1%, 1.0/1.0
- `ag_catan_05_uk` Catan, ukrainian, 13.3%, 1.1%, 1.0/1.0
- `ag_catan_04` Catan, rule_exception, 11.5%, 0.8%, 1.0/0.0
- `bgg_wingspan_02` Wingspan, fact, 10.2%, 0.0%, 1.0/1.0
- `bgg_catan_03` Catan, rule_exception, 8.2%, 2.4%, 1.0/1.0
- `bgg_pandemic_02` Pandemic, rule_exception, 7.0%, 7.5%, 1.0/1.0
- `ag_pandemic_01` Pandemic, fact, 7.0%, 4.4%, 1.0/1.0
- `ag_pandemic_02` Pandemic, fact, 7.0%, 4.4%, 1.0/1.0
- `ag_pandemic_05` Pandemic, cross_ref, 7.0%, 7.5%, 1.0/1.0
- `ag_pandemic_05_uk` Pandemic, ukrainian, 7.0%, 7.5%, 1.0/0.0
- `ag_wingspan_01` Wingspan, fact, 6.4%, 0.0%, 1.0/1.0

## Dominion: top-15 pages by MinerU lost_pct (ref_words >= 60)

| document_id | page | lost_pct | ref_words | in_pictures | pymupdf_layout lost_pct | question exists |
|---|---|---|---|---|---|---|
| dominion-seaside | 3 | 98.3 | 936 | 0 | 3.2 | no |
| dominion | 3 | 85.9 | 71 | 0 | 0.0 | no |
| dominion | 10 | 76.6 | 244 | 0 | 0.0 | no |
| dominion | 9 | 76.4 | 220 | 0 | 3.6 | no |
| dominion-seaside | 6 | 65.8 | 765 | 0 | 3.9 | no |
| dominion-alchemy | 2 | 62.0 | 702 | 0 | 1.9 | no |
| dominion-seaside | 12 | 50.1 | 913 | 0 | 3.3 | no |
| dominion-alchemy | 6 | 48.3 | 872 | 0 | 1.8 | no |
| dominion-seaside | 7 | 35.6 | 706 | 0 | 0.6 | no |
| dominion | 2 | 34.4 | 192 | 0 | 0.0 | no |
| dominion-seaside | 10 | 31.8 | 689 | 0 | 0.3 | no |
| dominion-seaside | 5 | 30.8 | 624 | 0 | 0.0 | no |
| dominion-seaside | 11 | 26.3 | 514 | 0 | 0.0 | no |
| dominion-seaside | 9 | 24.6 | 777 | 0 | 0.5 | no |
| dominion-seaside | 8 | 24.1 | 709 | 0 | 0.3 | yes (ag_dominion_07, ag_dominion_07_uk) |

## Wingspan: top-15 pages by MinerU lost_pct (ref_words >= 60)

| document_id | page | lost_pct | ref_words | in_pictures | pymupdf_layout lost_pct | question exists |
|---|---|---|---|---|---|---|
| wingspan-appendix | 3 | 99.5 | 192 | 0 | 0.0 | yes (ag_wingspan_04, ag_wingspan_04_uk) |
| wingspan-european-expansion | 5 | 95.5 | 286 | 0 | 1.7 | no |
| wingspan-appendix | 10 | 82.1 | 296 | 0 | 0.0 | yes (bgg_wingspan_04) |
| wingspan-european-expansion | 1 | 64.3 | 666 | 0 | 6.0 | no |
| wingspan-appendix | 12 | 54.6 | 392 | 0 | 0.0 | no |
| wingspan | 1 | 43.2 | 324 | 0 | 1.5 | no |
| wingspan-automa | 1 | 41.6 | 356 | 0 | 1.4 | no |
| wingspan-european-expansion | 7 | 40.9 | 193 | 0 | 0.0 | no |
| wingspan | 3 | 39.7 | 68 | 0 | 0.0 | no |
| wingspan-european-expansion | 8 | 34.6 | 263 | 0 | 0.0 | no |
| wingspan-european-expansion | 2 | 33.1 | 447 | 0 | 0.4 | yes (ag_wingspan_06, ag_wingspan_07) |
| wingspan-appendix | 4 | 31.5 | 200 | 0 | 8.5 | yes (ag_wingspan_07) |
| wingspan-european-expansion | 6 | 30.6 | 157 | 0 | 1.3 | no |
| wingspan | 10 | 28.4 | 370 | 0 | 0.0 | yes (bgg_wingspan_01, bgg_wingspan_04) |
| wingspan-appendix | 11 | 25.7 | 323 | 0 | 0.0 | no |

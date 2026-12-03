# final_v12 vs final_v10 — comparison on the 9 review questions

Source runs: `runs/2026-10-20_demo_final_v10/results.jsonl` (v10) and `runs/2026-10-20_demo_final_v12/results.jsonl` (v12). All numbers computed by `build_v12.py` (scratch script) from these files. Model for both: gemini-3.5-flash-lite.

## Totals

| metric | v10 | v12 |
|---|---|---|
| n | 9 | 9 |
| latency_mean | 12.72 | 9.37 |
| latency_total | 114.5 | 84.3 |
| prompt_tok | 149666 | 154736 |
| compl_tok | 20879 | 19812 |
| chars_mean | 991 | 932 |
| citations | 41 | 48 |
| refusals | 0 | 0 |
| fixed_lead | 2 | 0 |
| bold_lead_total | 13 | 0 |
| models | ['gemini-3.5-flash-lite'] | ['gemini-3.5-flash-lite'] |
| cached | 6 | 0 |

`support` (weak_support): NOT in run files. The support score is written only to the app DB message (`answer_json`) (service.py: `support` key, debug only), so weak-sentence counts cannot be computed from the runs; reported as n/a.

## Per question

| id | run | latency_s | prompt tok | completion tok | chars | citations | refusal | model | prompt_version | bold leads | fixed Мета./Кінець гри lead |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qd_catan_02 | v10 | 16.759 | 21540 | 4500 | 1768 | 13 | False | gemini-3.5-flash-lite | app-answer-v10+cov1 | - | no |
| qd_catan_02 | v12 | 18.395 | 22035 | 3950 | 1919 | 16 | False | gemini-3.5-flash-lite | app-answer-v12+cov1 | - | no |
| qd_dominion_01 | v10 | 15.462 | 10119 | 579 | 450 | 3 | False | gemini-3.5-flash-lite | app-answer-v10+cov1 | Мета.; Кінець гри. | yes |
| qd_dominion_01 | v12 | 3.377 | 10392 | 509 | 318 | 3 | False | gemini-3.5-flash-lite | app-answer-v12+cov1 | - | no |
| qd_dominion_02 | v10 | 5.686 | 20282 | 1588 | 669 | 2 | False | gemini-3.5-flash-lite | app-answer-v10+cov1 | Хід.; Кінець гри. | no |
| qd_dominion_02 | v12 | 8.979 | 20854 | 1507 | 687 | 2 | False | gemini-3.5-flash-lite | app-answer-v12+cov1 | - | no |
| qd_pandemic_02 | v10 | 18.1 | 17525 | 5367 | 1613 | 6 | False | gemini-3.5-flash-lite | app-answer-v10+cov1 | Підготовка. | no |
| qd_pandemic_02 | v12 | 14.211 | 17890 | 4796 | 1792 | 5 | False | gemini-3.5-flash-lite | app-answer-v12+cov1 | - | no |
| qd_pandemic_03 | v10 | 21.442 | 7231 | 1427 | 992 | 2 | False | gemini-3.5-flash-lite | app-answer-v10-term | Спалах.; Ланцюгова реакція. | no |
| qd_pandemic_03 | v12 | 5.917 | 7286 | 905 | 831 | 2 | False | gemini-3.5-flash-lite | app-answer-v12 | - | no |
| qd_wingspan_02 | v10 | 9.988 | 20568 | 3218 | 1448 | 2 | False | gemini-3.5-flash-lite | app-answer-v10+cov1 | Підготовка загальних компонентів.; Підготовка гравця. | no |
| qd_wingspan_02 | v12 | 7.631 | 21307 | 1816 | 464 | 1 | False | gemini-3.5-flash-lite | app-answer-v12+cov1 | - | no |
| qd_arknova_01 | v10 | 3.385 | 21425 | 685 | 293 | 2 | False | gemini-3.5-flash-lite | app-answer-v10+cov1 | Мета.; Кінець гри. | yes |
| qd_arknova_01 | v12 | 8.656 | 23080 | 2550 | 838 | 4 | False | gemini-3.5-flash-lite | app-answer-v12+cov1 | - | no |
| qd_arknova_02 | v10 | 8.045 | 20327 | 2556 | 1335 | 7 | False | gemini-3.5-flash-lite | app-answer-v10+cov1 | Підготовка. | no |
| qd_arknova_02 | v12 | 9.489 | 20928 | 2639 | 1184 | 11 | False | gemini-3.5-flash-lite | app-answer-v12+cov1 | - | no |
| qd_arknova_05 | v10 | 15.632 | 10649 | 959 | 352 | 4 | False | gemini-3.5-flash-lite | app-answer-v10 | Будівництво. | no |
| qd_arknova_05 | v12 | 7.676 | 10964 | 1140 | 358 | 4 | False | gemini-3.5-flash-lite | app-answer-v12 | - | no |

## Extra questions (v12 only, run `runs/2026-10-20_demo_final_v12_extra`)

| id | latency_s | completion tok | chars | citations | refusal | bold leads |
|---|---|---|---|---|---|---|
| qx_wingspan_terms | 11.786 | 1350 | 953 | 7 | False | - |
| qx_catan_terms | 3.974 | 977 | 873 | 5 | False | - |
| qx_wingspan_start | 11.895 | 3989 | 1173 | 2 | False | - |
| qx_catan_start | 28.885 | 7157 | 1170 | 8 | False | - |

## Notes on comparability

- 6 of the 9 v10 answers are cache hits (`cached: True` in `runs/2026-10-20_demo_final_v10/results.jsonl`): their latency and token counts are from the original generation, not from the final_v10 run. v12 answers were all generated fresh (`cached: False`), so latency and token totals are not strictly like-for-like.
- Cache key includes the prompt version, so no v10 answer was reused for v12 (all v12 rows show `app-answer-v12`).
- Extra questions were run with `--no-cache` (new ids; no cache entries exist for them).

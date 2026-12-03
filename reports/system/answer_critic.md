# Answer critic: automatic numbers

Protocol: experiments/answer_critic.yaml. Runs: A = `runs/2026-11-17_demo_crit_A`, B = `runs/2026-11-17_demo_crit_B2`, C = `runs/2026-11-17_demo_crit_C2` (English subset).

A = current; B = A + critic; C = B + V3 layers for English. The blind judgement (primary metric) is in annotations/answer_critic_pairs.md (key: annotations/answer_critic_key.json). Identical-answer pairs (ties, not shown): AB 9.

| metric | A | B | C | B on the C subset |
|---|---|---|---|---|
| questions answered | 45 | 45 | 8 | 8 |
| refusals | 0 | 0 | 0 | 0 |
| answers with an anomaly (lang/foreign/truncation/parse) | 2 | 3 | 0 | 0 |
| answers with numbers not in sources | 6 | 7 | 0 | 0 |
| median total latency, s | 3.85 | 7.07 | 0.68 | 0.54 |
| mean prompt+completion tokens per answer | 15163 | 22843 | 18419 | 19612 |
| mean citations | 2.56 | 3.04 | 1.5 | 1.62 |
| verified citations | 115/115 | 133/137 | 12/12 | 13/13 |
| mean answer length, chars | 452 | 502 | 249 | 208 |
| critic calls | 0 | 45 | 8 | 8 |
| critic statuses | {} | {'ok': 41, 'revised': 4} | {'revised': 1, 'ok': 7} | {'ok': 8} |
| critic median latency (= added latency), s | None | 1.08 | 0.0 | 0.0 |
| critic tokens total | 0 | 358313 | 65433 | 69788 |
| critic issue types | {} | {'not_direct': 2, 'missing_fact': 3, 'wrong': 1, 'missing_condition': 1} | {'wrong': 1} | {} |
| key facts recalled / strict / total (quality_demo ids, threshold 0.710) | 72 / 63 / 100 | 76 / 67 / 100 | 16 / 13 / 20 | n/a |

Note: the router's response cache is on (temperature 0), so a request identical to an earlier one returns the stored reply; the total latency of A and of B's draft can therefore be near zero for such questions. The added latency of B is the critic call's own latency (row above). Questions of games not in the library (Munchkin) are skipped by the demo run.

## Anomalies per variant

- A: qd_catan_01: foreign; qd_pandemic_01: foreign
- B: qd_catan_01: foreign; qd_pandemic_01: foreign; qd_carcassonne_06: truncation=retried
- C: none

## Critic issues per question (B, C)

### B

| question | status | issues |
|---|---|---|
| qd_catan_01 | ok | - |
| qd_catan_02 | revised (used) | not_direct[21]: The answer includes unnecessary setup steps (like assembling the frame) before answering the specific question about the order of placing settlements and roads.; missing_fact[22]: The draft fails to mention that the second road must attach to the second settlement. |
| qd_catan_03 | ok | - |
| qd_catan_04 | ok | - |
| qd_catan_05 | ok | - |
| qd_catan_06 | ok | - |
| qd_dominion_01 | ok | - |
| qd_dominion_02 | ok | - |
| qd_dominion_03 | ok | - |
| qd_dominion_04 | ok | - |
| qd_dominion_05 | ok | - |
| qd_dominion_06 | revised (used) | not_direct: The first sentence should directly answer the question about whether it can be played separately, mixed, and the player count.; wrong[18]: The draft incorrectly states that 5 or 6 player games use 12 cards for all other Victory card piles; the rules specify that Victory Kingdom cards also remain at 12, but the Province pile count changes. |
| qd_pandemic_01 | ok | - |
| qd_pandemic_02 | ok | - |
| qd_pandemic_03 | ok | - |
| qd_pandemic_04 | ok | - |
| qd_pandemic_05 | ok | - |
| qd_pandemic_06 | ok | - |
| qd_carcassonne_01 | ok | - |
| qd_carcassonne_02 | ok | - |
| qd_carcassonne_03 | ok | - |
| qd_carcassonne_04 | ok | - |
| qd_carcassonne_05 | ok | - |
| qd_carcassonne_06 | ok | - |
| qd_wingspan_01 | ok | - |
| qd_wingspan_02 | ok | - |
| qd_wingspan_03 | ok | - |
| qd_wingspan_04 | ok | - |
| qd_wingspan_05 | ok | - |
| qd_wingspan_06 | ok | - |
| qd_arknova_01 | ok | - |
| qd_arknova_02 | revised (used) | missing_fact[5]: The draft fails to mention drawing 2 Final Scoring cards during the personal setup.; missing_fact[4]: The draft fails to mention that players must also choose their color and take all corresponding components. |
| qd_arknova_03 | ok | - |
| qd_arknova_04 | ok | - |
| qd_arknova_05 | revised (used) | missing_condition[8]: The draft fails to mention that the total size of all buildings built in a single Build action must not exceed the action's strength. |
| qd_arknova_06 | ok | - |
| hr_wingspan_01 | ok | - |
| hr_wingspan_02 | ok | - |
| hr_wingspan_03 | ok | - |
| hr_wingspan_04 | ok | - |
| hr_wingspan_05 | ok | - |
| hr_wingspan_06 | ok | - |
| hr_wingspan_07 | ok | - |
| hr_wingspan_08 | ok | - |
| hr_wingspan_09 | ok | - |

### C

| question | status | issues |
|---|---|---|
| qd_catan_04 | revised (used) | wrong[17]: The rules state that if you no longer have the longest road and two or more players tie for the new longest road, the card is set aside. |
| qd_dominion_03 | ok | - |
| qd_pandemic_04 | ok | - |
| qd_carcassonne_01 | ok | - |
| qd_wingspan_04 | ok | - |
| qd_wingspan_06 | ok | - |
| qd_arknova_03 | ok | - |
| hr_wingspan_06 | ok | - |


## Notes on the runs (written after the runs; numbers from runs/2026-11-17_demo_crit_*)

- Runs: A = crit_A (flags off), B1 = crit_B (critic on, draft not stored), B2 = crit_B2 (critic on, draft stored: used above), C1 = crit_C, C2 = crit_C2 (critic + HRAG_ALL_LANGS, English subset). B2/C2 repeat B1/C1 because B1 did not store the draft the critic saw; both are kept as replicates.
- Questions: 45 of 54 ran (the 9 Munchkin questions are not in the library); the English subset is 8 questions (quality_demo only; hrag_questions are all Ukrainian).
- Generation is not reproducible at temperature 0: B1 and B2 drafts of the same question are identical for only 8 of 45 answers. So AB pairs compare two independent generations (generation noise included). The isolated critic effect is in the CRB / CRC pairs (the draft the critic saw vs its revision) and in the critic statuses.
- Critic behaviour: B1 ok 39 / revised 6; B2 ok 41 / revised 4 (no invalid, error or skipped reply in either run). Revised in both runs: qd_dominion_06, qd_arknova_02, qd_arknova_05; only B1: dominion_02, pandemic_01, pandemic_02; only B2: catan_02. C: qd_catan_04 revised in both C runs.
- Added latency of B = the critic call itself. Median of non-cached critic calls: B1 1.39 s, B2 1.20 s, C1 1.25 s; p90 4.5 s (B1) and 2.8 s (B2); single outliers 31 and 38 s (Gemini per-minute window, 15 RPM on the content model, hit by this back-to-back batch run). Calls answered from the router cache have latency 0 and are excluded from these medians. The "median total latency" row above is inflated by the same per-minute waiting and by cached A answers: do not read it as the added latency.
- Cost per answer: about 8 000 extra tokens (critic prompt ~7 900, completion ~150-250) and one extra request on the content model (500 RPD, separate from chat). One extra call per answer.
- Key-fact recall (bge-m3, shared threshold 0.710): A 72 / B2 76 / B1 65 of 100 (quality_demo ids). The spread between B1 and B2 (11 facts) shows that generation noise is larger than any critic effect here; the number does not decide anything by itself.
- Anomalies: A 2 (qd_catan_01, qd_pandemic_01: foreign Latin fragments, both are BoardGameGeek / term originals), B2 3 (the same two plus a truncation=retried on qd_carcassonne_06, a draft truncation that was repaired by the existing retry). B1 1. Refusals: 0 in every run. The adoption rule (no rise in anomalies) is therefore borderline for B2 and clean for B1; this is noise-level and the decision is the evaluator's.
- Verified citations: B2 133/137 vs A 115/115. The 4 non-verified are all `verified = None` (quote shorter than 4 words, DECISIONS 27) on one answer, hr_wingspan_08, whose critic status is ok; no citation has verified = false in A or B2. Not a critic effect.

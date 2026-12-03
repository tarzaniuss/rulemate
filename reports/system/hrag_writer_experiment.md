# HRAG writer experiment: objective numbers

Run: runs/2026-11-02_hrag_writer (config.yaml). Reference V3: runs/2026-11-02_hrag/answers/V3.jsonl (single step, product path with all retries). W-gemini / W-oss: same evidence JSON (gemini-3.5-flash-lite on the full V3 context), only the writer differs; the writer path has NO retry steps and no quote translations (checks are reported, not repaired). Questions answered by all three systems: 18 of 18. No quality judgement here.

| metric | V3 | W-gemini | W-oss |
|---|---|---|---|
| answers | 18 | 18 | 18 |
| errors | 0 | 3 | 3 |
| parse_failed | 0 | 0 | 0 |
| lang_check_not_ok | 0 | 1 | 0 |
| truncation_signals | 0 | 0 | 0 |
| foreign_leaks | 0 | 8 | 10 |
| answers_with_foreign | 0 | 3 | 2 |
| origterms_stripped | 0 | 0 | 1 |
| citations_total | 58 | 73 | 67 |
| citations_verified | 58 | 73 | 67 |
| citations_unverified | 0 | 0 | 0 |
| citations_short_none | 0 | 0 | 0 |
| mean_citations | 3.222 | 4.056 | 3.722 |
| mean_chars | 579.5 | 691.333 | 450.833 |
| repeat4_mean | 0.007 | 0.012 | 0.007 |
| support_mean | 0.798 | 0.814 | 0.795 |
| support_below_0.7 | 14 | 1 | 4 |
| latency_mean_s | 5.256 | 10.105 | 6.983 |
| latency_max_s | 14.6 | 72.8 | 28.7 |
| prompt_tokens_mean | 14869.5 | 9143.611 | 9250.222 |
| completion_tokens_mean | 1310.833 | 861.556 | 855.167 |
| no_markers | 0 | 2 | 3 |
| bad_markers | 0 | 0 | 6 |

## Evidence step (gemini-3.5-flash-lite)

- evidence files: 18; facts per question mean 4.167 (min 0, max 9)
- facts dropped because the quote was not found in the excerpts: 0; malformed items dropped: 1
- evidence completion tokens mean 630.667, max 1323 (hard limit 2500); finish_reason != stop: 0
- evidence prompt tokens (full V3 context) mean 8286.889, max 9632
- evidence latency mean 6.081 s

## W-gemini writer step

- writer request tokens (prompt) mean 856.722, max 1359; completion mean 230.889, reasoning mean 0
- writer latency mean 4.024 s; finish_reason != stop: 0
- evidence trimmed to fit the writer request: 0

## W-oss writer step

- writer request tokens (prompt) mean 963.333, max 1512; completion mean 224.5, reasoning mean 42.667
- writer latency mean 0.903 s; finish_reason != stop: 0
- evidence trimmed to fit the writer request: 0

## Failures

- hr_wingspan_08 W-gemini: RuntimeError: evidence failed: no facts (later answered, see below)
- hr_wingspan_08 W-gemini: RuntimeError: evidence failed: no facts (later answered, see below)
- hr_munchkin_09 W-gemini: RuntimeError: evidence failed: no facts (later answered, see below)
- hr_wingspan_08 W-oss: RuntimeError: evidence failed: no facts (later answered, see below)
- hr_wingspan_08 W-oss: RuntimeError: evidence failed: no facts (later answered, see below)
- hr_munchkin_09 W-oss: RuntimeError: evidence failed: no facts (later answered, see below)

Note: the 3 questions with first-run errors (evidence returned no facts: parse rule was too strict for an evidence object that only says what is missing) were rerun after allowing facts=[] with a non-empty `missing`; their answers are in the table. V3 `prompt_tokens_mean` is the sum over the requests of one answer (coverage/repair calls included); the evidence prompt (one request) is in the section above.

## Evaluator blind judgement (2026-11-03)
Judge: the evaluator (other model family than both generators), reading all 54 answers blind (A/B/C shuffled per question; key kept outside the repo until after judging). Criteria as in hrag_stage3_variants.md (answers exactly what was asked, understandable for a newcomer, correct per quotes, no junk).

| system | best | worst |
|---|---|---|
| V3 (single step, gemini-3.5-flash-lite) | 11 | 2 |
| W-oss (two-step, gpt-oss-120b writer) | 4 | 6 |
| W-gemini (two-step, gemini-3.5-flash-lite writer) | 2 | 9 |

17 decided questions (hr_munchkin_09 identical). Typical defects of the two-step writers: raw English terms inside Ukrainian prose ('action cubes', 'habitats', 'Play a Bird'), factual slips ('5 bonus cards' instead of 2), parenthetical definitions overloading sentences, nonsense fragments, stray dashes; the writer path lacks the product's language/foreign retries, so it is not fully like-for-like, but V3 is clearly better. Decision: keep V3 single-step with gemini-3.5-flash-lite; the writer path is not adopted.

# Quiz robustness (2026-10-23)

Script: `scripts/system_quiz_robustness.py` (subcommands `classify`, `support-stats`, `build`, `apply`); limits `experiments/quiz_robust_limits.yaml`
(experiment mode, the two Gemini content models, 16000-token cap). Output: `runs/2026-10-23_quiz_robustness/` (classify.json, support_stats.json,
build_<game>.json with the call log, ledger.jsonl). Tests: `app/backend/tests/test_quiz_robust.py` (+ updated `test_quiz.py`).
Real calls: 14 HTTP attempts in total (12 answered, 2 were HTTP 503: carcassonne and terraforming, each fell back to 3.5-lite), limit 20. The `apply` step replayed the router cache of `build`: 0 new calls.

## 1. Why the quiz JSON was "invalid twice"

The failures were reproduced from the recorded raw model replies (`cache/llm`, 54 quiz replies) and the ledger, not by new calls
(`classify`; the old product path = strict parse + the old salvage). Classes of the 18 replies that were not valid JSON:

| class | n | evidence | what the old code did |
|---|---|---|---|
| cut by hidden reasoning (gemini-3.1-flash-lite, the `content` role model) | 8 | `finish_reason=length` at 1986 completion tokens, of which 1620-1921 are reasoning tokens (6 of them 1892-1921: the reply stops inside the first question, 205-320 characters of text). Prompts of 7656-7743 tokens (witcher, terraforming, ark-nova) in the ledger at 2026-10-21 20:02-20:03, two attempts each | nothing complete to salvage -> **"invalid JSON twice"** (the 3 failed jobs) |
| cut at the completion cap (gemini-3.5-flash-lite 1596 tokens, qwen3:8b 2000) | 7 | `finish_reason=length`, 2-7 complete questions before the cut | salvage kept 2-7 questions -> short quiz |
| cut because Cyrillic was written as `\uXXXX` escapes | 1 | 319 escapes, 1996 tokens for 2247 characters, 1 question | salvage kept 1 (this is the carcassonne-style "2 questions") |
| an object that lost its opening brace (`}, "question": ...`), `finish_reason=stop` | 2 | `Expecting ',' delimiter` | salvage kept 1 of 8 (the rest was lost) |

Not seen in the data: trailing commas, unescaped quotes, reasoning text before the JSON (the lenient parser handles them anyway, tested).
Root cause #1 is the completion cap: the quiz asked for `max_completion_tokens` 2000 for every model, while gemini-3.1-flash-lite thinks 1300-2600 tokens
before it writes and counts them in the cap (overview and checklist already had `BIG_COMPLETION` 5000 for big-cap models; the quiz was missed).
The same cap made 3.5-lite/qwen cut 8-question replies (root cause #2: one call asked for 8-9 questions with a translated quote each).
The `AttributeError` came from the language/truncation helpers, which took a content model only; the full regeneration called them with the stored
JSON (dict). They now accept both.

## 2. What changed

- `content/quiz.py`: **several small calls over different parts of the rules** (`split_groups`: chunks in document order cut into 2 parts of equal
  token size; 5 questions per call), `BIG_COMPLETION` 5000 for big-cap models (base 2600), merge with duplicate detection (question word Jaccard >= 0.8, >= 0.5
  with the same quote), a top-up call (with the already written questions listed) while fewer than 6 valid questions are left (max 4 calls, an identical
  request is never repeated), a failed call (invalid JSON twice, router error) loses only its own questions. Per-question validation: exactly 4 distinct
  options, valid `correct_index`, non-empty explanation, verbatim quote (`quote_coverage` >= 80%, same document), plus the per-question text checks
  (mixed script, cut-off, foreign words from `quality.text_problems`); a bad question is dropped, not the quiz. `Generated.info` carries the statistics.
  Prompt text unchanged, `PROMPT_VERSION` stays `app-quiz-v6` (a bump would make every game regenerate lazily).
- `content/support.py`: `check_quiz` (no LLM, bge-m3 as in the cards): the answer claim "question + correct option" must reach 0.60 against the quote, no wrong
  option may beat it by more than 0.05, every judged explanation sentence must reach 0.60 (an unsupported sentence is removed, framing sentences are not judged
  as in the cards). `coerce` (dict -> model), `quiz_truncation` (question, options, explanation), helpers work on stored JSON.
- `content/common.py`: `_extract_json` repairs a code fence, prose around the object, trailing commas; `salvage_list` restores an object that lost its
  opening brace; a reply cut by `finish_reason=length` gets a retry message "shorter reply" instead of the generic one; `Generated.info`.
- `content/quality.py`: `text_problems` / `visible_text` accept stored dicts; the unsupported-share limit is not applied to quizzes (their unsupported
  questions are dropped one by one and the gate counts what is left: >= 5 questions, language, truncation, mixed script, foreign words).
  Keep-previous-complete-row protection in `service.run_generation` is untouched (tested).
- `schemas_api.QuizContent.support` (optional, **new field**, the same `ContentSupport` object as in the cards; absent in older rows).
- `fake_llm._quiz`: question text carries page tokens (calls over different fragments must not look like duplicates).

### Threshold from data (`support-stats`, 46 stored quiz rows, 366 questions, 1098 wrong options)
| score (cosine vs the question's quote) | mean | p5 | p10 | p25 | p50 | p75 | p90 |
|---|---|---|---|---|---|---|---|
| correct claim | 0.741 | 0.587 | 0.620 | 0.683 | 0.750 | 0.801 | 0.857 |
| wrong claim | 0.656 | 0.489 | 0.532 | 0.595 | 0.661 | 0.722 | 0.769 |
| explanation | 0.762 | 0.601 | 0.630 | 0.698 | 0.765 | 0.832 | 0.883 |

0.60 (the chat/cards threshold) removes the weakest 6.8% of stored correct claims; only 1.4% of stored questions have a wrong option that beats the correct one by
more than 0.05 (4.4% by more than 0.02), so 0.05 flags only clear cases. The absolute score separates the options only weakly (73% of wrong claims are >= 0.60,
they share the topic words); the relative test (correct beats every wrong option) holds for 88.8% of stored questions. It is a screening check, not a proof.

## 3. Offline validation (product build, files only; DB untouched during `build`)

Baseline = the stored row, evaluated with the fixed helpers and the new support check (no LLM). New = `generate_quiz` + the gate checks (`assess` with language, truncation,
mixed script, foreign words).

| game | stored row | new: valid questions | gate | dropped (shape / dup / text / support / expl. sentences) | support (sentences, unsupported) | models | model calls | 503 | wall s |
|---|---|---|---|---|---|---|---|---|---|
| carcassonne | 274: 2, INCOMPLETE | 9 | complete | 0 / 0 / 1 / 0 / 0 | 18, 0 | 3.5-lite (fallback of 3.1), 3.1-lite | 2 | 1 | 39 |
| the-witcher-old-world | 299: 8, gate now fails (truncation `ends_open` in the stored JSON, found by the fixed helper) | 9 | complete | 0 / 0 / 1 / 0 / 0 | 18, 0 | 3.1-lite x2 | 2 | 0 | 38 |
| terraforming-mars | 308: 8 (7 pass the support check) | 9 | complete | 0 / 0 / 1 / 0 / 0 | 18, 0 | 3.5-lite (fallback), 3.1-lite | 2 | 1 | 19 |
| ark-nova | 311: kept v5 alias, 8 | 9 | complete | 0 / 0 / 0 / 1 / 0 | 19, 1 | 3.1-lite x2 | 2 | 0 | 34 |
| dominion (healthy) | 264: 9 | 10 | complete | 0 / 0 / 0 / 0 / 1 | 20, 1 | 3.1-lite x2 | 2 | 0 | 43 |
| wingspan (healthy) | 272: 8 | 10 | complete | 0 / 0 / 0 / 0 / 0 | 20, 0 | 3.1-lite x2 | 2 | 0 | 44 |

No healthy quiz got worse (10 vs 9, 10 vs 8 questions, both complete, no language/truncation/mixed-script/foreign findings). No JSON failure, no
salvaged reply, no retry inside `generate_json` in any of the 12 calls; completion tokens of 3.1-lite calls were 2330-3610 (1300-2598 of them reasoning),
i.e. **above the former cap of 2000 in every case**. The "model calls" column counts router calls. HTTP attempts in total: 14 = 12 answered + 2 x 503 (3.1-lite -> 3.5-lite fallback).

## 4. Applied to the DB (product service `run_generation(replace=True, accept_equal=True)`, replay of the cached replies, 0 new calls)
| game | row | before (complete, questions, attempts) | after | model |
|---|---|---|---|---|
| carcassonne | 274 | False, 2, 2 | True, 9, 3 | gemini-3.5-flash-lite |
| the-witcher-old-world | 299 | True, 8, 1 | True, 9, 2 | gemini-3.1-flash-lite |
| terraforming-mars | 308 | True, 8, 1 | True, 9, 2 | gemini-3.5-flash-lite |
| ark-nova | 311 | True, 0 (alias of v5), 1 | True, 9, 2 | gemini-3.1-flash-lite |

Healthy games (dominion, wingspan) were validated only; their rows are unchanged. Row `model` is the model of the first successful call.

## 5. Open issues
- Text quality of the model output is not checked by a language model: e.g. carcassonne has "Против годинникової стрілки" (a Russian "против" in a Ukrainian
  option); the no-LLM checks cannot see it (no word lists by decision).
- The support check is a cosine screening: weak against a wrong option that shares the topic words with the quote (88.8% relative separation on stored data).
- Quiz questions are not translated-quote checked beyond the existing `quote_translation.finalize`; the stored `quote_translation` is mostly null for English rules.
- Prompt version unchanged (v6): the other 8 games keep their old rows, which have no `support` summary; they will get the new pipeline when their quiz is next regenerated.
- gemini-3.1-flash-lite needs about 15-25 s per call (two calls per quiz) because of the hidden thinking; 503 on it is frequent, the router falls back to 3.5-lite (it does not think).

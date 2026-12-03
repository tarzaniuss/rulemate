# Gemini 3.6 / 3.7 / 3.8 Flash probe (2026-10-21)

Script `scripts/gemini_probe.py`; trial limits `experiments/gemini_probe_limits.yaml` (experiment file, not limits_system.yaml); raw data `runs/2026-10-21_gemini_probe/` (models.json, results.jsonl, ledger.jsonl, config.yaml). All completions went through the router (mode=experiment, max_completion_tokens 5500 so that prompt + completion <= 6000). 19 HTTP calls in total (7 x 200, 12 x 503); at most 4 calls per candidate model were used.

## 1. Available ids (models.list, no LLM call; 63 models, 13 match 3.5-3.8)

| id | methods | input / output token limit |
|---|---|---|
| gemini-3.6-flash | generateContent, countTokens, createCachedContent, batchGenerateContent | 1048576 / 65536 |
| gemini-3.7-flash | same | 1048576 / 65536 |
| gemini-3.8-flash | same | 1048576 / 65536 |
| gemini-3.5-flash, gemini-3.5-flash-lite | same | 1048576 / 65536 |
| gemini-3.8-flash-tts, gemini-3.8-flash-lite-tts | generateContent, countTokens, batchGenerateContent | 8192 / 16384 (speech, not for us) |
| gemini-3.8-live, gemini-3.8-live-extended-thinking, gemini-3.5-live-translate-preview, gemini-3.5-transcribe(-live), lyria-3.5 | audio/live/music | not applicable |

So all three Flash ids exist exactly as `gemini-3.6-flash`, `gemini-3.7-flash`, `gemini-3.8-flash` (no "-lite" variants for 3.6/3.7/3.8) and all answered HTTP 200 on generateContent.

## 2. Observed quotas / errors
- No HTTP 429 and no quota error occurred; no `x-ratelimit*` / `retry-after` headers were returned through litellm (none in the ledger). The documented limits (3.8: 5 RPM / 20 RPD, see reports/limits.md T4.6) were therefore not re-measured; RPD for 3.6/3.7 is unknown (the user's "about 5 RPM / 20 RPD" is an assumption, not observed).
- The only error was **HTTP 503 UNAVAILABLE** "This model is currently experiencing high demand. Spikes in demand are usually temporary." (router: `RetriesExhausted` in experiment mode). 503 rate per model: 3.6: 2/4 calls failed (each prompt succeeded on the 2nd attempt, 2-3 s later); 3.7: 3/4; 3.8: 3/4; 3.1-flash-lite: 4/5; 3.5-flash-lite: 0/2. A retry after 1-2 minutes worked for 3.7 and 3.1-lite prompt A; prompt B of 3.7, 3.8 and 3.1-lite never got through within the call cap, so those cells are empty.
- Latency of successful calls is dominated by hidden reasoning (these models think by default; `reasoning_tokens` below) and by server load.

## 3. Outputs (full text)

Prompt A (3 sentences, plain Ukrainian for a newcomer):
- 3.5-flash-lite: "Кожен учасник отримує по 8 кубиків дій свого кольору. Оберіть до п'яти карт птахів, а решту приберіть, бо їх потрібно скинути. За кожну залишену карту вам доведеться віддати один жетон їжі."
- 3.1-flash-lite: "Ось пояснення для новачка:\n\nКожен гравець отримує по 8 кубиків дій свого кольору. Виберіть і залиште собі не більше 5 карт птахів, а решту скиньте. За кожну залишену карту ви повинні віддати один жетон їжі."
- 3.6-flash: "На початку кожен учасник бере собі вісім кубиків дій одного кольору. Із наданих карт птахів ви можете залишити у себе максимум п'ять, а решту скинути. Враховуйте, що за кожну обрану карту вам доведеться віддати один жетон їжі."
- 3.7-flash: "На початку гри кожен учасник бере собі 8 кубиків дій одного кольору. Потім оберіть до п'яти карт птахів, які хочете залишити у руці, а решту скиньте. Врахуйте, що за кожну збережену пташку вам доведеться віддати один свій жетон їжі."
- 3.8-flash: "На початку гри кожен учасник бере собі 8 кубиків дій одного кольору. Далі виберіть і залиште на руці не більше ніж 5 карт птахів, а решту скиньте. Зверніть увагу: за кожну збережену пташку вам доведеться віддати один свій жетон їжі."

Prompt B (JSON with verbatim quote, page 2):
- 3.5-flash-lite: `{"answer": "You keep up to 5 bird cards at the start.", "citations": [{"quote": "Keep up to 5 bird cards and discard the others", "page": 2}]}` - valid JSON, quote verified (coverage 1.0). The answer omits the food-token cost.
- 3.6-flash: `{"answer": "At the start, you can keep up to 5 bird cards, but you must discard 1 food token for each bird card you choose to keep.", "citations": [{"quote": "Keep up to 5 bird cards and discard the others; for each card you keep, discard 1 food token.", "page": 2}]}` - valid, quote verified (1.0), answer complete.
- 3.1-flash-lite, 3.7-flash, 3.8-flash: no result (503 within the call cap).

## 4. Comparison

| model | A ok / B ok | latency A / B, s | prompt / completion (reasoning) tokens A | B tokens | JSON valid | quote verbatim | Ukrainian notes |
|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | yes / yes | 5.0 / 0.6 | 67 / 63 (0) | 106 / 41 (0) | yes | yes (1.0) | 3 sentences, fluent; "решту приберіть, бо їх потрібно скинути" is slightly illogical |
| gemini-3.1-flash-lite | yes / 503 | 21.8 / - | 67 / 69 (0) | - | - | - | has a chatty preamble "Ось пояснення для новачка:"; otherwise correct and close to a literal translation |
| gemini-3.6-flash | yes / yes | 8.5 / 37.7 | 67 / 1333 (1265) | 106 / 814 (742) | yes | yes (1.0) | natural, adapts wording ("Із наданих карт"), no errors seen |
| gemini-3.7-flash | yes / 503 | 27.4 / - | 67 / 973 (896) | - | - | - | natural, no errors seen |
| gemini-3.8-flash | yes / 503 | 76.2 / - | 67 / 922 (844) | - | - | - | natural, most idiomatic ("залиште на руці"), no errors seen |

n = 1 per cell: this is an availability probe, not a quality evaluation; no differences in quality can be claimed from one sample. Latency of 3.8 includes server load (the preceding attempt was a 503).

## 5. Recommendation
- All three ids are real and callable for this key. They are "thinking" models: 90% of completion tokens are hidden reasoning (about 750-1270 tokens even for a 3-sentence task), 10-20x the cost of the lite models for the same output, and 8-76 s latency. Reasoning tokens count into max_completion_tokens, so the budget must stay >= 2000.
- gemini-3.6-flash: the only one that served both prompts (each after one 503 retry); correct, verbatim quote. Candidate for rare, non-interactive quality tasks (a judge or a final-quality check, content such as overview/checklist when latency does not matter), if its daily quota is confirmed in AI Studio. Not for the chat path (8-38 s).
- gemini-3.7-flash, gemini-3.8-flash: usable but flaky in this run (3 of 4 calls each ended in 503, a 20 RPD cap for 3.8 is documented). Only for offline experiments with retries, as a stronger second opinion; not for the system fallback chain.
- Keep gemini-3.5-flash-lite (chat) and gemini-3.1-flash-lite (content): fast, no reasoning overhead, no 503 for 3.5-lite in this probe (note: 3.1-lite had 4 of 5 calls with 503 during the probe, which fits the earlier "high demand" observation in limits.md).
- Not verified: RPM/RPD of 3.6/3.7 (no 429 was seen in 4 calls); JSON/quote behaviour for 3.7/3.8 and 3.1-lite. Needs the AI Studio rate-limit page or a longer test, which the quota cap forbids.

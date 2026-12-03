# Chat thinking: automatic numbers

Protocol: experiments/chat_thinking.yaml. Runs: T0_R1 = `runs/2026-11-17_demo_think_T0_R1`, T1_R1 = `runs/2026-11-17_demo_think_T1_R1`, T0_R2 = `runs/2026-11-17_demo_think_T0_R2`, T1_R2 = `runs/2026-11-17_demo_think_T1_R2`.

T0 = current (no reasoning); T1 = reasoning_effort low on the chat answer call. The blind judgement (primary metric) is in annotations/chat_thinking_pairs.md (key: annotations/chat_thinking_key.json). Identical pairs (ties, not shown): 0.

| metric | T0_R1 | T1_R1 | T0_R2 | T1_R2 |
|---|---|---|---|---|
| questions answered | 10 | 10 | 10 | 10 |
| median total latency, s | 5.84 | 8.1 | 5.52 | 9.75 |
| mean total latency, s | 20.73 | 13.05 | 9.94 | 12.23 |
| answer requests (provider calls, incl. retries) | 23 | 24 | 22 | 17 |
| answer requests per question | 2.3 | 2.4 | 2.2 | 1.7 |
| mean completion tokens (incl. reasoning) per question | 1125 | 1720 | 1226 | 1151 |
| mean reasoning tokens per question | 0 | 303 | 0 | 212 |
| max reasoning tokens in one call | 0 | 1661 | 0 | 2121 |
| calls cut by max tokens (finish=length) | 0 | 2 | 0 | 0 |
| fallback model used | 0 | 1 | 0 | 1 |
| models | ['gemini-3.1-flash-lite', 'gemini-3.5-flash-lite'] | ['gemini-3.1-flash-lite', 'gemini-3.5-flash-lite'] | ['gemini-3.1-flash-lite', 'gemini-3.5-flash-lite'] | ['gemini-3.1-flash-lite', 'gemini-3.5-flash-lite'] |
| refusals | 0 | 0 | 0 | 0 |
| anomalies (lang/foreign/truncation/parse) | 0 | 0 | 1 | 0 |
| answers with numbers not in sources | 1 | 1 | 1 | 1 |
| mean answer length, chars | 572 | 480 | 543 | 467 |
| mean citations | 3.3 | 3.1 | 3.5 | 2.1 |
| key facts recalled / strict / total (threshold 0.660) | 28 / 23 / 32 | 27 / 25 / 32 | 26 / 22 / 32 | 28 / 26 / 32 |

## Per question latency (s) and reasoning tokens

| question | T0_R1 | T1_R1 | T0_R2 | T1_R2 |
|---|---|---|---|---|
| qd_catan_02 | 29.042s / r0 | 38.648s / r0 | 19.215s / r0 | 30.193s / r0 |
| qd_catan_04 | 7.349s / r0 | 7.038s / r215 | 1.852s / r0 | 4.864s / r0 |
| qd_dominion_05 | 3.803s / r0 | 22.518s / r1153 | 4.489s / r0 | 11.959s / r0 |
| qd_dominion_06 | 6.804s / r0 | 13.183s / r1661 | 16.414s / r0 | 18.852s / r0 |
| qd_pandemic_05 | 85.334s / r0 | 9.163s / r0 | 8.283s / r0 | 15.582s / r0 |
| qd_carcassonne_05 | 2.443s / r0 | 4.339s / r0 | 1.985s / r0 | 6.75s / r0 |
| qd_wingspan_05 | 2.438s / r0 | 2.286s / r0 | 3.659s / r0 | 7.535s / r0 |
| qd_arknova_02 | 62.553s / r0 | 27.958s / r0 | 33.913s / r0 | 20.471s / r2121 |
| qd_arknova_04 | 4.872s / r0 | 2.635s / r0 | 6.543s / r0 | 2.599s / r0 |
| qd_arknova_05 | 2.618s / r0 | 2.741s / r0 | 3.049s / r0 | 3.483s / r0 |

## Anomalies

- T0_R1: none
- T1_R1: none
- T0_R2: qd_dominion_06: foreign
- T1_R2: none

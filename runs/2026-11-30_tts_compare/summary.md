# TTS comparison (2026-11-30)

Protocol: experiments/voice.yaml (tts part). Same 2 Ukrainian answers (75 words); Whisper large-v3-turbo
transcribes the synthetic speech back, word errors = intelligibility (lower is clearer). Listening: Vadym, cache/voice/compare/index.html.

| voice | word errors | synthesis s / audio s |
|---|---|---|
| holos Speaker_12 | 1/75 (1.3%) | 0.85 / 36 |
| holos Speaker_17 | 1/75 (1.3%) | 0.82 / 37 |
| holos Speaker_35 | 1/75 (1.3%) | 0.82 / 36 |
| holos Speaker_36 | 1/75 (1.3%) | 0.86 / 34 |
| holos Speaker_37 | 1/75 (1.3%) | 0.97 / 44 |
| holos Speaker_59 | 1/75 (1.3%) | 0.82 / 36 |
| holos Speaker_78 | 1/75 (1.3%) | 0.97 / 41 |
| holos Гаська Шиян | 1/75 (1.3%) | 0.87 / 34 |
| ttsuk_tetiana | 1/75 (1.3%) | 1.43 / 33 |
| holos Speaker_0 | 2/75 (2.7%) | 0.94 / 34 |
| holos Speaker_1 | 2/75 (2.7%) | 0.91 / 31 |
| holos Speaker_11 | 2/75 (2.7%) | 0.88 / 36 |
| holos Speaker_16 | 2/75 (2.7%) | 0.79 / 35 |
| holos Speaker_18 | 2/75 (2.7%) | 0.92 / 36 |
| holos Speaker_21 | 2/75 (2.7%) | 0.84 / 36 |
| holos Speaker_24 | 2/75 (2.7%) | 0.90 / 28 |
| holos Speaker_26 | 2/75 (2.7%) | 0.93 / 36 |
| holos Speaker_29 | 2/75 (2.7%) | 0.81 / 32 |
| holos Speaker_3 | 2/75 (2.7%) | 0.94 / 37 |
| holos Speaker_30 | 2/75 (2.7%) | 1.00 / 39 |
| holos Speaker_34 | 2/75 (2.7%) | 0.90 / 31 |
| holos Speaker_42 | 2/75 (2.7%) | 1.01 / 32 |
| holos Speaker_43 | 2/75 (2.7%) | 0.92 / 34 |
| holos Speaker_53 | 2/75 (2.7%) | 0.78 / 34 |
| holos Speaker_56 | 2/75 (2.7%) | 0.86 / 32 |
| holos Speaker_67 | 2/75 (2.7%) | 0.93 / 33 |
| holos Speaker_69 | 2/75 (2.7%) | 0.90 / 37 |
| holos Speaker_84 | 2/75 (2.7%) | 0.85 / 32 |
| ttsuk_mykyta | 2/75 (2.7%) | 0.42 / 41 |
| ttsuk_lada | 4/75 (5.3%) | 0.35 / 30 |
| piper_medium_spk0 | 12/75 (16.0%) | 0.86 / 30 |
| piper_medium_spk1 | 13/75 (17.3%) | 1.10 / 40 |
| piper_serhiy_high | 13/75 (17.3%) | 4.45 / 31 |
| piper_medium_spk2 | 15/75 (20.0%) | 1.01 / 35 |

Holos voices: all 27 between 1/75 and 2/75 (at the floor of this measure) -> choice by ear. Vadym: HolosTTS best by ear.

## English (scripts/system_tts_compare_en.py)

| voice | word errors | synthesis s / audio s |
|---|---|---|
| kokoro_af_bella | 0/100 (0.0%) | 1.82 / 32 |
| kokoro_af_nicole | 0/100 (0.0%) | 1.7 / 50 |
| kokoro_bf_emma | 0/100 (0.0%) | 1.51 / 29 |
| piper_lessac | 0/100 (0.0%) | 1.08 / 27 |
| kokoro_af_heart | 2/100 (2.0%) | 0.38 / 32 |
| kokoro_af_sarah | 2/100 (2.0%) | 1.52 / 32 |
| kokoro_am_fenrir | 2/100 (2.0%) | 1.63 / 31 |
| kokoro_am_michael | 2/100 (2.0%) | 1.65 / 35 |
| kokoro_am_puck | 2/100 (2.0%) | 1.54 / 30 |
| kokoro_bm_fable | 2/100 (2.0%) | 1.55 / 28 |
| kokoro_bm_george | 2/100 (2.0%) | 1.55 / 34 |

# T4.6: Gemini limits, Groq 20b quota, Ollama (2026-10-08)

Full text: reports/limits.md section 9; tables: reports/tables/p4_local_vs_remote.csv, p4_throughput.csv; models: reports/gemini_models.md.
Raw records: results.jsonl (sections gemini_calls/rpm/tpm/idcheck, groq_headers, local_*).

- Gemini 429 bodies: gemini-3.8-flash RPM 5 and RPD 20; gemini-3.5-flash-lite RPM 15 (quotaValue). TPM and RPD of Flash Lite not measured (given by the user: 250K / 500). The 20 requests/day of gemini-3.8-flash were used up by the probe BEFORE the instruction not to measure by exhaustion arrived.
- Groq: gpt-oss-120b and gpt-oss-20b have separate request and token-per-minute counters (headers). TPD per model: not visible in headers (assumption per Groq docs).
- Ollama qwen3:8b (6.2 GB VRAM, 57.5 gen tok/s, 3.4 s per doc_type request): add-on kind 17/20 (gpt-oss-120b low: 16/20); block typing agreement with 120b 14/20 = 70% (agreement, not accuracy; 20 blocks). qwen3:14b not pulled (23.4 GB free < 25).
- Pilot LLM days (parallel models): scenario A 5.65 (bottleneck gpt-oss-120b TPD), scenario B 5.65 (local Qwen ~0.2 GPU h). Old distribution (T4.4): 9.11.

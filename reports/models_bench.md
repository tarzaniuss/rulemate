# P0: порівняння моделей ембедингів і reranker-ів (T0.6)

Прогін: `runs/2026-10-08_models_bench` (скрипт `scripts/bench_models.py`). RTX 4070 12 ГБ, fp16 (де не вказано інше), max_length 512. Швидкість: 300 реальних чанків (structural, pymupdf_layout2), прогрів не враховано. Пам'ять = пікова `max_memory_allocated` під час прогону (разом із вагами). EN-UA: 3 пари перекладів (одна з «монастир/monastery»); «пов'язані» = середня косинусна близькість перекладів, «непов'язані» = середня для EN_i-UA_j, i≠j (лише 3 пари, тож це орієнтир, не статистика).

## Ембединги

| Модель | Доступність | Параметри, млн | dim | фрагм./с (b16) | фрагм./с (b32) | EN-UA пов'язані | EN-UA непов'язані | Пам'ять GPU, ГБ |
|---|---|---|---|---|---|---|---|---|
| bge-m3 | ok | 567.8 | 1024 | 247.5 | 226.7 | 0.833 | 0.504 | 1.418 |
| qwen3-embedding-0.6b | ok | 595.8 | 1024 | 84.9 | 86.4 | 0.66 | 0.361 | 3.283 |
| multilingual-e5-large-instruct | ok | 559.9 | 1024 | 219.0 | 210.6 | 0.914 | 0.795 | 1.404 |
| embeddinggemma-300m | ok | 307.6 | 768 | 201.4 | 176.8 | 0.729 | 0.35 | 1.177 |

## Reranker-и (30 кандидатів на запит, 10 запитів)

| Модель | Доступність | Параметри, млн | с/запит (середнє) | с/запит (p95) | Пам'ять GPU, ГБ |
|---|---|---|---|---|---|
| bge-reranker-v2-m3 | ok | 567.8 | 0.194 | 0.204 | 1.177 |
| qwen3-reranker-0.6b | ok | 595.8 | 0.703 | 0.765 | 3.129 |

## Нотатки

- **bge-m3** (BAAI/bge-m3, float16): середня довжина чанка 225.4 токенів (обрізка 512)
- **qwen3-embedding-0.6b** (Qwen/Qwen3-Embedding-0.6B, float16): documents/symmetric texts without instruction (instruction is for queries only); середня довжина чанка 225.2 токенів (обрізка 512)
- **multilingual-e5-large-instruct** (intfloat/multilingual-e5-large-instruct, float16): 'query: ' prefix on all texts (symmetric/passage-like use; the instruct format 'Instruct: ..\nQuery: ..' is for queries only); середня довжина чанка 225.4 токенів (обрізка 512)
- **embeddinggemma-300m** (google/embeddinggemma-300m, bfloat16): bf16 instead of fp16 (Gemma3 is unstable in fp16); document prompt from model card; середня довжина чанка 225.7 токенів (обрізка 512)
- **bge-reranker-v2-m3** (BAAI/bge-reranker-v2-m3, float16): max_length 512, batch 10
- **qwen3-reranker-0.6b** (Qwen/Qwen3-Reranker-0.6B, float16): max_length 512, batch 10

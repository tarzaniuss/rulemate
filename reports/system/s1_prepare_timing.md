# S1 fast stage timing (Catan, measured by test_catan_real_bge_m3_timing)

Device: cuda; bge-m3 fp16; chunks: 59; pages: 16

| stage | seconds |
|---|---|
| download | 0.02 |
| scan_check | 0.25 |
| parse+chunk | 21.71 |
| ingest_total_db | 21.11 |
| model_load | 19.78 |
| embed+qdrant | 1.87 |
| rerun | 0.06 |

`ingest_total_db` repeats parse+chunk (+DB write), not additive; `embed+qdrant` = embedding all chunks + upsert; `rerun` = presence check only (no encoding).

# Upload smoke (real bge-m3 + real LLM for /ask only; no classification calls)

Run: in-process FastAPI TestClient against the dev DB/Qdrant, script log `runs/upload_smoke_log.txt`
(2026-10-10). File: `data/seed_pdfs/carcassonne.pdf` (6 pages), uploaded with title "Тест".

- `POST /api/games/upload` -> game_id 8 + job_id; the same file again -> the same game_id and job_id (no duplicate).
- Document id `game-94ca7517` (title has no Latin letters -> slug fallback `game`), source_url `local:upload`,
  classified_by `user`, role base. Prepare (ingest + index, local file, no download): 20.6 s -> game `ready`,
  `ask_ready=true`, pages 6.
- `GET /api/games` item: status ready, documents_count 1, pages_total 6, is_custom true.
- `/ask` "How many points does a completed city score?": 200, not a refusal, 3 citations (pages 4-5, quotes
  "Each tile in a completed city is worth 2 points."), prompt 2982 + completion 183 tokens (<= 6000), gemini-3.5-flash-lite.
- `DELETE /api/games/8` -> 204; then GET -> 404; PDF file removed; Qdrant points removed (also asserted in
  `tests/test_library.py`).

Design: no new column and no migration; a game is custom when its base document has `source_url = 'local:upload'`.
Ingest never downloads `local:` documents (missing file -> error). A scanned upload fails the job with
`unsupported_scan: ...` and the game becomes `failed`.

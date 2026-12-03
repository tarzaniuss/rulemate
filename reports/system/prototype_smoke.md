# Prototype smoke (main DB rulesapp:5433, 5 pilot games)

Prepare: `conda run -n rag python -m rulesapp.prepare_pilot` (log: runs/dev_prepare_pilot.log). Total 147 s on RTX 4070
(catan 56 s incl. bge-m3 load, dominion 21, pandemic 17, carcassonne 23, wingspan 30). 19 documents, all games `ready`.
Backend: `uvicorn rulesapp.main:app --port 8000 --app-dir app/backend` (models are warmed in a background thread at start).

| Request | Result |
|---|---|
| GET /api/status | db ok, qdrant ok, llm_mode fake / real |
| GET /api/catalog/search?q=cat | Catan (id 1, ready, 4 docs) first, then rule-book.org api_results |
| GET /api/games/1 | card with documents grouped base / expansion / unknown (starfarers) |
| POST /api/games/1/ask (fake) | first call 22 s (model load, before warmup), second 0.64 s |
| POST /api/games/1/ask real, "How many resource cards do you get for a city in Catan?" | 6.9 s; answer: city = 2 cards; citation catan p.5 "Cities produce twice as many resources as settlements." verified=true, page_match=true; model gemini-3.5-flash-lite, prompt 2810 + completion 65 tokens |
| GET /api/documents/catan/pdf | 200 application/pdf (6.9 MB); carcassonne (copied from data/seed_pdfs) 200 |
| GET /api/documents/catan/highlight?page=5&quote=Cities... | 1 rect, page_size 606x786 |

Frontend (not changed): all calls used in app/web/src match existing endpoints; Vite proxies /api -> :8000; CORS allows :5173.
Tests: `pytest app/backend/tests -m "not slow"` 109 passed; `pytest tests -q` 388 passed.

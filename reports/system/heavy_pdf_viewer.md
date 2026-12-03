# Fast viewer for heavy PDFs (measurement)

Date 2026-10-11. Document: `ark-nova` (game_id 12), 52 MB, 19 pages. Backend `GET /api/documents/{id}/page-image` (PyMuPDF, JPEG q82, disk cache `data/page_cache/`), UI in image mode (`heavy` = file > 12 MB). Chromium via Playwright, vite dev + local backend (RULESAPP_LLM=fake), click on "next" until the new `<img>` is fully loaded. Cache cleared before the first run. Pages 2..7 after opening page 1; the viewer prefetches N-1, N+1, N+2.

| run | time to show, ms, pages 2..7 |
|---|---|
| 1280 px, empty cache (scale 1.6) | 43 28 1047 29 27 609 |
| 1280 px, warm cache | 34 22 31 29 28 28 |
| 390 px, partly warm (scale 1.0 pages 1-2 only) | 43 28 931 21 29 169 |

Reading: with cache or after prefetch, a page appears in ~20-45 ms. Slow values (0.6-1.0 s) are pages the user reached faster than the prefetch finished (clicks every ~150 ms in the script, nothing was rendered ahead); this is the server render time (0.3-0.5 s plus transfer). Jpeg size is about 250-300 KB per page at scale 1.6; the 8 pages cached at two scales took 4.4 MB.
Script was ad hoc (not committed); e2e test with a mocked heavy document: `app/web/e2e/rules.spec.ts` (last test), screenshot `reports/ui/heavy-pdf-viewer.png`.

# Corpus Summary — T1.4

**Run:** 2026-10-07_corpus  
**Status:** ✓ Done (51/51 documents, 0 errors)

## Overview

| Metric | Value |
|--------|-------|
| **Total documents** | 51 |
| **Total pages** | 584 |
| **Scanned documents** | 3 |
| **Non-English documents** | 4 |
| **Download errors** | 0 |

## Distribution by Group

| Group | Count | Pages | Scans |
|-------|-------|-------|-------|
| **main** | 12 | 146 | 0 |
| **addon_test** | 14 | 119 | 0 |
| **random** | 25 | 319 | 3 |
| **Total** | **51** | **584** | **3** |

## Distribution by Kind

| Kind | Count |
|------|-------|
| standalone | 12 |
| expansion | 10 |
| appendix | 3 |
| standalone_compatible | 1 |
| не визначено (kind = null, визначить класифікатор у P5) | 25 |

## Distribution by Language

| Language | Count | Documents |
|----------|-------|-----------|
| en (English) | 44 | - |
| de (German) | 2 | space-planets-rgle, kingdomino-rgle-multilingue |
| fr (French) | 2 | 7-wonders-babel-mimrod-goodie, farm--furious-rgle-multilingue |
| unknown | 3 | - |

## Scanned Documents (3)

> Low OCR quality expected; requires parser robustness testing

1. `vikings-saga-rgle` (group: random, lang: unknown, 9 pages)
2. `risk-star-wars` (group: random, lang: unknown, 14 pages)
3. `dictopia-fiche-de-score` (group: random, lang: unknown, 1 page)

## Non-English Documents (4)

> Will require language detection & multilingual parsing validation

1. `7-wonders-babel-mimrod-goodie` — French (group: addon_test, 1 page)
2. `space-planets-rgle` — German (group: random, 28 pages)
3. `farm--furious-rgle-multilingue` — French (group: random, 24 pages)
4. `kingdomino-rgle-multilingue` — German (group: random, 28 pages)

## Data Files Generated

- `data/registry.jsonl` — 51 document records (24 KB)
- Log: `runs/2026-10-07_corpus/log.txt` (~600 lines)

## Next Steps (P0/P1)

1. ✓ Corpus downloaded & registered
2. → Parse all documents with `PdfplumberParser` + `PyMuPDFParser`
3. → Extract blocks (title, text, section, images)
4. → Validate on scans & non-English (language detection, OCR fallback)
5. → Chunk & embed → index in Qdrant

---

*Generated: 2026-10-07 | Script: `scripts/corpus_summary.py`*

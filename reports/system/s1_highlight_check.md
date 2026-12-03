# S1.6 highlight check

Script: `scripts/s1_highlight_check.py [N]` (evidence quotes from `annotations/questions/*.jsonl` except `dev_*` translations, unique, PDFs from `data/pdfs`, seeded shuffle).

- Sample of 20 quotes: **20/20** with rects found.
- All 135 unique quotes with a local PDF: **135/135** (before the fix below: 134/135).
- The one miss before the fix was `catan` p.3 ("...turn it's built."): the annotation has a corrupted apostrophe (U+FFFD) and the page is multi-column, so the geometric word sort interleaved columns. Fixed by dropping U+FFFD from the quote and also trying the PDF's native block order. No quotes remain unfound.

Method: `search_for` on the pre-normalised quote; then normalised word-sequence alignment against `get_text("words")` (handles line breaks, ligatures, apostrophes, hyphenation); then partial windows (8, 4 words) with >= 50% coverage.

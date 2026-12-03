# T2.10e: why pymupdf_layout2 beats pymupdf_layout (P8 v2, structural chunking, bge-m3, scope A)

Source: runs\2026-10-08_p8_parser_choice_v2\results.jsonl (ranks, no re-search for parts 1-3). Questions with evidence and results for both: 67. Recall@5 (>=1 evidence hit): pymupdf_layout 0.791, pymupdf_layout2 0.940. Hit = same rule as P8 (page + >=80% quote words).

## 1. Question classes

| class | n |
|---|---|
| fixed | 11 |
| broken | 1 |
| same_hit | 52 |
| same_miss | 3 |

fixed = v1 misses top-5, v2 hits; broken = reverse; rest = same outcome.

## 2. Fixed questions: evidence page and hit chunk

n = 11 (evidence item = first one hit by v2 in top-5 and not by v1).

- Page blocks changed (region) on the evidence page: >=1 in 7 of 11; mean 1.8 of 22.6 blocks.
- Quote words found in v1 picture blocks of that page (cov >= 0.8): 0 of 11.
- v1 had a chunk on the page with >=80% of the quote: 11 of 11; v2: 11 of 11.
- Hit chunk size, tokens (median): v1 closest chunk 260, v2 304; blocks per chunk (median) 9 vs 8; non-empty section_path 11 vs 11 of 11.
- Rank (median) v1: 7.0 (outside top-10 in 4); v2: 1.0.
- Page context: chunks on the evidence page v1 17.0 vs v2 4.1; mean chunk tokens v1 247 vs v2 239.

## 3. Main cause per fixed question

| cause | n | meaning |
|---|---|---|
| page_interleaving | 9 | v1 blocks have per-page `order`, so v1 chunks mix several pages (v1 artifact) |
| completeness | 0 | text from picture blocks is now in chunks |
| structure | 2 | different chunk boundaries/size (text was already in a chunk) |
| section_path | 0 | section_path/headings changed |
| other | 0 | other |

Order of rules: page_interleaving (closest v1 chunk spans >= 3 pages) > completeness (v1 best chunk cov < 0.8 <= v2) > structure (hit chunk text differs) > section_path > other.

## 4. Ablation (scope A, post-processing of v1 blocks, same chunking/embedding/retrieval/metric code as P8)

Picture rules rebuilt from v1 vs stored v2 blocks (12 scope-A documents, 150 v1 picture blocks): of 2610 matched blocks, 1 differ in region and 439 in header_level (header_level differences come from the whole-document re-parse of v2). v1 blocks with a unique `order` per document: 0 of 12 documents.

| variant | rule | chunks | median tok | Recall@5 [95% CI] | fixed vs v1 | broken vs v1 |
|---|---|---|---|---|---|---|
| v1 | pymupdf_layout blocks as stored (reproduces P8) | 367 | 219 | 0.791 [0.687, 0.896] | 0 | 0 |
| v1_pageorder | v1 blocks, `order` renumbered by (page, order) only; no other change | 401 | 181 | 0.940 [0.881, 0.985] | 11 | 1 |
| pageorder+text_only | v1_pageorder + only picture blocks classified 'text' are promoted | 435 | 195 | 0.925 [0.851, 0.985] | 10 | 1 |
| pageorder+title_only | v1_pageorder + only picture blocks classified 'title' are promoted | 403 | 181 | 0.940 [0.881, 0.985] | 11 | 1 |
| pageorder+titles_as_text | v1_pageorder + 'title' and 'text' picture blocks promoted as plain text (no headings) | 435 | 195 | 0.910 [0.836, 0.970] | 10 | 2 |
| pageorder+no_noise_filter | v1_pageorder + noise rule off: every picture block becomes text/title | 440 | 193 | 0.940 [0.881, 0.985] | 11 | 1 |
| pageorder+all_rules | v1_pageorder + all picture rules (v1 header levels, no whole-doc re-parse) | 440 | 193 | 0.940 [0.881, 0.985] | 11 | 1 |
| v2_stored | stored pymupdf_layout2 blocks (whole-doc re-parse: also other header levels, extra blocks) | 440 | 193 | 0.940 [0.881, 0.985] | 11 | 1 |

## 5. Examples (quote head <= 120 chars)

- `ag_carcassonne_02` (Carcassonne, fact), cause **page_interleaving**, rank 10 -> 2, carcassonne p.6: 0/21 blocks changed; v1 closest chunk cov 1.0 (328 tok, 15 blocks) vs v2 hit chunk cov 1.0 (331 tok, 9 blocks). Quote: "Each incomplete monastery is worth 1 point plus 1 point per adjacent tile, just like during the game."
- `bgg_catan_02` (Catan, fact), cause **page_interleaving**, rank None -> 5, catan p.7: 3/26 blocks changed; v1 closest chunk cov 1.0 (248 tok, 10 blocks) vs v2 hit chunk cov 1.0 (269 tok, 8 blocks). Quote: "You can play the card at any time, even before you roll the dice."
- `bgg_dominion_05` (Dominion, expansion), cause **page_interleaving**, rank 6 -> 1, dominion-intrigue p.7: 0/14 blocks changed; v1 closest chunk cov 1.0 (275 tok, 4 blocks) vs v2 hit chunk cov 1.0 (304 tok, 6 blocks). Quote: "Use 15 Provinces in the Supply for a 5-player game and 18 Provinces in the Supply for a 6-player game. All other Victory"
- `ag_pandemic_05_uk` (Pandemic, ukrainian), cause **page_interleaving**, rank 7 -> 2, pandemic p.6: 3/27 blocks changed; v1 closest chunk cov 1.0 (233 tok, 9 blocks) vs v2 hit chunk cov 1.0 (305 tok, 7 blocks). Quote: "If the city already has cubes of this color, do not add 3 cubes to it. Instead, add just enough cubes so that it has 3 c"

## Conclusion

The gain (Recall@5 0.791 -> 0.940, 11 fixed, 1 broken of 67) is NOT caused by the picture-block rules of pymupdf_layout2. The stored v1 blocks (parsed page by page) have `order` restarting on every page and none of the 12 scope-A documents has unique orders, so structural chunking (which sorts by `order`) mixes several pages in one chunk: on the evidence page v1 has 17.0 chunks vs 4.1 in v2, and 9 of 11 fixed questions are classed page_interleaving. Renumbering v1 `order` by (page, order) alone (no other change) gives 0.940, exactly as v2; the picture rules on top add nothing (title-only 0.940, all rules 0.940, text-only 0.925, titles-as-text 0.910). In the 11 fixed cases 0 have the quote in v1 picture blocks and v1 already had a chunk with >=80% of the quote; so this is an artifact of the v1 baseline (a block-ordering bug of the per-page run), not "more complete text". The fair v1 baseline for P8 is therefore v1_pageorder (0.940); any other parser run page by page with per-page `order` (check mineru, layout_residual, textlayer) may be affected the same way.
Leakage: pymupdf_layout2.py has a single commit (12921fd); its docstring states constants (1.2, 8 words, <=2 chars) were fixed a priori on the 14 gold pages, and no question ids or question-specific text appear in the code. Because the gain does not come from these rules, leakage is not relevant to the observed difference. This was checked only from code/comments/git log, not from the author's intent.

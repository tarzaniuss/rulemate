# Layout gold evaluation (T2.8)

Gold: 14 pages of annotations/parsing. Command: `python scripts/eval_layout_gold.py --runs runs/2026-10-07_parse_textlayer,runs/2026-10-07_parse_pymupdf_layout,runs/2026-10-08_parse_docling,runs/2026-10-08_parse_mineru,runs/2026-10-08_parse_mineru_vlm --out runs/2026-10-08_parse_gold/`.

## Main table (ambiguous gold blocks excluded)

| parser | pages | title F1 strict | title F1 lenient | levels agree | region macro-acc | sidebar | caption | header_footer | Kendall tau | not found |
|---|---|---|---|---|---|---|---|---|---|---|
| textlayer | 14/14 | n/a | n/a | n/a (0 pairs) | 0.14 | 0% | 0% | 0% | 0.80 (14 pg) | 0% |
| pymupdf_layout | 14/14 | 0.97 | 0.99 | 95% (81 pairs) | 0.67 | 0% | 0% | 93% | 0.81 (14 pg) | 7% |
| docling | 14/14 | 0.90 | 0.92 | 0% (79 pairs) | 0.34 | 0% | 0% | 67% | 0.87 (12 pg) | 45% |
| mineru | 14/14 | 0.92 | 0.93 | 0% (78 pairs) | 0.53 | 0% | 8% | 73% | 0.97 (13 pg) | 25% |
| mineru_vlm | 12/14 | 0.81 | 0.83 | 0% (52 pairs) | 0.52 | 0% | 8% | 85% | 0.85 (11 pg) | 27% |

## Title precision / recall (strict | lenient)

| parser | P strict | R strict | P lenient | R lenient |
|---|---|---|---|---|
| textlayer | n/a | 0.00 | n/a | 0.00 |
| pymupdf_layout | 0.97 | 0.97 | 0.99 | 0.99 |
| docling | 0.91 | 0.90 | 0.92 | 0.91 |
| mineru | 0.90 | 0.94 | 0.91 | 0.96 |
| mineru_vlm | 0.72 | 0.94 | 0.73 | 0.96 |

## Region accuracy per class (share of gold blocks of the class labelled correctly; n in header)

| parser | text (n=127) | title (n=42) | sidebar (n=44) | caption (n=13) | table (n=35) | picture (n=68) | header_footer (n=15) |
|---|---|---|---|---|---|---|---|
| textlayer | 100% | 0% | 0% | 0% | 0% | 0% | 0% |
| pymupdf_layout | 87% | 100% | 0% | 0% | 100% | 85% | 93% |
| docling | 70% | 95% | 0% | 0% | 3% | 0% | 67% |
| mineru | 93% | 98% | 0% | 8% | 97% | 0% | 73% |
| mineru_vlm | 79% | 97% | 0% | 8% | 97% | 0% | 85% |

Note: n differs slightly between parsers only if a page is missing; the header shows the first parser.

## Same metrics including ambiguous gold blocks

| parser | title F1 strict | title F1 lenient | levels agree | region macro-acc | Kendall tau |
|---|---|---|---|---|---|
| textlayer | n/a | n/a | n/a | 0.14 | 0.81 |
| pymupdf_layout | 0.96 | 0.98 | 94% | 0.67 | 0.82 |
| docling | 0.88 | 0.89 | 0% | 0.33 | 0.86 |
| mineru | 0.92 | 0.93 | 0% | 0.52 | 0.97 |
| mineru_vlm | 0.82 | 0.83 | 0% | 0.52 | 0.85 |

## Data coverage

- textlayer: 14/14 pages evaluated
- pymupdf_layout: 14/14 pages evaluated
- docling: 14/14 pages evaluated
- mineru: 14/14 pages evaluated
- mineru_vlm: 12/14 pages evaluated; no data for: pandemic-on-the-brink_p6, pandemic_p6

## Rules

- **Matching**: each gold block is matched to parser blocks of the same page by the share of the GOLD block area covered by the parser block (threshold 0.5); the block with the largest share wins (ties: larger IoU). No pair = `not found`: counts as an error for region and title, and is reported separately (`not found` = unmatched share of non-ambiguous gold blocks).
- **Headings** are scored at heading-line level. Gold headings = gold `title` blocks plus every `heading_text` line of fused blocks (also trailing headings in text blocks). Pure title: found if the best-matching parser block has region=title (same for strict and lenient). Fused heading, strict: a parser `title` block with >= 80% of the heading words AND >= 50% of its own words belonging to the heading (the parser separated the heading line). Lenient: any parser `title` block with >= 80% of the heading words. The glyph after a hair space (U+200A) in `heading_text` is dropped. Precision = used parser title blocks / all parser title blocks on gold pages.
- **Levels**: for strictly found headings with a gold level (for a fused block only its first heading line has one), all pairs with different gold levels: the parser must give the same sign of the difference (equal parser levels = disagreement). n/a if the parser gives no levels (textlayer).
- **Region**: accuracy per class (recall), macro-average over the 7 classes. Fused/trailing-heading blocks are left out of the confusion matrix. Parsers that do not emit picture text get picture = 0% by this rule.
- **Order**: only blocks with score_order=true that have a pair; Kendall tau-b between gold `order` and the parser `order` of the paired block; mean over pages with >= 2 such blocks.
- **Ambiguous** gold blocks are excluded from the main table (and parser titles lying on them are not counted as false positives); the second table includes them.
- Gold is a draft by one annotator plus one reviewer (14 pages); small differences between parsers are not significant.

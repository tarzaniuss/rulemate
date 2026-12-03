# Layout gold evaluation (T2.8)

Gold: 14 pages of annotations/parsing. Command: `python scripts/eval_layout_gold.py --runs runs/2026-10-07_parse_textlayer,runs/2026-10-07_parse_pymupdf_layout,runs/2026-10-08_parse_layout_residual,runs/2026-10-08_parse_pymupdf_layout2,runs/2026-10-08_parse_layout_residual2 --out runs/2026-10-08_parse_gold_v4/`.

## Main table (ambiguous gold blocks excluded)

| parser | pages | title F1 strict | title F1 lenient | levels agree | region macro-acc | sidebar | caption | header_footer | Kendall tau | not found |
|---|---|---|---|---|---|---|---|---|---|---|
| textlayer | 14/14 | n/a | n/a | n/a (0 pairs) | 0.14 | 0% | 0% | 0% | 0.80 (14 pg) | 0% |
| pymupdf_layout | 14/14 | 0.97 | 0.99 | 95% (81 pairs) | 0.67 | 0% | 0% | 93% | 0.81 (14 pg) | 7% |
| layout_residual | 14/14 | 0.97 | 0.99 | 95% (81 pairs) | 0.66 | 0% | 0% | 93% | 0.80 (14 pg) | 7% |
| pymupdf_layout2 | 14/14 | 0.96 | 0.97 | 95% (81 pairs) | 0.58 | 0% | 0% | 93% | 0.81 (14 pg) | 7% |
| layout_residual2 | 14/14 | 0.96 | 0.97 | 95% (81 pairs) | 0.58 | 0% | 0% | 93% | 0.81 (14 pg) | 7% |

## Title precision / recall (strict | lenient)

| parser | P strict | R strict | P lenient | R lenient |
|---|---|---|---|---|
| textlayer | n/a | 0.00 | n/a | 0.00 |
| pymupdf_layout | 0.97 | 0.97 | 0.99 | 0.99 |
| layout_residual | 0.97 | 0.97 | 0.99 | 0.99 |
| pymupdf_layout2 | 0.94 | 0.97 | 0.96 | 0.99 |
| layout_residual2 | 0.94 | 0.97 | 0.96 | 0.99 |

## Region accuracy per class (share of gold blocks of the class labelled correctly; n in header)

| parser | text (n=127) | title (n=42) | sidebar (n=44) | caption (n=13) | table (n=35) | picture (n=68) | header_footer (n=15) |
|---|---|---|---|---|---|---|---|
| textlayer | 100% | 0% | 0% | 0% | 0% | 0% | 0% |
| pymupdf_layout | 87% | 100% | 0% | 0% | 100% | 85% | 93% |
| layout_residual | 87% | 93% | 0% | 0% | 100% | 87% | 93% |
| pymupdf_layout2 | 88% | 100% | 0% | 0% | 100% | 22% | 93% |
| layout_residual2 | 88% | 100% | 0% | 0% | 100% | 24% | 93% |

Note: n differs slightly between parsers only if a page is missing; the header shows the first parser.

## Same metrics including ambiguous gold blocks

| parser | title F1 strict | title F1 lenient | levels agree | region macro-acc | Kendall tau |
|---|---|---|---|---|---|
| textlayer | n/a | n/a | n/a | 0.14 | 0.81 |
| pymupdf_layout | 0.96 | 0.98 | 94% | 0.67 | 0.82 |
| layout_residual | 0.96 | 0.98 | 94% | 0.66 | 0.81 |
| pymupdf_layout2 | 0.95 | 0.97 | 94% | 0.58 | 0.82 |
| layout_residual2 | 0.95 | 0.97 | 94% | 0.58 | 0.82 |

## Data coverage

- textlayer: 14/14 pages evaluated
- pymupdf_layout: 14/14 pages evaluated
- layout_residual: 14/14 pages evaluated
- pymupdf_layout2: 14/14 pages evaluated
- layout_residual2: 14/14 pages evaluated

## Rules

- **Matching**: each gold block is matched to parser blocks of the same page by the share of the GOLD block area covered by the parser block (threshold 0.5); the block with the largest share wins (ties: larger IoU). No pair = `not found`: counts as an error for region and title, and is reported separately (`not found` = unmatched share of non-ambiguous gold blocks).
- **Headings** are scored at heading-line level. Gold headings = gold `title` blocks plus every `heading_text` line of fused blocks (also trailing headings in text blocks). Pure title: found if the best-matching parser block has region=title (same for strict and lenient). Fused heading, strict: a parser `title` block with >= 80% of the heading words AND >= 50% of its own words belonging to the heading (the parser separated the heading line). Lenient: any parser `title` block with >= 80% of the heading words. The glyph after a hair space (U+200A) in `heading_text` is dropped. Precision = used parser title blocks / all parser title blocks on gold pages.
- **Levels**: for strictly found headings with a gold level (for a fused block only its first heading line has one), all pairs with different gold levels: the parser must give the same sign of the difference (equal parser levels = disagreement). n/a if the parser gives no levels (textlayer).
- **Region**: accuracy per class (recall), macro-average over the 7 classes. Fused/trailing-heading blocks are left out of the confusion matrix. Parsers that do not emit picture text get picture = 0% by this rule.
- **Order**: only blocks with score_order=true that have a pair; Kendall tau-b between gold `order` and the parser `order` of the paired block; mean over pages with >= 2 such blocks.
- **Ambiguous** gold blocks are excluded from the main table (and parser titles lying on them are not counted as false positives); the second table includes them.
- Gold is a draft by one annotator plus one reviewer (14 pages); small differences between parsers are not significant.

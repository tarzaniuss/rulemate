# Parsing layout gold (draft, P2)

Draft annotations of page layout for comparing parsers. Status: `checked_by: "checker"` (draft by LLM annotator, independently reviewed; review table in `review.md`, applied: `review_applied`, `corrections_applied`). Vadym should still spot-check pandemic-on-the-brink p6 and catan p4 (levels). Validation: `python scripts/check_layout_gold.py`. PNG overlays are in `png/` (git-ignored: copyrighted pages). Re-create one with:

    python scripts/render_layout_png.py --doc <doc_id> --page <p> [--dump]

`--dump` prints the textlayer block index, bbox and text of each block. The number drawn on the PNG is the block index (`:bN` suffix of `block_id`).

## File format `<doc_id>_p<page>.json`

Top level: `document_id`, `page`, `pdf_sha256` (from `data/registry.jsonl`), `source_parser` ("textlayer"), `annotator`, `checked_by`, `created_at`, `notes` (page-specific remarks and doubts), `blocks`.

The units are the blocks of `TextLayerParser` (PyMuPDF `get_text("dict", sort=True)`, one block = one unit). They are the common base for all candidate parsers. Per block:

| field | meaning |
|---|---|
| `block_id`, `bbox`, `text_preview` | identity (first 60 chars of text) |
| `region` | `text`, `title`, `sidebar`, `caption`, `table`, `picture`, `header_footer` (as in `Block`) |
| `header_level` | 1/2/3 for `title`, else null |
| `order` | correct reading order of the page, 0..n-1; null for `picture` and `header_footer` blocks |
| `section` | text of the nearest governing heading (see rules); null for header_footer |
| `merge_with` | block_id of the block this one is a logical continuation of (textlayer cut one paragraph/box in two); chains are allowed |
| `split_note` | free text when one textlayer block really contains two different areas (e.g. heading fused with body text) |
| `heading_text` | exact heading string (list if two headings) for blocks fused heading+body and body blocks with a trailing heading; else null. Score headings at heading-line level (parser block starts with / contains it), strict and lenient reported separately |
| `ambiguous` | true for flagged doubtful cases (Pandemic "!" boxes, Catan B/C, Carcassonne expansion p2 block 11, Dominion p2 callouts, Wingspan EE p4 block 7, Intrigue p3 block 6); report metrics with and without |
| `score_order` | false when the order is not to be scored (Dominion p2 card diagram: all blocks except 0-2; blocks with order null) |
| `section_continued` | true when the governing heading is not on the page or is an image (Dominion p2, Dominion p7, Catan p4 blocks 1,4,9, Pandemic p6 blocks 17,19,21,24); exclude from section scoring |

## Decision rules

- **title**: a heading line set apart by font/size/colour/banner. **header_level = rank of the heading's visual style (font size / weight / colour / banner) among the headings of the page, consistent across pages of the same document**, not the semantic nesting; same style = same level; deeper than 3 is capped at 3. Compare levels as relative order (<, =, >) between heading pairs; exact match secondary. Bold run-in lead-ins ("1. Increase:", "Hidden Actions:") are NOT headings. A block that contains a heading plus its body (fusion) is labelled `title` with its level, a `split_note` and `heading_text`; a body block with a heading at its end is `text` plus `split_note` and `heading_text`. A standalone bold line that is a heading only by meaning (Intrigue p3 block 6) is level 3 and `ambiguous`. Headings that are images (e.g. Dominion "Goal") are not in the text layer, so they are not annotated as blocks (see page notes).
- **sidebar**: text visually set apart from the main flow: a separate narrow column of side summaries (Dominion), a coloured/framed callout box, an icon-flagged warning or a designer's note, example boxes outside the main column (Pandemic). Inline italic "Important/Tip/Hint/Example" paragraphs without a frame or colour change stay `text`.
- **caption**: text that labels or explains a figure, decided by style/position (arrow callouts, counts printed under card images in all games, labels such as "Illustration C", italic notes next to tile pictures); non-italic body-font sentences inside a box are `text`: "Illustration C", italic notes next to tile pictures, callouts with arrows pointing at a picture, counts printed under card images.
- **table**: cells of a grid/aligned columns (including count tables with dot leaders).
- **picture**: text that lies inside a raster image (card text on a card picture, map labels, number badges on tiles). Order = null.
- **header_footer**: page numbers, print-file slugs. Order = null.
- **order**: single column: top to bottom. Multi-column: left column fully, then the right column. Narrow side-summary columns: directly after the paragraph they stand beside. Callout boxes: ordered by top edge, even across columns. Tables: row by row (left cell to right cell). Captions after the figure's neighbouring body text. The order inside card diagrams (Dominion p2) is inherently arbitrary; the checker should not weigh it heavily.
- **section**: the heading text of the nearest heading above in reading order within the same column, except when meaning clearly says otherwise (noted in `notes`). A title block's section is its own text. For blocks continuing from the previous page the section is marked as continued or taken from the visible context.
- **merge_with**: set on the second and later parts. Block fragments that textlayer cut from one paragraph (Dominion first-line blocks, Wingspan bullets, Pandemic framed boxes) are merged.

## Selected pages (14 pages, 386 blocks)

| doc / page | layout type | why |
|---|---|---|
| wingspan p4 | single column, level 1+2 headings, purple designer-note sidebar, big player-mat image | sidebar + picture text |
| wingspan p7 | two columns, steps, example caption, card image, two side-by-side level-2 headings, fused heading+text | multi-column order, captions, merge across blocks |
| wingspan-european-expansion p4 | 3-column bird-power table (names / powers / clarifications) | EXPANSION; table, fragmentation |
| carcassonne p3 | banner headings, boxed steps, tile pictures with italic notes | headings 1-3, captions |
| carcassonne p5 | scoring box with bullets, summary lists, two captioned pictures | scoring-style bullet lists, fragmentation of bullets |
| carcassonne-expansion-3 p2 | EXPANSION; headings, framed example next to a map picture | expansion + example caption |
| catan p4 | 2 columns, coloured page, fused headings, illustration labels | multi-column, 3 levels, fusion |
| catan p6 | alphabetical almanac, letter dividers, figure | glossary layout, level 1-3 |
| catan-seafarers p8 | EXPANSION; scenario sheet with count table, 4 sections | table + numbered sections |
| dominion p2 | headings are images; card diagram with callouts | missing headings, captions, arbitrary order |
| dominion p7 | main column + brown side-summary column, split paragraphs | sidebar column, first-line blocks to merge |
| dominion-intrigue p3 | EXPANSION; same layout family with 3 heading levels | expansion; sidebar; fused headings |
| pandemic p6 | dense 2 columns, warning icons, framed rule box, example boxes, picture labels | sidebars, 28 picture-text blocks |
| pandemic-on-the-brink p6 | EXPANSION; icon + action name headings, yellow framed banners | expansion, many fused headings, banners cut into 2-3 blocks |

Coverage: every one of the 5 base games has 2-3 pages (Carcassonne 3, Wingspan 3, Catan 3, Dominion 3, Pandemic 2); 5 pages come from expansion documents; no covers or scans.

## Known uncertainties

See the `notes` field of each JSON. Rulings after review are in `review.md` (section 2). Doubtful blocks carry `ambiguous: true`. Merge groups: use the transitive closure of `merge_with` (chains and stars both occur). Parser output is mapped to gold units by text overlap >= 80% (same as evidence) or bbox IoU; a merge group counts as one unit. Pictures dominate counts: report region accuracy as macro-average over regions and per page.

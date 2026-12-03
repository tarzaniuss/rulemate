# Independent review of the layout gold (T2.7, H1)

Reviewer: checker (not the annotator). Method: every page PNG viewed; fonts/sizes/colours/italic flags read from the PDF text layer (PyMuPDF spans) to settle region and level questions; structural validation of all 14 JSON files (order contiguous 0..n-1; order null exactly for picture/header_footer; level set exactly for title; merge targets exist and precede; sha256 equals registry; block count equals text-layer block count). Structure: no errors. The JSON files were NOT edited. "block" below = index N of the id suffix :bN.

Verdict: 6 pages ok, 8 pages need fixes (30 row-level fixes on 27 distinct blocks: 4 region, 8 header_level, 8 section, 10 order; 6 of the order rows are mechanical shifts).

Two principles used (proposed as README rules, section 3):
- P1. header_level = rank of the visual heading style (size / colour / banner) among the headings of the same page, not semantic nesting. Same font+size+colour means same level.
- P2. caption = text that labels a figure (arrow callouts, counts printed under card images, italic notes beside tile images); decided by style/position, not by importance of content.

## 1. Per-page verdicts and fixes

| page | verdict |
|---|---|
| wingspan_p4 | fix (order, minor) |
| wingspan_p7 | fix (region + order) |
| wingspan-european-expansion_p4 | ok |
| carcassonne_p3 | ok |
| carcassonne_p5 | fix (region, section) |
| carcassonne-expansion-3--the-princess--the-dragon_p2 | ok |
| catan_p4 | fix (header_level) |
| catan_p6 | fix (section; the annotator's own note is wrong) |
| catan-seafarers_p8 | ok |
| dominion_p2 | fix (region, minor) |
| dominion_p7 | ok |
| dominion-intrigue_p3 | ok |
| pandemic_p6 | fix (header_level) |
| pandemic-on-the-brink_p6 | fix (header_level, section) |

### Fix table (one per row, machine-applicable)

| doc_page | block | field | was | should be | why |
|---|---|---|---|---|---|
| pandemic_p6 | 5 | header_level | 1 | 2 | EPIDEMIC CARDS is 18pt colour 0xdee78d without pulse banner; DRAW CARDS/INFECTIONS are 24pt 0x96d7e0 with banner (P1). The same 18pt/0xdee78d style is level 2 (ACTIONS) on pandemic-on-the-brink_p6 |
| pandemic_p6 | 26 | header_level | 1 | 2 | HAND LIMIT: same as block 5 |
| pandemic-on-the-brink_p6 | 15 | header_level | 2 | 3 | blocks 3,12,15,17,18,19,22,23,27,30,34,35 are all 12pt yellow 0xfff200 (one style); only ACTIONS (18pt) is level 2 (P1) |
| pandemic-on-the-brink_p6 | 18 | header_level | 2 | 3 | same style as block 15 |
| pandemic-on-the-brink_p6 | 23 | header_level | 2 | 3 | same style as block 15 |
| pandemic-on-the-brink_p6 | 35 | header_level | 2 | 3 | same style as block 15 |
| pandemic-on-the-brink_p6 | 24 | section | Charter Flight | ACTIONS | "Hidden Actions:" introduces Infect Locally/Remotely/Sabotage, not Charter Flight; governing heading is level-2 ACTIONS (README exception "unless meaning clearly says otherwise") |
| catan_p4 | 0 | header_level | 3 | 2 | "2. Trade" is 13pt bold blue 0x223c89, identical to "The Turn in Detail" (level 2) (P1) |
| catan_p4 | 10 | header_level | 3 | 2 | "3. Build": same. ("1. Resource Production", "a)", "b)" are 11.5pt bold red = level 3, unchanged) |
| catan_p6 | 1 | section | Build (Building) | Cities | text continues the "Cities" entry (last entry of left column): "When you build a city, the upgraded settlement...". The annotator's note "continues Build entry" is wrong |
| catan_p6 | 3 | section | Build (Building) | Cities | Example: city upgrade (2 ore for the city) |
| catan_p6 | 5 | section | Build (Building) | Cities | caption of Illustration E (city + settlement) |
| catan_p6 | 8 | section | Build (Building) | Cities | picture text inside Illustration E |
| catan_p6 | 10 | section | Build (Building) | Cities | picture text inside Illustration E |
| catan_p6 | 13 | section | Build (Building) | Cities | Hint about upgrading settlements to cities |
| carcassonne_p5 | 6 | region | caption | text | font BarbedorT-Regular flags=4 (not italic), same as body block 1; the real captions 29/30 are italic (flags=6). Body sentence inside the pink box (P2) |
| carcassonne_p5 | 7 | region | caption | text | continuation of block 6 (merge_with stays) |
| carcassonne_p5 | 14 | section | Summary | 3. Scoring a monastery | block 14 lies above the heading "Summary" (block 15); rule = nearest heading above |
| dominion_p2 | 20 | region | text | caption | "7 blank cards" is a count under the curse card image, like blocks 8 and 14 (README rule, P2); 3, 9, 15 lie above the cards = list lines, unchanged. Order stays 16 |
| wingspan_p7 | 20 | region | picture | caption | "Power": arrow callout pointing at the card, not text inside the image; same type as Dominion p2 callouts which are captions (P2) |
| wingspan_p7 | 20 | order | null | 9 | placed right after the example caption (block 16, order 8) |
| wingspan_p7 | 24 | order | 9 | 10 | shift after inserting block 20 |
| wingspan_p7 | 26 | order | 10 | 11 | shift |
| wingspan_p7 | 28 | order | 11 | 12 | shift |
| wingspan_p7 | 25 | order | 12 | 13 | shift |
| wingspan_p7 | 27 | order | 13 | 14 | shift |
| wingspan_p4 | 3 | order | 4 | 3 | designer's note is a callout; its top edge (y~310) is above block 4 (y~335); README: callouts sit at their vertical position (as on Pandemic) |
| wingspan_p4 | 4 | order | 3 | 4 | swap with block 3 |

Checked and left as is: everything else on all 14 pages, including regions of pictures (the 28 text bits on pandemic_p6 are real image labels), tables, header_footer, column order on catan_p4/catan_p6/seafarers/wingspan_p7/pandemic_p6/brink, merge chains (Dominion first-line blocks, Carcassonne 22-27, Wingspan EE cells), sidebar order on Dominion/Intrigue.

Low-priority note (no fix): merge convention differs (chain 23->22->... on carcassonne_p5 vs star 10,11->8 on brink and 22,23->20 on pandemic_p6). The metric must use the transitive closure.

## 2. Decisions on the ambiguous cases

| case | decision | reason |
|---|---|---|
| Pandemic p6 blocks 3, 14, 16 (the "!" boxes) | keep sidebar | icon-flagged warning = sidebar by README, same convention as the yellow banners on the expansion page; add flag ambiguous |
| Catan p6 letters B, C | keep title level 2 | 20pt red vs 15/12pt entries = higher style rank (P1), level 2 defensible; flag ambiguous, score only in lenient mode (section 3) |
| Catan p6 right column order | order correct, section wrong | right column top continues Cities (fix above) |
| Catan p4 sub-step levels | a)/b)/a) Road stay capped at 3; 2. Trade and 3. Build go to 2 | by style a)/b)/"1. Resource Production" form one red tier; 2./3. are in the blue tier with "The Turn in Detail". Semantic nesting is not recoverable from fonts, which is all a parser has |
| Carcassonne p5 blocks 6+7 | text, not caption | not italic, same font as body |
| Carcassonne p5 blocks 22-27 | merge chain correct | text layer interleaves 6 bullets; score the chain as one logical unit |
| Carcassonne expansion p2 block 11 | keep caption, flag ambiguous | short example explaining the adjacent map; no frame or colour change; consistent with wingspan_p7 block 16. Level 2 for blocks 1 and 4 is fine under P1 (no other heading tier on this page) |
| Dominion p2 order inside the diagram | do not score | score order only for blocks 0, 1, 2; blocks 3-20 get order_weight 0 (skip pairs inside the diagram) |
| Dominion p2 image headings | correctly not blocks; sections "Goal"/"Contents" kept | a parser cannot output them: exclude from section scoring (section 3) |
| Dominion p7 section | keep "Here are some of the common terms used on the Action cards:" | same list/heading is block 6 of dominion-intrigue_p3; not visible on this page, so mark as continuation (section_on_page false) |
| Wingspan EE p4 block 7 | keep (table + split_note) | holds the end of a clarification cell plus the bird name "Hawfinch"; map to parser output by text overlap, not cell boundaries |

## 3. Recommendations for rules and metric

1. Fused heading+body: 20 of 65 title blocks (31%; 12 of 14 on brink p6), plus 2 body blocks with a trailing heading (catan_p4 blocks 3, 12). Labelling them title + split_note ties the heading metric to a parser's block cuts and mixes two things. Proposal: add field heading_text (exact heading string; a list when a block holds two headings: catan_p4 block 18, wingspan_p7 block 0, wingspan EE block 0) to every fused title and to the 2 trailing-heading text blocks. Score headings at heading-line level: found if a parser block with role title/header has heading_text (normalised as for evidence) as its first line or its text starts with it; compare level only for that heading. Report strict (parser title block = gold title block) and lenient (heading-line match) separately. Exclude fused gold blocks from the title-vs-text confusion for body recall; otherwise a parser that correctly separates heading and body is punished and a parser that fuses is rewarded.
2. Heading level: define by P1 in README; score as relative order (for each pair of gold headings on a page, does the parser keep <, =, >), exact match secondary. Absolute levels are not comparable across pages (Catan "Turn Overview" p4 and "Build (Building)" p6 share a style but are 2 vs 3) and parsers do not output semantic nesting.
3. Add boolean ambiguous per block (Pandemic "!" boxes, Catan B/C, Carcassonne expansion block 11, Dominion p2 callouts, Wingspan EE block 7, dominion-intrigue_p3 block 6) and report every metric with and without them.
4. Add section_on_page (false when the governing heading is not on the page or is an image: Dominion p2 blocks 0-20, Dominion p7 blocks 0-23, Catan p4 blocks 1, 4, 9, Pandemic p6 blocks 17-24); exclude them from section scoring (a parser sees one page).
5. Pictures dominate counts (pandemic_p6: 28 of 45 blocks; wingspan_p7: 17 of 30). Report region accuracy as macro-average over regions and per page, not micro over all blocks; otherwise a parser that ignores image text looks good or bad for the wrong reason.
6. Gold units are text-layer blocks; other parsers cut differently. State in the P2 method how parser output maps to gold (bbox IoU or text overlap >= 80%, the same threshold as evidence) and that merge_with groups count as one unit.
7. README wording: (a) caption = arrow callouts and counts under card images in all games; (b) callout boxes ordered by top edge even across columns, narrow side-summary columns directly after their paragraph; (c) a standalone bold line (dominion-intrigue_p3 block 6: 11pt bold, same style as the level-2 headings, differs only by underline) is a heading only by meaning: keep level 3 but flag ambiguous.
8. Sample: 14 pages, one annotator plus one reviewer; 27 of 386 blocks changed (about 7%). Vadym should still spot-check pandemic-on-the-brink_p6 and catan_p4 levels (the policy-dependent changes, P1).

# layout_real_ab: B0 / B2 / B3, real pipeline, Ark Nova + Pandemic

Run: runs/2026-11-18_layout_real_ab (config.yaml, results.jsonl). Experiment: experiments/layout_figure_split.yaml amendment_1.
Scratch DB per variant built with the app ingest code; figdesc chunks (product filter) in all arms; no understanding layers (not in the scratch DB, equal for all arms). hrag_questions.jsonl holds no Ark Nova / Pandemic questions.

## (a) gold facts in the model context (quality_demo, 34 facts; rule >= 80% quote words)

| arm | facts in context |
|---|---|
| B0 | 31/34 |
| B2 | 31/34 |
| B3 | 31/34 |

## (b) chunk purity (best chunk holding each gold quote)

| arm | chunks | holds quote | mean boxes | mean outside share |
|---|---|---|---|---|
| B0 | 101 | 31/31 | 5.194 | 0.546 |
| B2 | 173 | 31/31 | 3.806 | 0.491 |
| B3 | 177 | 31/31 | 3.774 | 0.519 |

## Ark Nova Build case (chunk with the upgrade-only paragraph)

### B0

- chunk: ark-nova:structural:31; section_path: GAMEPLAY > The Reputation Track and the Display > Example: Taking cards using side II
- upgrade lead-in ('Build as many different buildings as you like...') in the same chunk: False
- text just before 'In addition, ...': 'Pay the building cost into the general supply before placing\nthe building on your zoo map. The cost of a building is twice\nthe number of spaces it will cover, called the size. Therefore,\ncost = size x2 money.'

### B2

- chunk: ark-nova:structural:36; section_path: GAMEPLAY > The Reputation Track and the Display > Example: Taking cards using side II
- upgrade lead-in ('Build as many different buildings as you like...') in the same chunk: False
- text just before 'In addition, ...': 'd only once) increases the appeal of\nyour zoo by 1.\nPay the building cost into the general supply before placing\nthe building on your zoo map. The cost of a building is twice\nthe number of spaces it will cover, called the size. Therefore,\ncost = size x2 money.'

### B3

- chunk: ark-nova:structural:40; section_path: GAMEPLAY > The Reputation Track and the Display > Example: Taking cards using side II
- upgrade lead-in ('Build as many different buildings as you like...') in the same chunk: True
- text just before 'In addition, ...': 'do this at any other time\nin the game. Please refer to the Animal s action and page 12\nspecifically for more details on how special enclosures work.\nYou cannot build unique buildings with this action, they\nonly come into play with the associated Sponsor cards.'

## Build questions: chunk with the upgrade-only paragraph in the model context

| question | arm | chunk | lead-in in chunk |
|---|---|---|---|
| qd_arknova_01 | B0 | ark-nova:structural:31 | False |
| qd_arknova_05 | B0 | ark-nova:structural:31 | False |
| qd_arknova_05 | B2 | ark-nova:structural:36 | False |
| qd_arknova_05 | B3 | ark-nova:structural:40 | True |
| fd_arknova_01 | B0 | ark-nova:structural:31 | False |
| fd_arknova_01 | B2 | ark-nova:structural:36 | False |
| fd_arknova_01 | B3 | ark-nova:structural:40 | True |
| fd_arknova_02 | B0 | ark-nova:structural:31 | False |
| fd_arknova_02 | B2 | ark-nova:structural:36 | False |
| fd_arknova_02 | B3 | ark-nova:structural:40 | True |
| qd_arknova_06 | B2 | ark-nova:structural:36 | False |
| qd_arknova_06 | B3 | ark-nova:structural:40 | True |

## Why B2 failed on the Build case and what B3 changes

Page 9 of the Ark Nova rulebook has two columns (left: side I of Build, right: side II). The layout model returns the boxes in a zig-zag by
height (left lead-in, right lead-in, left text, right text, ...), so the columns interleave. B2's geometric break only fires when the next
block starts ABOVE the previous one, which a zig-zag by height never does, so the base Build text is still glued to the right-column
paragraph "In addition, you now have the opportunity ..." (chunk 36, 241 words). The upgrade lead-in is a layout "title" box of > 15 words, so it is not a
heading either; section_path therefore stays wrong (carried from page 8) in every arm.

B3 = B2 + two general chunker flags (no per-game rules): `column_order` (src/ragrules/chunking/reading_order.py, XY-cut: vertical gutter first,
page-wide blocks such as a picture become bands) and `title_box_break` (a layout title box that is too long to be a heading opens a new chunk).
Result: the right column is read as one flow, the chunk (ark-nova:structural:40) starts with the lead-in "Build as many different buildings as you like
with a maximum total size ... Newly available: Large Bird Aviary and Reptile House.", followed by the upgraded-side paragraphs, and contains
"In addition, you now have the opportunity ...". The base text "Pay the building cost ..." is in another (left-column) chunk. Not fixed: section_path
of these chunks (the lead-in box is not a heading).

Caveat: single run per arm; LLM answers and planner choices vary between runs, so differences of 1-2 facts are noise. 3 of the 34 facts lie outside
the two documents of the scratch DB (31 measured in (b)) and are never in context in any arm. Answers are blind-compared by the evaluator (annotations/layout_pairs.md, key in annotations/layout_key.json).

## Rollout cost estimate for the two games in the live DB (not done)

- Chunks (structural, incl. figure-label chunks): ark-nova 74 -> 111 (1 fig), pandemic 27 -> 66 (18 fig). Chunk ids change, so chunk_context and game_model
  rows of these two games become stale and must be rebuilt.
- Re-ingest: local only (layout parse of 2 PDFs, bge-m3 embeddings of ~180 chunks): minutes, no LLM.
- Understanding job: contexts in batches of 4 chunks, about 111/4 + 66/4 = 28 + 17 = ~45 content-model calls; game model (map + repair + reduce) about 22 calls per game
  (hrag_stage2 report) = ~44; total about 90 calls of the content model, ~10-15 min, no vision calls.
- Figure descriptions: ingest deletes method "figdesc" chunks of the document; they are re-attached from the saved state / runs/2026-11-17_figdesc/results.jsonl by
  scripts/system_figdesc_add.py --games ark-nova,pandemic (idempotent, no model call; ids "<doc>:figdesc:pNrK" are page-anchored and independent of chunking).
- Needs: DB backup first, flags for the app ingest (parser figure_blocks + chunker params of B3; not yet wired in the app: production defaults unchanged).

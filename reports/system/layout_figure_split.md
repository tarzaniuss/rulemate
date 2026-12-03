# Layout experiment: figure blocks and geometric chunk breaks (B0 / B1 / B2)

Rules and decision rule were fixed before the run in `experiments/layout_figure_split.yaml`. Script: `scripts/layout_figure_split.py`
(run 2026-11-17, 66 PDFs of `data/pdfs`, 777 pages, no LLM, no live DB/Qdrant; scratch layouts + in-memory embeddings).
Run folder (not committed, it holds full chunk texts): `runs/2026-11-17_layout_figure_split/` (summary.md, results.jsonl, config.yaml).

Variants. B0 = current. B1 = figure blocks (text of picture boxes without raster and short-line label clusters get region
`figure`, stay out of the main chunks, one small chunk per figure, id `<doc>:structural:fig:<k>`). B2 = B1 + geometric break
(next block on the same page with no horizontal overlap that starts above the previous one opens a new chunk) + `split_on_path_change`.
New code is behind flags that default OFF (`PyMuPDFLayoutParser(figure_blocks=)`, `chunk_blocks(figure_chunks=, geometric_break=)`);
production behaviour is unchanged. `schemas.Region` got one new value, `"figure"` (contract change, additive).

## Numbers (100 gold key-fact quotes, 7 games / 11 documents)

| metric | B0 | B1 | B2 |
|---|---|---|---|
| (a) some chunk holds the quote (>=80% words) | 100 | 100 | 100 |
| (a) hit in retrieved context, budget 2500 tok | 95 | 95 | 96 |
| (a) hit in retrieved context, budget 6000 tok | 100 | 100 | 98 |
| (b) mean distinct boxes in the hitting chunk | 6.46 | 6.59 | 4.93 (-24%) |
| (b) mean share of words outside the gold box | 0.650 | 0.666 | 0.581 (-11%) |
| (b) Pandemic only: boxes / outside share | 6.1 / 0.49 | 7.4 / 0.61 | 3.9 / 0.41 |
| (c) lost words vs PDF text layer, all 66 PDFs | 2190/287939 = 0.761% | same | same (figure text moves into figure chunks) |
| (c) words in chunks, all PDFs | identical per document in B0/B1/B2 (nothing dropped) | | |
| chunks, all 66 PDFs | 1921 | 2208 (+287 figure chunks) | 3489 (+82%) |

Retrieval metric (a) is a REPLICA of the hit rule of `system_retrieval_coverage.py`, not the full `select_context`: bge-m3 dense top-30
over the chunks of the question scope documents, bge-reranker-v2-m3, whole chunks under a token budget; no planner, term bridge or
section expansion (the full function needs the live DB). Differences of 1-2 facts are within noise of this replica: which facts differ is
different per budget (2500: dominion p.6 gained by B2; 6000: wingspan-european-expansion p.2 and ark-nova p.3 lost by B2, they stay in
some chunk). Per-document detail (fig blocks, lost words, chunks, words) is in the run's summary.md.

## Verdict

- B1 alone: no purity gain (boxes 6.46 -> 6.59, outside 0.650 -> 0.666; Pandemic is worse). It only moves labels into 287 small chunks. Do not adopt.
- B2: clear purity gain by the yaml criterion (boxes -24%, outside share -11%; Pandemic 0.49 -> 0.41, on-the-brink 0.73 -> 0.48, wingspan 0.75 -> 0.54),
  parse coverage unchanged, but retrieval guard NOT met at the 6000 budget (98 vs 100, -2 points; at 2500 it is +1). By the pre-set rule
  ("must not drop more than 1 point") B2 is **not adopted**; it is a candidate that needs the real `select_context` run (with planner/section expansion)
  on a scratch DB before it can be decided. B2 nearly doubles the number of chunks (many small chunks per page), which is the likely cause
  of the small ranking noise. Production stays on B0.
- Most of the gain comes from the geometric break and path-change split, not from the figure rule. The figure rule helps in cases like Pandemic setup
  (label cluster "Infection Rate Marker | 3 | 6 | Stack | Shuffle" no longer in the setup chunk), but it does not touch most glued chunks.

## Pandemic examples (chunk that holds the quote, excerpts)

1. Quote "Divide the remaining player cards into face down piles ... number of Epidemic cards" (p.3).
   B0 (213 words, 12 boxes, 72% of words outside the quote's box): "Begin play | The players look at the City cards they have in their hand. | The player with the highest City population goes first. | PLAY | Each player turn is divided into 3 parts: ..."
   B2 (89 words, 2 boxes, 35%): "Set the game's difficulty level, by using either 4, 5, or 6 Epidemic cards ... Divide the remaining player cards into face down piles ..."
2. Quote "Shuffle the Infection cards and flip over 3 of them ..." (p.3).
   B0 (157 words, 26% outside): "Infection Rate Marker | 3 | 6 | Stack | Shuffle | Use 4 Epidemic cards | the Standard game. | Prepare the Player Deck | 5 | Place infection rate marker | 3 and infect 9 cities | Place the infection rate marker on the left-most ..."
   B1 and B2 (135 words, 17%): "SETUP | Infection Rate Marker | Place infection rate marker | 3 and infect 9 cities | Place the infection rate marker on the left-most ..." (diagram labels left the chunk)
3. Quote "When a disease outbreak occurs, move the outbreaks marker forward ..." (p.7).
   B0 and B1 (246 words, 7 boxes, 69%): "TURN END | OUTBREAKS | When a disease outbreak occurs, move the outbreaks marker forward | 1 space ..." followed by text of neighbouring boxes.
   B2 (178 words, 6 boxes, 58%): same start, neighbouring column boxes cut off.

## Rolling it into the app (if later wanted)

Needs: switch the flags on in `ingest/pipeline.py` (`PyMuPDFLayoutParser(figure_blocks=True)` via `get_parser` replacement and `chunk_document(..., figure_chunks=True, geometric_break=True, split_on_path_change=True)`), a new method name or a full re-ingest so chunk ids stay unique, then re-index.
Cost measured here: layout parsing about 600 s for all 66 PDFs (777 pages; scale per game by pages, e.g. Pandemic 8 pages ~ seconds, Ark Nova 19 pages ~75 s, Scythe 32 pages ~60 s); embeddings of +1568 chunks on the GPU are minutes.
The real cost is downstream: chunk ids and texts change, so everything keyed on chunks (the understanding job: contextual chunks + game model, which uses LLM calls; cached terms/content tied to chunk ids; the 100-fact regression) has to be regenerated per game. Not done here.

## Tests

`tests/test_layout_figure_split.py` (label-cluster rule, picture-box/label-cluster to figure with flag, flags-off unchanged, figure chunks keep main ids and drop no words, geometric break, purity metric). `pytest tests -q` with `RULESAPP_LLM=fake`: 473 passed, 2 failed (`test_doc_type::test_resume_skips_done`, `test_p4_probe::test_measure_limits_dry_run_resumable`; both need `data/registry.jsonl`, which is absent in the agent worktree, i.e. environment, not this change).

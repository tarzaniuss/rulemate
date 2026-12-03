# Parser comparison on the MinerU-VLM subset (18 documents, 188 pages)

Script: `python scripts/compare_parsers_subset.py`. The MinerU-VLM run was stopped by hand after 18 of 48 documents because of speed, so all parsers are restricted to these documents. Pages with an error are excluded from means and counted in `failures`; `missing_pages` = pages of the subset absent from that run.

Latency mode: PyMuPDF-based parsers and textlayer measure per page; docling, mineru and mineru_vlm only record the whole-document time divided by pages (`whole_doc_avg`), so their p95 is a p95 over document averages repeated per page, not a true per-page p95. Modes per run are in the last column.

| parser | pages | failures | missing | scored | lost mean % | lost median % | pages lost<=1% | lost total % | invented total % | in pictures % | s/page mean | s/page p95 | latency mode |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| textlayer | 188 | 0 | 0 | 187 | 0.00 | 0.00 | 100% | 0.00 | 0.00 | 0.00 | 0.123 | 0.403 | None |
| pymupdf_layout | 188 | 0 | 0 | 187 | 1.07 | 0.00 | 80% | 1.75 | 1.36 | 9.18 | 0.622 | 1.777 | None/per_page |
| layout_residual_geom | 188 | 0 | 0 | 187 | 1.03 | 0.00 | 81% | 1.73 | 1.36 | 9.18 | 1.073 | 3.080 | per_page |
| layout_residual | 188 | 0 | 0 | 187 | 0.61 | 0.00 | 84% | 0.99 | 1.94 | 9.79 | 1.106 | 2.795 | per_page |
| docling | 188 | 0 | 0 | 187 | 18.09 | 2.14 | 41% | 17.08 | 7.92 | 0.00 | 0.780 | 2.326 | whole_doc_avg |
| mineru | 188 | 0 | 0 | 187 | 17.42 | 7.05 | 25% | 18.49 | 2.29 | 0.00 | 3.558 | 7.571 | whole_doc_avg |
| mineru_vlm | 188 | 0 | 0 | 187 | 11.76 | 2.17 | 34% | 15.10 | 4.80 | 0.00 | 37.102 | 80.745 | whole_doc_avg |

MinerU 2.5 is unsuitable for the system in speed on this hardware: 37.1 s/page vs 0.62 s/page (mean over the 188 pages; pymupdf_layout, per-page timing; mineru_vlm is a whole-document average).


## Two loss variants, invented and duplicates (same 188 pages)

`full` = reference is all text-layer words (as in the original runs). `content` = reference without spans < 4 pt and without rotated lines (|dir_y| > 0.3). The `textlayer` row under `content` is not a quality score: the textlayer parser outputs the decorative words that `content` removes, so they count as invented.

**Loss and invented must always be read together.** `lost` is a multiset difference, so repeating a word that is present never reduces `lost` (and never covers a different missing word); it only raises `invented`. A parser that dumps text twice would show low loss and high invented/duplicates.

Excess output words (in non-picture blocks) are split into duplicates (extra copies of words that exist in the reference) and absent (words not in the reference at all); both as % of output words.

| parser | lost total % full | lost total % content | lost mean % full | lost mean % content | invented % of ref (full) | invented % of ref (content) | duplicates % of output (full / content) | absent % of output (full / content) |
|---|---|---|---|---|---|---|---|---|
| textlayer | 0.00 | 0.03 | 0.00 | 0.02 | 0.00 | 13.02 | 0.00 / 6.48 | 0.00 / 5.04 |
| pymupdf_layout | 1.75 | 0.42 | 1.07 | 0.43 | 1.36 | 4.75 | 0.26 / 2.23 | 1.25 / 2.42 |
| layout_residual_geom | 1.73 | 0.42 | 1.03 | 0.42 | 1.36 | 4.78 | 0.26 / 2.25 | 1.25 / 2.42 |
| layout_residual | 0.99 | 0.25 | 0.61 | 0.24 | 1.94 | 5.48 | 0.69 / 2.73 | 1.43 / 2.59 |
| docling | 17.08 | 7.55 | 18.09 | 12.87 | 7.92 | 10.19 | 6.29 / 4.73 | 2.43 / 5.20 |
| mineru | 18.49 | 8.01 | 17.42 | 11.67 | 2.29 | 2.70 | 0.50 / 0.60 | 2.23 / 2.25 |
| mineru_vlm | 15.10 | 4.15 | 11.76 | 5.63 | 4.80 | 5.50 | 0.63 / 0.69 | 4.72 / 4.74 |

Full-corpus numbers for the 6 complete runs: `reports/tables/p2_loss_two_variants.csv` (`scripts/rescore_loss_variants.py`).

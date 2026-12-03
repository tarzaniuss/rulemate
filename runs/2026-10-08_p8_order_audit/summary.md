# T2.10f: block order audit (structural chunking, old = sort by `order`, new = sort by (page, order))

Computed by scripts/p8_order_audit.py from the stored blocks of each parser run (data not modified).

| parser | docs | unique order | file in (page, order) order | pages/chunk old | pages/chunk new | docs with unchanged chunks | chunks >2 pages old | new |
|---|---|---|---|---|---|---|---|---|
| pymupdf_layout | 48 | 2.1% | 100.0% | 5.75 | 1.13 | 2.1% | 1179 | 5 |
| layout_residual | 48 | 2.1% | 100.0% | 5.81 | 1.13 | 2.1% | 1194 | 5 |
| mineru | 48 | 100.0% | 100.0% | 1.15 | 1.15 | 100.0% | 6 | 6 |
| textlayer | 48 | 2.1% | 100.0% | 8.35 | 1.46 | 2.1% | 940 | 35 |
| pymupdf_layout2 | 48 | 100.0% | 100.0% | 1.13 | 1.13 | 100.0% | 4 | 4 |
| layout_residual2 | 48 | 100.0% | 100.0% | 1.13 | 1.13 | 100.0% | 4 | 4 |
| mineru_fallback | 48 | 100.0% | 100.0% | 1.14 | 1.14 | 100.0% | 3 | 3 |
| docling | 48 | 100.0% | 100.0% | 1.16 | 1.16 | 100.0% | 13 | 13 |
| mineru_vlm | 18 | 100.0% | 100.0% | 1.15 | 1.15 | 100.0% | 3 | 3 |

Chunk ids are `<doc>:structural:<index>` (positional), so they depend on order only through the chunk sequence; 'unchanged' = same (id, block_ids, text) list for the document.

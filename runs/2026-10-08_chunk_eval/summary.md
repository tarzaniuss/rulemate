# P3 / T3.4: nearest heading on chunks (attempt 3)

Attempt 1 (`summary_attempt1.md`) and attempt 2 (`summary_attempt2.md`; rows with `attempt: 1/2` in results.jsonl) are kept. This attempt adds the 'nearest heading' metric (definition and normalisation: comment block T3.4 in `src/ragrules/eval/chunk_eval.py`, fixed before the numbers were seen) and optional chunker rules (flags in `chunk_blocks`, default = old behaviour; `structural_v2` = clean_headings + heading_flush_level=9).

Population: 243 gold blocks (14 pages, 10 documents) with a gold section; denominator = all of them (parser found 224; the rest count as wrong). Criterion set in advance: nearest heading on CHUNKS (chunk_start = path of the chunk, what the real system stores) >= 85%. strict = equality after normalisation; soft = strict or word-subset with <= 2 extra words. Ancestors are never accepted.

## Variants (chunk_start; sizes and cut rate over the whole text of the 10 documents)

| variant | chunk_start strict | chunk_start soft | old leaf-fuzzy | strict (found only) | soft (found only) | chunks | median tokens | sentences cut |
|---|---|---|---|---|---|---|---|---|
| structural (base) | 45.3% | 60.5% | 60.5% | 49.1% | 65.6% | 378 | 178 | 0.1% |
| +clean_headings | 46.1% | 60.5% | 60.5% | 50.0% | 65.6% | 378 | 178 | 0.1% |
| +flush level<=1 | 46.9% | 62.1% | 62.1% | 50.9% | 67.4% | 386 | 177 | 0.1% |
| +flush level<=2 | 52.3% | 67.5% | 66.7% | 56.7% | 73.2% | 411 | 167 | 0.4% |
| +flush level<=3 | 53.1% | 68.3% | 67.5% | 57.6% | 74.1% | 429 | 157 | 0.5% |
| +flush any heading | 70.4% | 85.6% | 84.8% | 76.3% | 92.9% | 559 | 107 | 1.8% |
| +split_on_path_change | 47.3% | 62.6% | 61.7% | 51.3% | 67.9% | 627 | 97 | 1.6% |
| structural_v2 (clean+flush any) | 71.2% | 85.6% | 84.8% | 77.2% | 92.9% | 559 | 107 | 1.8% |
| clean+flush any+path_change | 70.4% | 84.8% | 84.0% | 76.3% | 92.0% | 862 | 57 | 4.4% |

## Other prediction points (base and structural_v2)

chunk_end = path in force at the chunk's last block; block = path at the matched block itself (no chunking effect).

| variant | level | strict | soft | old leaf-fuzzy |
|---|---|---|---|---|
| structural (base) | chunk_start | 45.3% | 60.5% | 60.5% |
| structural (base) | chunk_end | 53.5% | 69.5% | 68.7% |
| structural (base) | block | 69.5% | 84.8% | 84.0% |
| structural_v2 (clean+flush any) | chunk_start | 71.2% | 85.6% | 84.8% |
| structural_v2 (clean+flush any) | chunk_end | 63.0% | 78.2% | 77.4% |
| structural_v2 (clean+flush any) | block | 69.5% | 84.8% | 84.0% |

## Causes (counts at chunk_start; ok = strict)

unmatched = no parser block/chunk; multi_section = the block's own path is right but the chunk starts in an earlier section; wording = soft only; heading_not_title = parser did not type the gold heading as title; ancestor / wrong_path = path errors.

| variant | ok | wording | multi_section | wrong_path | ancestor | heading_not_title | unmatched |
|---|---|---|---|---|---|---|---|
| structural (base) | 110 | 37 | 62 | 10 | 1 | 4 | 19 |
| +clean_headings | 112 | 35 | 62 | 10 | 1 | 4 | 19 |
| +flush level<=1 | 114 | 37 | 58 | 10 | 1 | 4 | 19 |
| +flush level<=2 | 127 | 37 | 48 | 7 | 1 | 4 | 19 |
| +flush level<=3 | 129 | 37 | 46 | 7 | 1 | 4 | 19 |
| +flush any heading | 171 | 37 | 5 | 5 | 2 | 4 | 19 |
| +split_on_path_change | 115 | 37 | 55 | 12 | 1 | 4 | 19 |
| structural_v2 (clean+flush any) | 173 | 35 | 5 | 5 | 2 | 4 | 19 |
| clean+flush any+path_change | 171 | 35 | 0 | 12 | 2 | 4 | 19 |

## Per page (chunk_start, counts of gold blocks) base vs structural_v2

| page | n | base strict | base soft | v2 strict | v2 soft |
|---|---|---|---|---|---|
| carcassonne p3 | 17 | 9 | 9 | 15 | 15 |
| carcassonne p5 | 22 | 13 | 13 | 16 | 16 |
| carcassonne-expansion-3--the-princess--the-dragon p2 | 6 | 3 | 3 | 6 | 6 |
| catan p4 | 15 | 5 | 7 | 12 | 12 |
| catan p6 | 22 | 4 | 4 | 16 | 16 |
| catan-seafarers p8 | 22 | 14 | 14 | 22 | 22 |
| dominion p7 | 4 | 4 | 4 | 4 | 4 |
| dominion-intrigue p3 | 24 | 22 | 22 | 23 | 23 |
| pandemic p6 | 18 | 12 | 12 | 15 | 15 |
| pandemic-on-the-brink p6 | 35 | 15 | 15 | 25 | 25 |
| wingspan p4 | 8 | 2 | 2 | 6 | 6 |
| wingspan p7 | 15 | 7 | 7 | 13 | 13 |
| wingspan-european-expansion p4 | 35 | 0 | 35 | 0 | 35 |

## Remaining path errors in structural_v2 (wrong_path / ancestor / heading_not_title)

- catan p4 [ancestor] gold `the turn in detail` vs chunk `1 resource production` (block path `1 resource production`)
- catan p6 [wrong_path] gold `cities` vs chunk `almanac` (block path `almanac`)
- catan p6 [wrong_path] gold `cities` vs chunk `illustration e 8e 8e` (block path `illustration e 8e 8e`)
- catan p6 [wrong_path] gold `cities` vs chunk `build building` (block path `illustration e 8e 8e`)
- pandemic-on-the-brink p6 [heading_not_title] gold `escape` vs chunk `bio terrorist actions` (block path `bio terrorist actions`)
- pandemic-on-the-brink p6 [heading_not_title] gold `escape` vs chunk `draw card` (block path `bio terrorist actions`)
- pandemic-on-the-brink p6 [wrong_path] gold `draw card` vs chunk `the bio terrorist purple disease` (block path `bio terrorist actions`)
- pandemic-on-the-brink p6 [ancestor] gold `actions` vs chunk `charter flight` (block path `charter flight`)

## Whole corpus side effects (50 documents, pymupdf_layout2 blocks)

| chunker | docs | chunks | median tokens | p95 tokens | chunks < 40 tokens |
|---|---|---|---|---|---|
| structural (base) | 48 | 1543 | 181 | 343 | 0.3% |
| structural_v2 | 48 | 2267 | 105 | 335 | 22.7% |

## Criterion

- chunk_start nearest heading >= 85% (strict, normalised): base 45.3% -> v2 71.2%: NOT MET
- soft: base 60.5% -> v2 85.6%: MET
- ceiling at block level (no chunking effect): strict 69.5%, soft 84.8%; the 35 'wording' blocks of wingspan-european-expansion p4 (gold 'Bird Powers' vs parser 'Bird Powers: Food Related') can only ever be soft matches

Attempt 2 summary (boundary metrics, P3 criteria): `summary_attempt2.md`.

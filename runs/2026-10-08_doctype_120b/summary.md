# P5 document type: openai/gpt-oss-120b (reasoning_effort=low)

Documents: 20. Models actually used (from responses): openai/gpt-oss-120b.
Truth: experiments/doctype_truth.yaml (the research plan). Criterion: types >= 18/20 and bases >= 18/20.

| Metric | Result |
| --- | --- |
| Type correct, step 1 only | 18/20 (90%) |
| Type correct, after step 2 check | 18/20 (90%) |
| Base game matched correctly | 18/20 (90%) |
| Quote found verbatim in text layer | 20/20 (100%) |
| Tokens total (prompt / completion) | 47775 / 4086 |
| Tokens per document (mean) | 2593 |
| Verdict | PASS (on this run) |

Step 2 fixed: none. Step 2 broke: none.

## Dominion: Intrigue (separately)

- truth: standalone_compatible; step 1: standalone_compatible; final: standalone_compatible
- step 2 supports=True, corrected_kind=None, reason: Quote says it can be played with the basic game or on its own
- step 2 fixed it: no

## Errors by document

- catan-5-6-player-extension: truth expansion/catan; step1 expansion, final expansion; base_game 'Catan (The Settlers of Catan)' -> None (llm: no candidate matches) 
- carcassonne-over-hill-and-dale: truth standalone/None; step1 expansion, final expansion; base_game 'Carcassonne' -> carcassonne (ok) 
- wingspan-automa: truth appendix/wingspan; step1 expansion, final expansion; base_game 'Wingspan' -> wingspan (ok) 

## Tokens per document

| Document | prompt | completion | reasoning | calls | latency s |
| --- | --- | --- | --- | --- | --- |
| catan-seafarers | 1944 | 178 | 74 | 2 | 5.235 |
| catan-5-6-player-extension | 2251 | 192 | 82 | 3 | 1.218 |
| catan-starfarers | 2991 | 225 | 112 | 2 | 1.953 |
| ticket-to-ride-nordic-countries | 2469 | 318 | 218 | 2 | 1.515 |
| ticket-to-ride-germany | 2781 | 194 | 104 | 2 | 1.437 |
| dominion-seaside | 3004 | 183 | 54 | 2 | 1.313 |
| dominion-alchemy | 2488 | 166 | 64 | 2 | 0.874 |
| dominion-intrigue | 3569 | 264 | 166 | 2 | 1.577 |
| 7-wonders-leaders | 1189 | 146 | 64 | 2 | 2.047 |
| 7-wonders-duel | 1086 | 287 | 205 | 2 | 2.453 |
| 7-wonders-duel-pantheon | 1000 | 156 | 72 | 2 | 1.14 |
| 7-wonders-babel-mimrod-goodie | 791 | 226 | 132 | 2 | 2.25 |
| pandemic-on-the-brink | 4151 | 140 | 65 | 2 | 1.36 |
| pandemic-iberia | 3412 | 199 | 116 | 2 | 2.11 |
| pandemic-the-cure--experimental-meds | 3053 | 165 | 72 | 2 | 2.0 |
| carcassonne-over-hill-and-dale | 2100 | 192 | 111 | 2 | 2.985 |
| carcassonne-south-seas | 2077 | 244 | 159 | 2 | 1.688 |
| wingspan-european-expansion | 2724 | 193 | 101 | 2 | 1.579 |
| wingspan-automa | 2579 | 287 | 201 | 2 | 2.656 |
| wingspan-appendix | 2116 | 131 | 67 | 2 | 1.015 |

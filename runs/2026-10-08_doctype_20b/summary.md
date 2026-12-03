# P5 document type: openai/gpt-oss-20b (reasoning_effort=low)

Documents: 20. Models actually used (from responses): openai/gpt-oss-20b.
Truth: experiments/doctype_truth.yaml (the research plan). Criterion: types >= 18/20 and bases >= 18/20.

| Metric | Result |
| --- | --- |
| Type correct, step 1 only | 16/20 (80%) |
| Type correct, after step 2 check | 16/20 (80%) |
| Base game matched correctly | 17/20 (85%) |
| Quote found verbatim in text layer | 19/20 (95%) |
| Tokens total (prompt / completion) | 47384 / 4050 |
| Tokens per document (mean) | 2572 |
| Verdict | FAIL (on this run) |

Step 2 fixed: none. Step 2 broke: none.

## Dominion: Intrigue (separately)

- truth: standalone_compatible; step 1: standalone_compatible; final: standalone_compatible
- step 2 supports=True, corrected_kind=None, reason: explicitly states can play on its own or with base
- step 2 fixed it: no

## Errors by document

- 7-wonders-babel-mimrod-goodie: truth appendix/7-wonders-babel; step1 expansion, final expansion; base_game '7 Wonders' -> 7-wonders (ok) 
- carcassonne-over-hill-and-dale: truth standalone/None; step1 expansion, final expansion; base_game 'Carcassonne' -> carcassonne (ok) 
- carcassonne-south-seas: truth standalone/None; step1 expansion, final expansion; base_game 'Carcassonne' -> carcassonne (ok) 
- wingspan-automa: truth appendix/wingspan; step1 expansion, final expansion; base_game 'Wingspan' -> wingspan (ok) 

## Tokens per document

| Document | prompt | completion | reasoning | calls | latency s |
| --- | --- | --- | --- | --- | --- |
| catan-seafarers | 1944 | 224 | 121 | 2 | 6.452 |
| catan-5-6-player-extension | 1931 | 182 | 103 | 2 | 1.188 |
| catan-starfarers | 2957 | 220 | 149 | 2 | 0.578 |
| ticket-to-ride-nordic-countries | 2477 | 243 | 136 | 2 | 0.609 |
| ticket-to-ride-germany | 2762 | 275 | 206 | 2 | 1.079 |
| dominion-seaside | 2989 | 158 | 47 | 2 | 0.517 |
| dominion-alchemy | 2488 | 249 | 145 | 2 | 0.891 |
| dominion-intrigue | 3569 | 229 | 134 | 2 | 0.766 |
| 7-wonders-leaders | 1192 | 147 | 61 | 2 | 1.094 |
| 7-wonders-duel | 1094 | 180 | 92 | 2 | 0.86 |
| 7-wonders-duel-pantheon | 987 | 172 | 102 | 2 | 0.953 |
| 7-wonders-babel-mimrod-goodie | 791 | 193 | 100 | 2 | 1.188 |
| pandemic-on-the-brink | 4148 | 147 | 71 | 2 | 0.657 |
| pandemic-iberia | 3412 | 141 | 59 | 2 | 1.078 |
| pandemic-the-cure--experimental-meds | 3053 | 171 | 77 | 2 | 1.0 |
| carcassonne-over-hill-and-dale | 2103 | 228 | 138 | 2 | 0.719 |
| carcassonne-south-seas | 2067 | 204 | 121 | 2 | 0.734 |
| wingspan-european-expansion | 2725 | 223 | 135 | 2 | 0.874 |
| wingspan-automa | 2579 | 321 | 239 | 2 | 0.937 |
| wingspan-appendix | 2116 | 143 | 84 | 2 | 0.906 |

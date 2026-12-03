# Quote tail audit (no LLM)

Protocol: experiments/quote_tail_audit.yaml

| source | citations | quote not at the end of its passage | candidate: topic continues, text silent |
|---|---|---|---|
| answer | 364 | 241 | 154 (42%) |
| checklist | 126 | 71 | 51 (40%) |
| overview | 77 | 60 | 46 (60%) |

| game | citations | candidates |
|---|---|---|
| ark-nova | 123 | 76 (62%) |
| wingspan | 96 | 34 (35%) |
| pandemic | 66 | 36 (55%) |
| carcassonne | 62 | 24 (39%) |
| catan | 45 | 12 (27%) |
| dominion | 39 | 15 (38%) |
| game-b47d01d0 | 28 | 3 (11%) |
| rules-uno-colors-rule-mattel | 21 | 4 (19%) |
| the-witcher-old-world | 20 | 7 (35%) |
| game-of-thrones-hbo | 18 | 7 (39%) |
| scythe | 18 | 15 (83%) |
| terraforming-mars | 16 | 9 (56%) |
| game | 15 | 9 (60%) |

## Hand check (annotations/quote_tail_check.md, labels annotations/quote_tail_labels.json)
- candidates: 4 of 40 are real misses (precision 10%); near non-candidates (sim_quote >= 0.45): 1 of 20.
- estimate: about 4-5% of citations stop before a sentence of the same passage that the text should have said
  (42% candidates x 10%, plus a few outside the rule).
- real misses are conditions / exceptions / limits right after the quoted rule: Catan Longest Road exceptions (x2),
  Catan Distance Rule for the other settlements, Wingspan one fewer cube per round, Witcher Phase II options; plus the
  Mafia overview p. 10 (second win condition of the mafia) that triggered the audit.
- most candidates are NOT misses: the next sentence is the next setup step / checklist item covered elsewhere, an
  example, flavour text, or a different rule.
- quotes cut in the middle of a sentence: not found in the current pipeline (the cut quotes seen while reading were
  an artefact of printing only the first line of multi-line quotes).

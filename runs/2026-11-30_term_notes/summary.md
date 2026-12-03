# Term notes: results

Protocol: experiments/term_notes.yaml. Run: runs/2026-11-30_term_notes.

| variant | answers | refusals | with foreign words | foreign words / answer | original parentheses / answer | mean length |
|---|---|---|---|---|---|---|
| A | 16 | 0 | 11 | 3.44 | 1.69 | 533 |
| B | 16 | 0 | 1 | 0.06 | 0.00 | 564 |

B: translated terms listed 45, notes (anchored) 39 (87%); with a rules sentence 39; with a role 11; answers with >= 1 note 13/16.

Foreign words left in B:

- ark-nova: Що дає репутація? -> ['II']

## Hand check (evaluator; annotations/term_notes_labels.json)

Notes (39): useful 19, partial 13, useless 7; wrong anchor 2.
Pairs (16): facts same 13, partial 3, different 0; cleaner A 0, B 11, equal 5.
Amendment 1, A vs A2 (16): facts same 14, partial 2, different 0.

## Decision (evaluator, against experiments/term_notes.yaml)

- Original rule: foreign words B 0.06 vs A 3.44 per answer (met; the only one left is the Roman numeral "II"); notes
  useful+partial 32/39 = 82% (met); wrong anchors 2/39 = 5% (met); content same 13/16 (NOT met, needs >= 14).
- Amendment 1 (A asked again): A vs A2 same 14/16 - between the two fixed readings (<= 13 noise, >= 15 effect), so it
  decides nothing. Caveat: 5/16 A2 answers were the router's cached A answers (byte-identical). On the 11 freshly
  generated pairs A vs A2 is same 9/11 and A vs B is same 10/11 on the same questions: no sign that B changes content.
  The three A/B "partial" pairs go both ways (B richer once, A richer twice; one real fact lost in B: "or Animals
  Action" in Ark Nova reputation).
- Cleaner text: B 11, A 0, equal 5.
- Result: by the pre-fixed rule B is NOT adopted as default. The feature is built behind TERM_NOTES (off by default)
  so Vadym can judge it in the app; the default is his product call.
- Fixes after the hand check (general, with tests, not re-scored here): anchor matching no longer matches a short word
  to a different word (Thief -> "this"); a heading / label ("Шериф.", "Meeples Abbots") is used as the rules sentence
  only when no real sentence with the term exists (7 useless notes, 5 of them headings).

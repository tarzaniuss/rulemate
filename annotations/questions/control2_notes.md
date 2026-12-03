# control2.jsonl - second control set for the graph test (two-passage questions)

10 questions, author = llm_draft, checked_by: agent (not reviewed by a human; the Question schema has no checked_by field, so it is recorded here). Written from the PDF text layer only, without looking at any retrieval, graph, enrichment or run results. Scope = base document + evidence documents. Every question needs two different places; strict evidence_check: 10 ok, 0 problems.

| id | type | why two places are needed |
|---|---|---|
| ctl2_wingspan_01 | cross_ref | wingspan p10 (pink powers: only once between your own turns) + Appendix p7 (Kingfisher/Kingbird trigger on the Play a Bird action); the answer "only once" combines both |
| ctl2_wingspan_02 | expansion | European Expansion p9 (Bonelli's Eagle tucking counts as a predator succeeding) + Appendix p6 (Black Vulture pink power fires when another player's predator succeeds) |
| ctl2_carcassonne_01 | expansion | base p5 (no meeple in a feature that already has one) + Princess & Dragon p1 (tunnel segments are one connected road, fields separate) |
| ctl2_carcassonne_02 | rule_exception | base p5 (tied players all score full points) + base p6 (final scoring of an incomplete city, half points) |
| ctl2_catan_01 | expansion | base p4 (Longest Road needs at least 5 segments) + Seafarers p5 (Longest Trade Route counts ships and roads) |
| ctl2_catan_02 | expansion | base p5 (robber blocks production on its hex) + Seafarers p6 (gold field hex rolled gives free choice of resources) |
| ctl2_dominion_01 | expansion | base p7 (Gain: card goes to the Discard pile unless the card says otherwise) + Intrigue p9 (Torturer: Curses go to the hand) |
| ctl2_dominion_02 | cross_ref | base p4 (Curse cards are a pile in the Supply) + base p8 (game ends when any 3 Supply piles are empty) |
| ctl2_pandemic_01 | expansion | On the Brink p2 (Special Orders: pay Direct/Charter cards as with the Dispatcher) + base p8 (Dispatcher: Charter Flight card must match the city the pawn leaves) |
| ctl2_pandemic_02 | rule_exception | base p8 (Operations Expert builds a station without a City card) + base p4 (if all 6 stations are built, take one from anywhere on the board) |

Distribution: 2 per game (Wingspan, Carcassonne, Catan, Dominion, Pandemic). 7 of 10 use an add-on or appendix document (wingspan_01 Appendix, wingspan_02 EE+Appendix, carcassonne_01, catan_01, catan_02, dominion_01, pandemic_01). Types: expansion 6, cross_ref 2, rule_exception 2. All English.

Known risks:
- carcassonne_02: both passages are on adjacent pages of one short base rulebook (p5, p6); chunkers by page will still separate them, but a large chunk could hold both.
- dominion_02: the link "Curse pile is a Supply pile" is inferred from p4 (Curse cards placed in the Supply); the rulebook never says literally "the Curse pile counts for the three empty piles".
- catan_02: the rulebooks never discuss robber plus gold hex in one sentence; the answer is the combination of two general rules.
- wingspan_01: the answer "only once" rests on the pink-power rule (base p10); the Appendix p7 quote gives the trigger condition. Both pages 10 and 7 are in different documents.
- pandemic_01: the two passages share the term "Charter Flight", which makes the lexical link easy.
- catan_01: the "3 ships + 2 roads = 5 pieces" count assumes the line is connected through the settlement as stated in the question.

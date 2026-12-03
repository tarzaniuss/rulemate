# control.jsonl - control set for the P9 graph test (T9.5)

20 questions, author = llm_draft, checked_by: agent (not reviewed by a human). Written from the PDF text layer only, without looking at any retrieval, graph or P8/P9 results.
Purpose: check whether graph expansion helps exactly where the answer needs several places of the rules, and does not hurt on simple questions.

Distribution (structural type; the 4 Ukrainian questions keep their structural qtype and have language=uk, there is no qtype "ukrainian" here and no EN pairs):
- rule_exception 7, cross_ref 5, expansion 5, fact 3 (fact = single evidence, graph-neutral control).
- Games: Carcassonne 4, Wingspan 4, Catan 4, Dominion 4, Pandemic 4. Language: 16 EN, 4 UK (wingspan_04, catan_03, dominion_03, pandemic_01).
- Pandemic has 1 expansion question (pandemic_04). Dominion expansion uses Seaside; Catan uses Seafarers; Carcassonne uses The Princess & The Dragon; Wingspan uses the European Expansion plus the Appendix.
- evidence_check (strict, contiguous quotes): 20 ok, 0 problems.
- Scope = base document + evidence documents (per README rule). No pairs (paired_with = null).

Evidence pairs (main rule fragment + second fragment):
| id | type | fragments |
|---|---|---|
| ctl_carcassonne_01 | expansion | base p5 majority rule (others get nothing) + Princess&Dragon p5 fairy +3 "regardless of whether you score" |
| ctl_carcassonne_02 | cross_ref | exp p2 "list ... on page 3" + p3 table (large meeple) + p3 fairy protection |
| ctl_carcassonne_03 | rule_exception | base p5 place meeple on new tile + exp p4 princess forbids meeple + exp p6 abbot/other figures also forbidden |
| ctl_carcassonne_04 | fact | exp p2 dragon movement |
| ctl_wingspan_01 | rule_exception | base p6 egg cost per column + Appendix p12 "play another bird ... follow all other rules" |
| ctl_wingspan_02 | cross_ref | base p10 "Appendix contains descriptions of all bird powers" + Appendix p11 predator tuck/discard rule |
| ctl_wingspan_03 | expansion | base p6 cached food cannot pay + European Expansion p5 Coal Tit can spend cached food |
| ctl_wingspan_04 | fact (UK) | base p9 "no hand limit" |
| ctl_catan_01 | rule_exception | p4 3:1 / 2:1 harbors + Almanac p9 special harbor only for its resource |
| ctl_catan_02 | rule_exception | p3 one development card per turn + p5 any number of VP cards |
| ctl_catan_03 | cross_ref (UK) | p4 tip "combining 2nd and 3rd steps ... see Almanac" + Almanac p6 combined phase, harbor same turn |
| ctl_catan_04 | expansion | base p12 setup road + Seafarers p6 start with a ship |
| ctl_dominion_01 | rule_exception | p4 2-player victory piles 8 + p5 exception for Kingdom victory cards |
| ctl_dominion_02 | cross_ref | p6 "card descriptions at the end" + p16 Witch with no Curses |
| ctl_dominion_03 | expansion (UK) | base p15 Throne Room + Seaside p4 Duration cards stay in play, Throne Room reminder |
| ctl_dominion_04 | fact | p12 may not look through Deck/Discard |
| ctl_pandemic_01 | rule_exception (UK) | p7 events go to discard + p8 Contingency Planner removes the event from game |
| ctl_pandemic_02 | rule_exception | p4 eradication rule + p8 Medic auto-removal takes no action |
| ctl_pandemic_03 | cross_ref | p4 "discard or play an Event card (see page 7)" + p7 events any time + p8 hand limit applies at once |
| ctl_pandemic_04 | expansion | base p4 Share Knowledge only the matching card + On the Brink p8 Epidemiologist |

How chosen: I read all the main-group PDFs of the five games, listed multi-place rules (rule + exception/clarification, explicit "see page X" pointers, base + add-on conflicts) and removed topics that already appear in agent.jsonl and bgg.jsonl (compared only by question text): e.g. Catan VP-card reveal, resource shortage, Throne Room on Market, Merchant Ship clean-up, Magic Portal, Medic treat-disease action cost.

Known risks:
- Weakly separated pairs (risk that one chunk already holds both): dominion_01 uses neighbouring pages p4-p5; wingspan_02 has two quotes from one Appendix page (p11, plus a pointer on base p10); wingspan_01 and pandemic_01 use pages 6+12 and 7+8, so they are properly separate.
- wingspan_01: the second-bird power text on the card (base p10) has a missing habitat icon in the text layer, so the "second bird" rule rests on the Appendix; the egg-cost link is my combination of two rules (not stated as one sentence).
- wingspan_03: the Coal Tit "spend cached food" fact is only on the card text / Appendix of the expansion; the answer mentions Eurasian Nuthatch because it shares the Appendix entry.
- carcassonne_02: the table row "Expansion 1 / Large meeple" is a table; the quote works contiguously in the text layer but a parser may split the table. The answer also says castle protection, which is on the same page.
- catan_03 and the Combined Trade/Build page: the answer needs the Almanac entry (p6) and a tip (p4); in a chunker that splits by page, both chunks must be retrieved.
- dominion_03 (UK): Merchant Ship's own effect ("now and at the start of next turn") is not quoted; the answer relies on the Seaside p4 explanation only.
- pandemic_03: "play an Event card to reduce the hand" is stated in p4 and p7; the "any time" sentence also has a clause about drawing/resolving that does not apply here.
- fact questions: dominion_04 quote is two consecutive sentences in one paragraph; the answer's "top card of discard is visible" and "Trash may be looked through" is from the same page but a different paragraph (p8/p12), checked by hand.
- Not reviewed by a second reader yet; checker run by the evaluator is still needed.

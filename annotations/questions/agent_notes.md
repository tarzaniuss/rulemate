# Notes on agent.jsonl (T7.2, draft, checked_by: agent)

40 English questions (8 per game) + 10 Ukrainian pairs. All evidence quotes pass `ragrules.eval.evidence_check` (0 problems).
Unanswerable questions were checked by keyword search over all PDFs of the game (automa, abbot, possession, 5-6 players, city adjacency).

| id | qtype | why this type / doubts |
|---|---|---|
| ag_wingspan_01 | fact | single setup sentence |
| ag_wingspan_02 | fact | tie-break; single sentence |
| ag_wingspan_03 | rule_exception | general: habitat action activates brown powers; exception: Play a Bird activates no row (2 pages) |
| ag_wingspan_04 | cross_ref | base p8 (star nest wild) + appendix p3 (goal text) |
| ag_wingspan_05 | cross_ref | base p5 (cube marks goal) + p11 (cube placed even for 0) |
| ag_wingspan_06 | expansion | EE changes base round-end order (cubes stay until scoring). Could be argued as rule_exception; kept as expansion since the change comes from the expansion |
| ag_wingspan_07 | expansion | Photographer word list in appendix + EE adds coal/grey/honey. Appendix is `kind: appendix`, EE doc is the expansion |
| ag_wingspan_08 | unanswerable | Automa base rulebook is not in the corpus; EE only lists changes. Borderline: EE p11 does describe some Automa behaviour (steal, teal), but not action choice |
| ag_carcassonne_01 | fact | setup: 7 meeples + 1 on scoreboard |
| ag_carcassonne_02 | fact | incomplete monastery at end |
| ag_carcassonne_03 | rule_exception | "one meeple per feature" vs. joining two roads later (both on p5) |
| ag_carcassonne_04 | rule_exception | completed city vs incomplete city scoring (p5 and p6) |
| ag_carcassonne_05 | fact | farmers: both quotes on p6. Could also be seen as unanswerable-ish since the "supplementary rules" for farmers are not in the PDF; reference answer only states what the PDF says |
| ag_carcassonne_06 | cross_ref | p3 (opponent completes road) + p5 (scoring timing, meeple returns) |
| ag_carcassonne_07 | expansion | base p3 (meeple on just-placed tile) + Princess&Dragon p4 (Magic Portal) |
| ag_carcassonne_08 | unanswerable | abbot is only mentioned (components, first-game removal, expansion list); rules for placing/scoring are not in the PDFs. Borderline: a system could correctly say "abbots are left out of a first game" |
| ag_catan_01 | fact | 7 discard; 13 cards -> 6 |
| ag_catan_02 | fact | 4:1 trade without harbor |
| ag_catan_03 | rule_exception | dev card cannot be played on purchase turn; VP card exception (both p5) |
| ag_catan_04 | rule_exception | resource shortage: nobody gets it (p4) unless only 1 player affected (p10) |
| ag_catan_05 | cross_ref | piece limit p4 + almanac p12 + city upgrade p5 |
| ag_catan_06 | cross_ref | domestic trade rule p4 + trade almanac p14 (no bank trade on others' turn) |
| ag_catan_07 | expansion | base "must move the robber" p5 vs Seafarers pirate choice p6 |
| ag_catan_08 | unanswerable | Seafarers lists the 5-6 Player Extension by name only |
| ag_dominion_01 | fact | tie-break fewest turns; the question's setup (starting player, game ends on own turn) adds a small reasoning step |
| ag_dominion_02 | fact | bought card goes to discard; source text has typo "He my not use" (quote copied as is) |
| ag_dominion_03 | rule_exception | gained cards go to discard (p12) vs Mine puts card in hand (p14) |
| ag_dominion_04 | rule_exception | one Action per turn unless +Actions; Smithy gives none |
| ag_dominion_05 | cross_ref | Market (p14) + Throne Room (p15, p16). Answer "2 Actions left" taken from the rulebook's Throne Room entry |
| ag_dominion_06 | expansion | Intrigue dual-type cards (p6, p8) vs base Gardens wording (p14). The base game has no general statement that victory cards cannot be played, so the base side is weak evidence |
| ag_dominion_07 | expansion | Seaside Duration cards (p4, p8) change base clean-up (base p6) |
| ag_dominion_08 | unanswerable | Possession (Alchemy) is not mentioned in any provided Dominion PDF |
| ag_pandemic_01 | fact | hand limit |
| ag_pandemic_02 | fact | player deck runs out, no reshuffle |
| ag_pandemic_03 | fact | setup table is extracted as scattered text, quote is a reconstruction of table words (passes check) |
| ag_pandemic_04 | rule_exception | Treat Disease removes 1 cube; cured colour removes all (p4) |
| ag_pandemic_05 | cross_ref | Epidemic Infect step (p6) + outbreak (p7) |
| ag_pandemic_06 | cross_ref | event timing example (p7) + Quarantine Specialist role (p8) |
| ag_pandemic_07 | expansion | base Scientist (p8) + On the Brink Complex Molecular Structure (p3). The answer "5" is stated explicitly on OTB p3 |
| ag_pandemic_08 | unanswerable | city connections exist only on the board map image. Needs the image, so text-layer RAG cannot answer; fine as negative but a human may view it differently |
| ag_wingspan_02_uk | ukrainian | pair of ag_wingspan_02 (fact) |
| ag_wingspan_04_uk | ukrainian | pair of ag_wingspan_04 (cross_ref) |
| ag_carcassonne_04_uk | ukrainian | pair of ag_carcassonne_04 (rule_exception) |
| ag_carcassonne_07_uk | ukrainian | pair of ag_carcassonne_07 (expansion) |
| ag_catan_01_uk | ukrainian | pair of ag_catan_01 (fact) |
| ag_catan_05_uk | ukrainian | pair of ag_catan_05 (cross_ref) |
| ag_dominion_03_uk | ukrainian | pair of ag_dominion_03 (rule_exception); card names left in English |
| ag_dominion_07_uk | ukrainian | pair of ag_dominion_07 (expansion) |
| ag_pandemic_05_uk | ukrainian | pair of ag_pandemic_05 (cross_ref) |
| ag_pandemic_04_uk | ukrainian | pair of ag_pandemic_04 (rule_exception). No Ukrainian pair for an unanswerable question: evidence_check flags empty evidence for qtype `ukrainian` |

## H4 applied (reviewer fixes, see review_agent.md)
- 12 fix rows applied as specified: pandemic_03 (exact contiguous quotes), pandemic_05 and pandemic_05_uk (exact outbreak quote), pandemic_06 (qtype -> fact, added p7 Event timing quote), pandemic_07 (Complex Molecular Structure named), dominion_04 (-> cross_ref), dominion_05 (added p15 quote), dominion_06 (text, Gardens quote dropped, extended Intrigue p6 quote), catan_04 (single affected player), carcassonne_03 (added most-meeples quote), carcassonne_05 (narrowed question/answer/evidence), carcassonne_08 (abbot in a garden).
- ag_pandemic_08 replaced by "How long does a typical game of Pandemic take?" (unanswerable); no play-time keywords (minutes/hours/duration) in pandemic or pandemic-on-the-brink.
- Removed non-schema `checked_by`; all rows now author = llm_verified.
- qtype counts now: fact 13, rule_exception 7, cross_ref 8, expansion 7, unanswerable 5, ukrainian 10.
- Validation: evidence_check 0 problems; strict contiguous-quote test 0 failures (hyphen line breaks joined); cross_ref >= 2 evidence; 10 uk twins with identical evidence.

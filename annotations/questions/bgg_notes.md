# BGG questions: notes (draft, checked_by: agent)

Source: thread titles from the public "Rules" forums on BoardGameGeek (forum list via api.geekdo.com, no login). Post bodies were not readable (HTTP 403), so each question text is a short rewording in player voice of the thread TITLE, not of the post. `source_url` points to the thread. Reference answers and evidence come only from our PDFs (PyMuPDF text layer), not from forum replies.

| id | qtype | comment |
|---|---|---|
| bgg_wingspan_01 | fact | Power optionality; thread asks about caching food. |
| bgg_wingspan_02 | cross_ref | Needs the birdfeeder reset rule plus the bonus-food step (both on p7). Hesitated: could be fact. |
| bgg_wingspan_03 | expansion | Answer only in European Expansion p2 (round end powers do not trigger pink). Direction of the interaction (who tucks) is my guess from the title. |
| bgg_wingspan_04 | cross_ref | Combines steal wording (EE p4) with "cannot spend cached food" (base p10). The rules never say "cached food cannot be stolen" outright, so the answer is an inference. Unsure. |
| bgg_wingspan_05 | unanswerable | "Hummer point tracker" is not in our Wingspan PDFs (probably a component of another product). Unsure whether it is truly absent from the other expansions. |
| bgg_wingspan_06 | expansion | Thread title is only "Play second bird benefits"; the question is my guess at its content. Evidence spans base, appendix and EE. Unsure. |
| bgg_carcassonne_01 | cross_ref | Turn order (p3) plus meeple return after scoring (p4). |
| bgg_carcassonne_02 | fact | Plain scoring rule. |
| bgg_carcassonne_03 | fact | Direct quote on unplaceable tiles. |
| bgg_carcassonne_04 | expansion | Inference from step order (dragon in step 1b, fairy in step 2) plus the Volcano exception. Title is "Timing of Fairy Placement?". |
| bgg_carcassonne_05 | unanswerable | River rules live in "supplementary rules" not present in our PDFs. |
| bgg_carcassonne_06 | rule_exception | Princess removes a knight, then no meeple this turn. The thread title is only "Volcano and Princess Questions", so the exact content is my guess. Unsure. |
| bgg_catan_01 | cross_ref | Knight card vs rolling a 7: needs p5 (knight) and p11 (7 and discard). |
| bgg_catan_02 | fact | Direct statement in the almanac. |
| bgg_catan_03 | rule_exception | Longest Road special cases (tie, set aside). |
| bgg_catan_04 | fact | Reclassified in H4: the rulebook answers it (only the player on his own turn can win, so no tie-break). |
| bgg_catan_05 | expansion | Seafarers closed/open route definitions. Title was phrased about routes connecting to another player's settlement. |
| bgg_catan_06 | expansion | Gold field rule. |
| bgg_dominion_01 | rule_exception | Throne Room plus Feast (card clarification). |
| bgg_dominion_02 | fact | Moat reveal returns to hand. Question paraphrases the thread title. |
| bgg_dominion_03 | cross_ref | Remodel text (p15), worked example "+2 coins" (p10) and Gold cost (p2). The Gold cost evidence is the sample card layout, which is weak. Unsure about the thread's real content ("Remodel a Gold card"). |
| bgg_dominion_04 | unanswerable | 2019 errata is not in the old rulebook PDFs. |
| bgg_dominion_05 | expansion | Intrigue 5-6 player setup. The thread title is "Number of VP cards in 6-player games?". |
| bgg_dominion_06 | expansion | Intrigue Minion clarification; thread title "Minion + Secret Chamber question". |
| bgg_pandemic_01 | fact | Commonly overlooked rules page. |
| bgg_pandemic_02 | rule_exception | Two Epidemic cards drawn together. |
| bgg_pandemic_03 | fact | Quarantine Specialist and setup cubes. |
| bgg_pandemic_04 | cross_ref | Epidemic Infect step (p6) plus eradication rule (p4). |
| bgg_pandemic_05 | expansion | On the Brink, Virulent Strain challenge. |
| bgg_pandemic_06 | unanswerable | No solo rules in our PDFs. |


## Видалено (2026-10-07, рішення Вадима, варіант Б)
Питання, зміст яких вгадано лише з розмитого заголовка теми (тіла тем BGG недоступні, 403): bgg_carcassonne_06, bgg_dominion_03, bgg_wingspan_03, bgg_wingspan_06. Без source_url: немає. Лишилось 26 питань.

## H4 applied (2026-10-07)
Checker review (review_bgg.md) applied to all 8 fix rows: catan_04 (now fact, with evidence), carcassonne_04 (answer and quotes), catan_03, pandemic_05, pandemic_04, dominion_05 (answer/evidence), wingspan_02 (now fact), wingspan_04 (kept, two quotes added, hedged answer, cross_ref). The optional "friendly robber" question was not added (this file holds BGG-derived questions only). All 26 set to author llm_verified.
Final qtype distribution (26): fact 9, expansion 6, cross_ref 4, unanswerable 4, rule_exception 3.
Validation: evidence_check 26 ok, 0 problems; all quotes contiguous on their pages; every cross_ref has at least 2 evidence.

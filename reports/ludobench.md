# T7.3 LudoBench (external question set): result

Date: 2026-10-08. Verdict: **not used** (no draft file `annotations/questions/ludobench.jsonl` was created).

## What it is
There are two unrelated "LudoBench" projects.
- Dice game Ludo, arXiv 2604.05681 (480 spot scenarios). Irrelevant to us.
- **LudoBench, ICLR 2026 (University of Michigan; HF dataset `launch/LudoBench`)**: a multimodal benchmark where a model sees a *picture of a game state* and answers a question. Three tiers: T1 perception (count things in the image), T2 rules integration (apply rules to the state), T3 short-horizon optimization.
  Source: https://huggingface.co/datasets/launch/LudoBench (paper PDF on OpenReview was behind a browser check and could not be read; paper details are not verified here, only the dataset card and data).

## License, access, format
- License MIT (dataset card). Open, no gating; the rows are readable through the public HF datasets-server API without registration.
- Fields: ID, Game, tier, Question, Answer, game_state_url (path to a PNG of the board/hand). 638 rows, one `test` split. Images (about 1.2 GB) were not downloaded.
- Downloaded only the 638 text rows: `data/external/ludobench/` (rows_*.json, all.json). Not committed (data/ is gitignored).

## Coverage of our games
Games in LudoBench: Kingdomino, Res Arcana, Pax Renaissance, Carcassonne, Catan. Wingspan, Dominion and Pandemic are absent.
Rows: Carcassonne 40+40+50 = 130, Catan 40+40+31 = 111 (T1/T2/T3).

## Why it does not fit P7
1. Every question refers to "the given landscape / game state / scoreboard / hand" and is answerable only from the image (for example "How many red settlements are there on the board? -> 2"). Without the image there is no answer, so it cannot be a text-only RAG question.
2. The answers are counts or computed scores of a specific position, not rules. The rulebook gives at most the general scoring rule; a quote from our PDF would not be evidence for the stated answer.
3. No page or quote references, and no rulebook version is given (the dataset only says rulebooks were given as none / text / image). Whether they match our PDFs is unknown. Carcassonne questions mention "highwayman" meeples, which suggests a variant or expansion that may not be in our Carcassonne PDF (not checked).
4. Rewriting them into text-only rule questions would mean inventing new questions, which the task forbids ("only what is in the source").

Counts: relevant rows 241; candidate text-answerable questions 0; included 0; rejected 241 (all image-dependent, no evidence mapping). Auto-check evidence_check: not run (no file).

## Conclusion
Do not use for P7. Optionally cite in the thesis related-work as an existing board-game rules benchmark that is multimodal and state-based, unlike our text-rulebook retrieval setting.

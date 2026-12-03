# Web fallback ("not in the rulebook -> search the web") - research, phase A (outside the application)

Author of the labels below: the executor (coding assistant), NOT a human. Every label is in `reports/webfb_labels_research.json` and `reports/webfb_labels_final.json`; criteria were fixed in `experiments/web_fallback.yaml` before each measurement. Vadym's blind sheet: `annotations/webfb_review.md` (13 control questions, old vs new, key `annotations/webfb_review_key.json`). Code: `src/ragrules/webfb/`, runner `scripts/run_webfb_exp.py`, tests `tests/test_webfb.py` (20 tests, network/LLM mocked; `pytest tests -q` = 461 passed). Application (`app/`) untouched, nothing committed.

## 1. Setup
- 60 own questions (`annotations/questions/webfb.jsonl`): 9 games (Catan, Dominion, Pandemic, Carcassonne, Wingspan, Scythe, Terraforming Mars, Ark Nova, Game of Thrones), EN 45 / UK 15, types: edge cases 25, compatibility 9, meta (players/time/age) 8, tips 8, errata/edition differences 4, official FAQ 3, traps (nonexistent card/habitat) 2, out-of-rules 1. Split fixed in the yaml BEFORE any search: 40 research, 20 control (random stratified, seed 20261018). Control was searched only by the frozen scheme and by the old scheme.
- Research questions were read in two halves: R20 (every 2nd; used to tune) and R20' (the other half; used once to check the chosen scheme).
- Labels (rubric in the yaml): useful / on_topic / wrong / refusal (missed or justified). "Useful" needs: direct answer, claims supported by a verified quote (>= 80% of quote words in the shown excerpt), agreement with whatever the executor could check (rulebook text, official page, several sources), source marked unofficial with link.
- Old scheme (replica of `reports/tavily_exp.md`): basic search of "<game> <English question>", 150-word snippet fragments, top 3 + rulebook excerpts, free-text answer. The rulebook part in my replica is BM25 + bge-reranker over the game's PDFs (not the pilot dense index), so it is comparable, not identical; it gives the old scheme an advantage on questions the rulebook answers.

## 2. What was tried (research questions R20, 20 q, useful count; wrong; notes)
| step | change | useful | wrong | finding |
|---|---|---|---|---|
| old | replica of previous scheme | 11 | 0 | 7 refusals although web had the answer; 5 of 11 "useful" came from the rulebook |
| v1a | web-only prompt (JSON), full page text (`include_raw_content`, same 1 credit), 220-word windows with title+heading, BGG/SE full text via their official APIs, YouTube/Facebook/shops excluded, off-game pages dropped, links built in code | 12 | 0 | 4 searches returned junk: a long question is a poor search query (job ads, police sites) |
| v1b | + `search_depth=advanced` (2 credits) | 13 | 0 | +1 for 2x the credits = not worth it (advanced gives 1-2k-char chunks for reddit/BGG, but those I fetch through the APIs anyway; reddit stays snippet-only) |
| v1a2/v1c | JSON mode; keyword query "<game> <keywords> rules" | 11 / 12 | 0 / 1 | each query alone misses 3-4 questions, different ones; v1c gave a WRONG answer from a Steam page of the digital Wingspan Asia ("base game needed", the box game is standalone) -> digital-store pages dropped |
| (bug) | JSON answers cut by token limit when the model wrote Ukrainian as unicode escapes (2/20 parse errors) | | | replaced by a plain-text answer format STATUS/ANSWER/SOURCES (0 errors after) |
| v2a | both queries merged, tagged format, digital pages dropped | 13 | 0 | |
| v2b | windows 150 words, 6 windows, 3 per page | 15 | 0 | smaller windows pick the right passage more often |
| v2c | 2nd query written by the model (English FAQ-style) instead of the template | 16 | 0 | satisfied its pre-set criterion (>= +1, no new wrong) |
| v2d | v2b + 2 rulebook excerpts as "reference, rulebook wins" | 17 | 0 | +1 (fixes one refusal, worsens one answer into a misleading "Yes"): no clear gain, extra moving parts -> NOT adopted. Putting the rulebook in the prompt is not needed; web-only mode does not refuse |
| v2e | retry once with 2 model-written queries when the first attempt is weak (partial / no answer / 0 verified quotes) | recovers 1 of 4 weak cases | 0 | adopted (cost only on weak cases) |
| prompt v4 | one sentence: ignore digital/app versions | | | the Wingspan "deck runs out" answer stopped describing the Steam app; retry then found the physical-game rule |
Held-out R20' (v2c, not tuned on): 16 useful, 4 on_topic, 0 wrong, 0 refusals. Research total for v2c: 32/40 = 80%.
Not worth / not done: Tavily Extract (tested on 3 BGG/reddit/SE URLs: all "Failed to fetch", still 1 credit charged -> community pages go through BGG/SE APIs instead); Tavily Research (cost per request is 4-110+ credits and cannot be capped, answer is Tavily's own model -> not tried); `include_answer` (Tavily's LLM, not open); YouTube/video (no text); a second language query (UK questions are searched in English; not needed on this set). Signals tried as "is the answer really in the source": number of verified quotes / distinct domains / publisher domain do not separate useful from on_topic (verified>=1: useful 32 of 37); only status `partial` or 0 verified quotes marks weak answers (all 3 such cases were on_topic or refusals) -> used as the retry trigger and as a UI "check this" flag.

## 3. Final scheme (frozen before control)
1. English search text: the question itself (EN) or the model's English rewrite (UK); plus ONE model-written FAQ-style query (1 service LLM call, ~150 tokens). Both queries: Tavily `search`, `search_depth=basic`, `max_results=6`, `include_raw_content="text"`, `topic=general`, `exclude_domains` = video/social/shops. 2 credits per question.
2. Drop: digital-version stores/platforms (Steam, GOG, Nintendo, BGA, apps...), pages that do not mention the game name, windows with prompt-injection phrases.
3. Full text of BGG threads and Stack Exchange answers through their official APIs (free; BGG token in `.env`); reddit/others stay at Tavily snippet.
4. Clean the page text, cut into ~150-word windows (paragraph aware, prefixed with page title + heading), rerank all windows with bge-reranker-v2-m3 against "<game>: <question>", keep 6 windows (<= 3 per page, score >= -2.5, ~2400 tokens). If nothing passes: no LLM call, "not found".
5. Web-only prompt (no rulebook excerpts), Gemini via the router: output STATUS/ANSWER/SOURCES; the model must quote exact words; code verifies every quote against the excerpt and builds the "Unofficial source (web)" label with links of VERIFIED sources only (publisher sites are marked as such). Web text is data: instructed to ignore instructions inside; injection phrases filtered. Prompt ~2.5-3k tokens + 1200 max completion (< 6000).
6. If the first attempt is weak -> one retry with 2 other model-written queries.
7. When to switch on: after the rulebook answer is a refusal (or retrieval score below the existing threshold). The web answer itself does not depend on the rulebook, so the trigger can be anything (also a "search the web" button). Show answers with `partial` or no verified quote with a "check the source" mark.

## 4. Result on CONTROL questions (frozen scheme vs old scheme), executor labels
| set | scheme | useful | on_topic | wrong | refusal missed | refusal justified |
|---|---|---|---|---|---|---|
| control, all 20 | final | 16 | 3 | 0 | 0 | 1 (trap) |
| control, all 20 | old | 15 | 0 | 1 | 3 | 1 (trap) |
| control, rulebook partial/no answer (12) | final | 8 | 3 | 0 | 0 | 1 |
| control, rulebook partial/no answer (12) | old | 7 | 0 | 1 | 3 | 1 |
| control, rulebook answers (8) | final / old | 8 / 8 | | | | |
| earlier 25 questions (all PDF-unanswerable), every 2nd = 13 | final | 10 | 2 | 0 | 0 | 1 |
| same 13 | old | 4 | 0 | 0 | 8 | 1 |
Honest reading: (a) pre-set criterion "useful >= old + 3" was NOT met on control (16 vs 15; 95% intervals 58-92% vs 53-89% overlap): the control set is half rulebook-answerable questions, where the old scheme (which keeps the rulebook in the prompt) is as good. (b) On the real fallback population - the earlier 25 questions on which the rulebook did not answer - the old scheme refused 8 of 13 although the web had answers (4 useful, matches "about one in five..one in three"), the new one answered 12 of 13, 10 useful (n small, labels by the executor). (c) Criteria 1, 3, 4 met: useful 16 >= 12, wrong 0, trap refused, 18 of 19 answers have a verified link, the 19th (wingspan_03, "where is the official FAQ") is flagged "no citation verified". (d) Wrong/odd answers stay possible: on control `catan_03` ("recommended age and time of Catan") returned Catan Junior ages (wrong product, explicitly named) = on_topic; `arknova_01` too generic; research had a Steam-page error (fixed) and a digital-version answer.
Examples (see sheet for links): `wf_dominion_08` (UK) correct end-of-game and tie rule with Dominion Strategy wiki + reddit links; `wf_scythe_02` correct Factory rule (BGG thread + rulebook PDF) where the old scheme wrongly summarised BGG ("mechs cannot move onto the Factory"); `bgg_pandemic_06` found the official solo rules (BGG thread + Z-Man PDF) where the old scheme refused; `fx_carcassonne_03` pig rule answered exactly as one review site says, but the executor could not confirm it against the rulebook (on_topic).

## 5. Cost
- Tavily credits: own counter 266 for the whole research (budget 450): research 168 (incl. 4 probes), control 70 (final 50 + old 20), earlier-25 check 28. Control only: 2.5 credits/question for the final scheme (2 + retries), 1 for the old. `GET /usage` of the account still showed 64 right after the run (not updated or counted differently) - to be re-checked by the owner. Free plan 1000/month: ~400 web answers/month.
- LLM (gemini-3.5-flash-lite via router, experiment mode): about 550-570k tokens in total (answers of all variants + rewrites); final scheme ~2.5k tokens per question (50.8k for 20 control questions incl. retries), 12.8 s per question (search, rerank, 1-2 LLM calls, BGG API throttle 5 s).
## 6. Limits and risks
- Quality: 80% useful on n=20 control is a wide interval (58-92%); labels are the executor's. Unverifiable cases (e.g. advice, unusual rulings) are labelled on_topic at best. Sources may be wrong (reviews, reddit); the answer says where it comes from and shows the link.
- Edition/product mix-ups (Catan Junior, digital versions, expansions) remain the main failure; the model is told to flag them, not always successfully.
- Copyright/licence: only short quotes (<= 30 words) in the answer, links to the source; BGG API and Stack Exchange (CC BY-SA, attribution needed) have terms; the full text of pages stays in a local cache only. Rulebook PDFs of publishers appear among web results (Tavily returns text) - they are quoted like any page.
- Privacy: the question (and game name) leaves the machine to Tavily and Gemini; no user data otherwise. Show a notice and let users switch it off.
- Security: web text is untrusted; filtered for injection phrases and the prompt forbids obeying it; links come from code, not from the model. Not tested against a determined adversary.
- Dependence: Tavily free tier; if 401/403/429/432/433 appears the client stops without retry.
## 7. What Vadym can check himself
Open `annotations/webfb_review.md`: 13 control questions, two answers each (order random), rate A and B, open 1-2 links per answer and see whether the page really says it. Questions to look at first: `catan_03` (age and time of Catan: one answer talks about Catan Junior), `wingspan_03` (does the answer give a real link to the FAQ?), `catan_09` (nonexistent card: the right behaviour is "not found"), `scythe_02`, `dominion_08`. Then try two or three questions of his own in the same way: if he finds a wrong answer with a convincing look, that is the main risk to weigh.
## 8. Missing for integration (not done, `app/` untouched)
Move `webfb` into the backend with `mode="system"` router and the system limits file (no cerebras; Gemini free-tier RPM 15 means ~2-3 web answers per minute with retries); a Tavily key and BGG token in `.env`; per-user daily cap and a global credit counter (stop at the plan limit, never pay-as-you-go); cache by normalized question; UI: label "Unofficial source (web)", links, "check the source" mark for weak answers, privacy notice, off switch; an endpoint/field in `schemas_api.py` (not invented here); decision on the trigger (PDF refusal vs button); monitoring of BGG/SE rate limits; optional: official-FAQ domain list per game and per-game aliases for the game-name filter.

# Tavily as a fallback search when the PDF did not answer — run `2026-10-18_tavily_exp`

Research script `scripts/run_tavily_exp.py`; application and main index untouched. Quality is NOT assessed here (blind rating by Vadym: `annotations/tavily_review.md`, key `annotations/tavily_review_key.json`).

## What was done
- Questions: 25/25 (24 evaluation questions of the forum run where the PDF did not answer + new `tv_catan_6p`, Catan base only, without 5-6 Player Extension); file `annotations/questions/tavily_exp.jsonl`.
- Tavily search (basic, `include_answer=false`, no `include_domains`, max_results 6): 25 requests = 25 credits. Query = game name + English rewrite of the question (service model via the router; English questions as they are).
- Tavily Extract (basic): 2 requests (1 credit each, 1 URL per request). Rule fixed in the code: only when no snippet fragment reached the minimum reranker score, extract the top search result (2 questions).
- Credits spent by this experiment: 27 (budget 70); the earlier forum run had used 57 credits on the same free plan (counter cache/forum/tavily_requests.json).
- Pipeline as in the forum run: fragments of 150 words, bge-reranker-v2-m3 with the question, <= 3 web fragments (<= 2 per page) with score >= -2.5, total context 2500 tokens, gemini-3.5-flash-lite through the router (experiment, no fallback). pdf_only answers are reused from the forum run.

## Numbers
- Questions with web fragments above the threshold: 23/25.
- Questions where PDF+web differs from pdf_only (new answer generated, text differs): 23/25; web fragment present in the used context: 22; an answer cites a web fragment as the confirming source: 4; refusal -> non-refusal: 5.
- Own source thread removed from Tavily results (question's origin thread): 8 URL(s).
- Top domains in answer contexts: reddit.com (8), catan.com (5), boardgamegeek.com (4), images-cdn.zmangames.com (4), facebook.com (3), youtube.com (3), 64ouncegames.com (3), boardgames.stackexchange.com (2).
- Top domains among all search results: reddit.com (18), youtube.com (16), facebook.com (11), boardgamegeek.com (8), catan.com (6), boardgames.stackexchange.com (5), wiki.dominionstrategy.com (4), riograndegames.com (4).
- LLM tokens (PDF+web answers): prompt 76190, completion 1308; rewrite 774.
- Time: sum of per-question wall time 102.7 s (incl. Tavily, reranker, LLM); answer latency sum 23.7 s.

Page texts are in cache/tavily (not in git); the repository holds only <= 300-char excerpts and links.

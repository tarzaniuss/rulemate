# Forum pipeline diagnostic (2026-10-18), before the full run

Criteria, threshold (-2.5), prompts and experiments/forum.yaml are unchanged. Only pipeline errors were fixed.
Real requests used: Tavily 9 credits in total (3 in diagnosis + smoke2), SE about 16 (quota left 257/300), BGG about 20 (cached afterwards).

## Stack Exchange
- Endpoint and parameters were correct: `GET /2.3/search/advanced?site=boardgames&q=...&filter=withbody&answers=1` returns HTTP 200,
  no error_id; `/search/excerpts` behaves the same. `site=boardgames` is valid.
- Cause of 0 results: the search ANDs every term. The full question with the game name ("Wingspan How does the Automa decide
  which action ...") returned items=0 on both endpoints; "Carcassonne abbot" returned 2, "carcassonne" 5, "wingspan" 3.
  Not the answer/score filter (it is applied after search) and not the thread-exclusion (these questions have no source thread).
- Fix (code error): `SEClient.search_keywords` tries "<game> + 6/4/3/2/1 keywords" (stopwords and game words removed, longest kept),
  stops at >= 3 questions, <= 5 requests per question. Carcassonne now 8 questions, Catan 3.
- Still 0 for the two Wingspan questions (even "wingspan automa"): SE has Wingspan questions, but nothing on the Automa or on
  covered bird slots. That is "the forum is silent", not a bug. For Carcassonne (25 fragments) and Catan (10) no SE fragment
  reached the minimum reranker score, so se_only = pdf_only.

## BGG
- Tavily query already contained the game name ("Wingspan <question>"), but Tavily is semantic: of the top 10 hits the 3rd was
  "[SOLO] EDP's solo rules for Agricola ..." (thread 2474914), because the question is about "solo". Only 4 threads were then
  taken in search order without any check. Results also include blogs, videos, geeklists (ignored, only /thread/ ids are used).
- Fixes: (1) two Tavily queries (2 credits/question): "<game> <question>" and "<game> <keywords>", hits interleaved;
  (2) a thread is used only if the normalized game name occurs in its subject or first post (up to 8 fetched, 4 taken;
  smoke2 rejected 4 off-topic threads in fx_wingspan_01/fx_catan_01); (3) fragments need a reranker score >= -2.5 (same value
  as the PDF trigger rule, not tuned); the reranker already ranks only fragments of the accepted threads, <= 2 per thread, 3 total.
- Note: Agricola thread 2474914 also passes the name filter if a post mentions Wingspan, so it can still appear; it scored low
  (1.93) but was taken because nothing else was above the minimum. Not forced out.

## Smoke 2 (runs/2026-10-18_forum_smoke2, 4 questions, same threshold)
| question | bgg fragments used | se fragments used | answer with BGG |
|---|---|---|---|
| ag_wingspan_08 | 3 (threads 2255847 x2, 2474914) | 0 (no SE hits) | answers (Automa deck); was refusal before |
| ag_carcassonne_08 | 3 (3210633, 2718292, 2393859) | 0 (8 questions, all below min score) | answers (gardens score like abbeys, marked unofficial) |
| fx_wingspan_01 | 0 (all below min score) | 0 | refusal as pdf_only |
| fx_catan_01 | 3 (1342599 x2, 140910) | 0 (3 questions, below min score) | answers (cites page 8 of the rulebook) |
Whether these answers are useful is for Vadym's rating; I did not judge it. Smoke 2 repeated the run on the same 4 questions
twice (the second after adding the 1-keyword SE fallback) with identical outcomes; LLM answers of the 2nd pass came from the router cache.
The forum review sheet from smoke2 was written outside the repo (annotations/ untouched).

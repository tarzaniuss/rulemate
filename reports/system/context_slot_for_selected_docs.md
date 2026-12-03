# Context slot for deliberately selected documents (improvement #4 of answer_fact_recall.md)

No LLM calls. Retrieval is real (bge-m3, bge-reranker, Qdrant, Postgres); planner plans are read from the router disk
cache (transport raises, so a cache miss = no plan). Script: `scripts/system_context_slots_check.py`
(runs `runs/2026-10-23_context_slots_cap16000/`, `runs/2026-10-23_context_slots_cap6000/`; scenarios `plan` = what `ask()`
does, `noplan` = `select_context` without plan = how `system_demo_run.py` recomputes the stored `context_chunk_ids`,
`scope` = dataset scope selected by the user).

## 1. Root cause of "0 chunks for qd_carcassonne_06"

Two separate findings; the first explains the 3 RETRIEVAL misses.

1. **The stored context was not the context of the answer.** `system_demo_run.py` stores `context_chunk_ids` /
   `retrieved_chunk_ids` from a *second* call `coverage()` -> `select_context(..., plan=None)`. Without a plan the expansion is found only by
   `autodocs.find_named`. Its key for "Carcassonne: Expansion 3 - The Princess & The Dragon Rulebook" was `[3, princess, dragon]`
   (the edition number is not a generic word) and must occur contiguously; the question says "Princess & Dragon", so no match,
   the expansion was not in scope, base game only (16 of 16 base chunks, 0 expansion chunks, `document_not_in_scope`).
   The real `ask()` had the planner's `documents=[expansion]`, which is why `auto_documents` lists it and the answer cites it.
   Re-running the real `ask()` selection with the cached plan (cap 16000): 15 expansion chunks in the context, gold facts 3/3 (before any change).
2. **A real, smaller gap exists in the budget stages.** With the primary-model cap 16000 every selected document gets chunks in all 36
   questions (the plain budget is 9000 tokens, expansions are small). At the 6000 cap (Groq / local fallback; plain budget 2500) one
   case has a selected document with **0 chunks**: `qd_dominion_06` (setup question about Intrigue). Evidence: the Intrigue chunks
   are the top 7 by reranker (scores 2.85, 1.72, 0.99, 0.93, -0.56, -1.68, -2.67, base best -3.42), they are in the retrieved set, but
   the section completion (`sections.expand`, order = main section + its neighbours, then the other selected chunks) fills the whole
   budget with the base game's setup section and drops the Intrigue chunks. Same mechanism in `general.merge_with_anchors` (anchors first).
   Retrieval's `select_by_tokens` itself can also starve a document when the base game fills the budget.

## 2. The rule

`retrieval.select_with_slots` (retrieve / retrieve_multi), `retrieval.slot_first` (used by `sections.expand` and `general.merge_with_anchors`),
`retrieval.guaranteed_ids`. Guaranteed = documents deliberately selected (user-selected, named in the question, planner `documents`),
**not the base game** (it is always searched; it is what must not be starved, and giving it a slot only displaced other chunks in the scope run).
- At least `SLOT_CHUNKS = 2` of its best reranked chunks, at most `SLOT_SHARE = 0.2` of the budget for the document (its first chunk is always allowed).
- Sanity floor: a chunk is forced only if `score >= best candidate score - SLOT_FLOOR_GAP`, `SLOT_FLOOR_GAP = 9.0`. Data (36 questions, 99 gold-quote chunks, reranker logits): gap of gold chunks
  to the best candidate p10 0.0, median 0.67, **max 8.37** (0 of 99 below the floor); gap of the other 929 candidates median 7.1,
  max 16.9, **255 (27%) below the floor**. So the floor never excludes a chunk that holds a gold quote and removes the clear noise.
- The reserved chunks are taken first, the rest of the budget is filled by rank as before (total never above the budget; the base game gives
  up only its lowest ranked chunks). If the document already has 2 chunks in the normal selection nothing changes. `GUARANTEE_SELECTED=False` restores the old behaviour.
- `slot_first` in the later stages: the first 2 selected chunks of each guaranteed document are placed in front of the priority order.
- Related fix in the same area, `autodocs.distinctive`: a pure number in a title ("Expansion 3") is no longer part of the name key when
  other name words remain, so the no-planner path (planner failure) also recognises "Princess & Dragon". This is what repairs the stored-path misses.

## 3. Before / after (all numbers from the runs above)

Facts = gold key facts whose quote is in the final model context (after `build_messages` trimming); 100 facts in 36 questions.

| scenario | cap | facts in model, before | after | selected docs with 0 chunks before -> after |
|---|---|---|---|---|
| plan (`ask()` path) | 16000 | 99/100 | 99/100 | 0 -> 0 |
| noplan (stored-context path) | 16000 | 95/100 | **98/100** (carcassonne_06 0/3 -> 3/3; from the `find_named` fix) | expansion not selected at all -> 0 |
| scope (docs selected by the user) | 16000 | 99/100 | 99/100 | 0 -> 0 |
| plan | 6000 | 84/100 | 84/100 | 1 (dominion_06) -> **0** |
| noplan | 6000 | 85/100 | **88/100** | |
| scope | 6000 | 84/100 | 84/100 | 1 -> **0** |

Per question (documents selected by name/planner; chunks of that document in the model context; before -> after):

| question | cap 16000 plan | cap 16000 noplan | cap 6000 plan | tokens (16000 / 6000) |
|---|---|---|---|---|
| qd_catan_06 (seafarers) | 31 -> 31 | 28 -> 28 | 7 -> 7 | 6654 -> 6654 / 1632 -> 1632 |
| qd_dominion_06 (intrigue) | 11 -> 11 | 17 -> 17 | **0 -> 1** | 7380 -> 7380 / 1709 -> 1721 |
| qd_pandemic_06 (on the brink) | 22 -> 22 | 23 -> 23 | 4 -> 4 | 7768 -> 7768 / 1888 -> 1888 |
| qd_carcassonne_06 (exp. 3) | 15 -> 15 | 0 -> **15** (find_named fix) | 7 -> 7 | 5655 -> 5655 / 1809 -> 1809 |
| qd_wingspan_06 (european) | 12 -> 12 | 12 -> 12 | 3 -> 3 | 6896 -> 6896 / 1788 -> 1788 |

All other questions: context identical before and after (diff of `model_chunk_ids`: only qd_dominion_06 at cap 6000 differs, one base chunk
`dominion:structural:15` replaced by `dominion-intrigue:structural:2`, +12 tokens). Largest request at cap 16000: prompt estimate 11 790 + completion 4 000 + 80 = 15 870 <= 16 000;
at cap 6000: 4 312 + 1 600 + 80 = 5 992 <= 6 000; both unchanged. Per-question tables (all 36 questions): `summary_<scenario>.md` in the run folders.

Other checks: `scripts/setup_context_check.py` identical with the rule on and off (setup 33/0/3, turn 30/0/6 in both); `scripts/system_routing_check.py`
output identical to the committed `reports/system/routing_check.md` (it classifies only). Gold-fact coverage did not drop in any game or
question in any scenario. RETRIEVAL misses of `system_answer_fact_recall.py` classify by the stored `context_chunk_ids`; the script has no mode that recomputes the context,
so the equivalent is the `noplan` row above: the 3 facts of qd_carcassonne_06 (the only RETRIEVAL misses of the run) are now in the context (0 RETRIEVAL misses
from that question); the remaining not-in-context fact of the noplan run (qd_arknova_05, 2/3) is unrelated to document selection.

## 4. Open issues

- On this dataset the slot rule changes the context only in one case (dominion_06 at cap 6000), and that question still has 0/4 facts there
  (the gold chunk `dominion-intrigue:structural:0` has the top score 3.08 but is not part of the setup-section completion; failure class
  `section_expansion_missed`). The rule is a safety guarantee, not a measured recall gain; the measured recall gain comes from the `find_named` fix.
- The demo harness should store the context of the real `ask()` (with the plan), otherwise the recall script keeps classifying by a different context (not changed here).
- Terms-overview seeds (`general.terms_seeds`) and the setup/turn seeds are not touched by the rule.
- Answer-level effect of the change is not measured (needs LLM calls; answer scores are noisy).

# Test questions (P7)

| file | rows | qtype counts | status |
|---|---|---|---|
| bgg.jsonl | 26 | fact 9, expansion 6, cross_ref 4, unanswerable 4, rule_exception 3 | real player questions from BoardGameGeek, answers drafted from the PDFs |
| agent.jsonl | 50 (40 EN + 10 UK) | fact 13, rule_exception 7, cross_ref 8, expansion 7, unanswerable 5, ukrainian 10 | drafted by annotator agent, independently reviewed (`review_agent.md`), fixes applied (see `agent_notes.md`, "H4 applied"); author = llm_verified, not yet checked by a human |
| control.jsonl | 20 (16 EN + 4 UK) | rule_exception 7, cross_ref 5, expansion 5, fact 3 (structural type also for the UK rows, no qtype ukrainian) | multi-fragment control set for the P9 graph test (17 need >=2 places, 3 simple fact controls); written without looking at any retrieval results, see `control_notes.md`; author = llm_draft, not reviewed |

Format: `Question` from `src/ragrules/schemas.py`. Evidence = document_id + 1-based page + exact quote from the PDF text layer (PyMuPDF `get_text`).
Validate with `python -m ragrules.eval.evidence_check annotations/questions/<file>.jsonl`.

## Corpus scope rule

Each question has `scope` (docs/DECISIONS.md #12): document_ids the answer is searched in — base doc + evidence docs; `expansion` = base + add-on; `unanswerable` = base + all main-group docs of the game. "Unanswerable" means no answer within `scope`. Retrieval in evaluation is filtered by `scope` (the index may hold the whole corpus). Scope sizes: bgg 1 doc ×14, 2 ×9, 3 ×3; agent 1 ×34, 2 ×13, 3 ×3; control 1 doc ×10, 2 ×10.
Scope-dependent ids (the answer exists in an `addon_test` PDF, so they would become answerable if those PDFs were indexed):
- ag_wingspan_08 (wingspan-automa.pdf)
- ag_catan_08 (catan-5-6-player-extension.pdf)
- ag_dominion_08 (dominion-alchemy.pdf)

Record the scope in the run config so adding addon_test PDFs does not silently change these questions.
There is no Ukrainian pair for unanswerable questions (evidence_check rejects qtype `ukrainian` with empty evidence).

## External set: LudoBench (T7.3) - not used
HF `launch/LudoBench` (MIT) has 241 Carcassonne/Catan rows, but all questions depend on game-state images and have no rulebook page evidence, so no `ludobench.jsonl` was made. Details: `reports/ludobench.md`.

# Quote normalisation for strict matching (P2)
- New `ragrules.textnorm.prenormalize` (NFKC/ligatures, line-break hyphen join incl. unicode/soft hyphens, curly->straight quotes, dash unify, whitespace collapse) is applied to both quote and text in `evidence_check` (raw + legacy + new variants tried).
- `textnorm.normalize`/`words` unchanged, so `parse_coverage.py` (uses only `words`) is unaffected: nothing to recompute.
- Counted by `scripts/quote_norm_report.py` over annotations/questions/*.jsonl, strict contiguous mode: 139 evidence items (agent 96, bgg 43), all documents found.
- Strict pass old = 139, new = 139: 0 quotes rescued (existing quotes were already verified/cleaned; the rules matter for future quotes and chunk text).
- Table: reports/tables/p2_quote_norm.csv. Tests: tests/test_evidence_check.py (7 new tests, 20 pass).

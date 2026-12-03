# Router fall-through smoke (Catan, game 1, real LLM, mode=system, empty LLM cache)

Date 2026-10-10. Router change: a candidate whose rate-limit wait exceeds `max_wait_s` (5 s) is skipped, not waited for;
`prefer_available` puts a free fallback first when the primary used > 70% of its minute TPM.
Raw: `runs/router_fallthrough_smoke.json` (script ran 3 sequential generations, retrieval warmed up before timing).

| generation | time, s | answered by | fallback_used | JSON retry | request tokens (est) | completion |
|---|---|---|---|---|---|---|
| overview uk | 7.3 | openai/gpt-oss-120b | no | no | 3928 | 823 |
| checklist players=3 | 7.4 | gemini-3.5-flash-lite | yes | yes (1 retry) | 3689 | 1940 |
| quiz uk | 5.7 | gemini-3.5-flash-lite | yes | no | 4042 | 1452 |

All three <= 15 s (before the change, the second call waited for the TPM window ~40-60 s). Every request < 6000 tokens
(estimate + max_completion <= 5642). Checklist: the "retry" is the JSON re-ask in `generate_json`, unrelated to the router.

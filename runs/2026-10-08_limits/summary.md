# P4 limits measurement (first run + T4.2b repeat)

Records: 73 (attempt 1: 47, attempt 2: 26). Old attempt-1 records stay in results.jsonl. truncated_frac = share of answers with finish_reason=length (attempt 1 did not store finish_reason: completion_tokens >= max_completion_tokens is used instead).

## Final table: operation -> measured tokens (latest attempt per row)

| operation | model | effort | attempt | max_completion_tokens | n | prompt_mean | prompt_max | completion_mean | completion_max | reasoning_mean | reasoning_max | truncated_frac | latency_mean_s | latency_max_s | plan_estimate |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| doc_type | openai/gpt-oss-120b | low | 1 | 400 | 3 | 890.3 | 1095 | 105.7 | 114 | 38.3 | 46 | 0.0 | 2.66 | 5.97 | 3000 |
| doc_type | openai/gpt-oss-120b | medium | 1 | 400 | 3 | 890.3 | 1095 | 233.7 | 278 | 168.3 | 219 | 0.0 | 1.0 | 1.38 | 3000 |
| block_typing | openai/gpt-oss-120b | low | 1 | 600 | 3 | 539.7 | 614 | 229.7 | 245 | 140.7 | 157 | 0.0 | 0.83 | 0.89 | 3000 |
| block_typing | openai/gpt-oss-120b | medium | 2 | 1200 | 3 | 539.7 | 614 | 789.0 | 856 | 700.7 | 768 | 0.0 | 3.14 | 5.41 | 3000 |
| contextualize | openai/gpt-oss-120b | low | 1 | 300 | 3 | 2870.0 | 3024 | 98.0 | 109 | 28.0 | 33 | 0.0 | 0.74 | 0.84 | 3500 |
| contextualize | openai/gpt-oss-120b | medium | 1 | 300 | 3 | 2870.0 | 3024 | 218.3 | 255 | 149.3 | 177 | 0.0 | 1.29 | 1.89 | 3500 |
| edge_exception | openai/gpt-oss-120b | low | 1 | 300 | 3 | 1384.3 | 1539 | 180.3 | 207 | 115.0 | 146 | 0.0 | 0.77 | 1.03 | 2000 |
| edge_exception | openai/gpt-oss-120b | medium | 1 | 300 | 3 | 1384.3 | 1539 | 259.0 | 300 | 230.7 | 286 | 0.33 | 0.92 | 1.08 | 2000 |
| rag_answer | openai/gpt-oss-120b | low | 1 | 800 | 3 | 1758.0 | 1976 | 491.7 | 619 | 79.7 | 95 | 0.0 | 1.46 | 1.97 | 4000 |
| rag_answer | openai/gpt-oss-120b | medium | 2 | 1600 | 3 | 1758.0 | 1976 | 868.7 | 1186 | 498.7 | 718 | 0.0 | 2.31 | 3.08 | 4000 |
| query_rewrite | openai/gpt-oss-120b | low | 1 | 200 | 3 | 302.7 | 387 | 88.7 | 103 | 55.3 | 66 | 0.0 | 0.54 | 0.67 | 700 |
| query_rewrite | openai/gpt-oss-120b | medium | 1 | 200 | 3 | 302.7 | 387 | 174.7 | 194 | 145.0 | 158 | 0.0 | 0.83 | 0.97 | 700 |
| judge | openai/gpt-oss-120b | low | 1 | 400 | 3 | 428.3 | 503 | 106.3 | 108 | 36.7 | 38 | 0.0 | 0.47 | 0.53 | 2000 |
| judge | openai/gpt-oss-120b | medium | 1 | 400 | 3 | 428.3 | 503 | 155.7 | 165 | 80.0 | 85 | 0.0 | 0.44 | 0.47 | 2000 |

## D. max_completion_tokens sweep (gpt-oss-120b, effort=medium, 3 documents each)

| operation | max_completion_tokens | n | prompt_max | completion_max | reasoning_max | truncated_frac |
|---|---|---|---|---|---|---|
| block_typing | 600 | 3 | 614 | 600 | 598 | 1.0 |
| block_typing | 1200 | 3 | 614 | 856 | 768 | 0.0 |
| rag_answer | 800 | 3 | 1976 | 800 | 791 | 0.67 |
| rag_answer | 1600 | 3 | 1976 | 1186 | 718 | 0.0 |

## A. Request above the Groq TPM limit (estimate ~9000 tokens)

- The request WAS sent: the ledger holds 3 HTTP calls (router retried the 429), statuses [429, 429, 429]. The wrapper hid the status in the first run (error_type=_Exhausted); results.jsonl now carries http_status=429 taken from the ledger (field http_status_source).

- Groq body (first 600 chars, org id redacted): `429: RateLimitError: litellm.RateLimitError: RateLimitError: GroqException - {"error":{"message":"Request too large for model `openai/gpt-oss-120b` in organization `org_X` service tier `on_demand` on tokens per minute (TPM): Limit 8000, Requested 8754, please reduce your message size and try again. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing","type":"tokens","code":"rate_limit_exceeded"}}
`

- FACT: Groq answers HTTP 429 (not 413), code rate_limit_exceeded, message 'Request too large ... on tokens per minute (TPM): Limit 8000, Requested N'. No retry-after header was captured. Retrying cannot help, so the router now stops at once on such a 429 (tests/test_router.py). No direct HTTP call was needed.

- HYPOTHESIS (one probe only, not a fact): N = prompt + max_completion_tokens. Evidence: Requested N=8754 against our own estimate 9019 (est_tokens) with max_completion_tokens=100; the estimate has an error of about +-4%, so the match with 'prompt + max_completion_tokens' is not exact and another counting rule cannot be excluded. The planning below uses it as a conservative assumption ('reserve').

## B. Groq prompt cache (shared prefix >= 1600 tokens, requests back to back, no router waits)

| key | prompt_tokens | cached_tokens | prompt_tokens_details | latency_s | router_waits_s |
|---|---|---|---|---|---|
| cache2/openai/gpt-oss-120b/0 | 1636 | 0 | null | 4.172 | 0 |
| cache2/openai/gpt-oss-120b/1 | 1634 | 1536 | {"audio_tokens": null, "cached_tokens": 1536, "text_tokens": null, "im | 0.422 | 0 |
| cache2/openai/gpt-oss-20b/0 | 1636 | 0 | null | 0.5 | 0 |
| cache2/openai/gpt-oss-20b/1 | 1634 | 0 | null | 0.484 | 0 |
| cache2/openai/gpt-oss-20b/2 | 1632 | 0 | null | 4.078 | 0 |

- PRELIMINARY OBSERVATION, not a property: on gpt-oss-120b a cache hit was seen in the second of 2 calls (n=2: miss, then cached_tokens=1536); on gpt-oss-20b no hit in 3 calls (n=3). The cache lifetime is unknown. Too few calls to conclude that the cache works on 120b only.

- First run: cached_tokens=0 twice; the second call was sent 55 s after the first because the router waited for the TPM window (the ops calls just before were still inside the 60 s window). The field is usage.prompt_tokens_details.cached_tokens; the router reads it correctly (on a miss Groq sends null).

## C. Gemini

- gemini2/new_one (gemini-3.5-flash-lite, effort=None): status=ok, prompt=1583, completion=189, reasoning=0, latency_s=16.953, http_status=None, router_waits_s=0 

- gemini2/old_one (gemini-2.5-flash, effort=None): status=error, prompt=None, completion=None, reasoning=None, latency_s=0.187, http_status=404, router_waits_s=0 404: NotFoundError: litellm.NotFoundError: GeminiException - {   "error": {     "code": 404,     "message": "This model models/gemini-2.5-flash is no longer available to new users. Please update your 

- gemini2/judge/0 (gemini-3.5-flash-lite, effort=None): status=ok, prompt=248, completion=132, reasoning=0, latency_s=11.546, http_status=None, router_waits_s=3.0 

- gemini2/judge/1 (gemini-3.5-flash-lite, effort=None): status=error, prompt=None, completion=None, reasoning=None, latency_s=4.969, http_status=503, router_waits_s=3.0 503: ServiceUnavailableError: litellm.ServiceUnavailableError: GeminiException - {   "error": {     "code": 503,     "message": "This model is currently experiencing high demand. Spikes in demand are 

- gemini2/judge/2 (gemini-3.5-flash-lite, effort=None): status=ok, prompt=206, completion=71, reasoning=0, latency_s=7.656, http_status=None, router_waits_s=1.0 

- gemini2/judge_medium (gemini-3.5-flash-lite, effort=medium): status=ok, prompt=200, completion=249, reasoning=197, latency_s=24.938, http_status=None, router_waits_s=0 

- gemini2/judge_big (gemini-3.8-flash, effort=None): status=ok, prompt=200, completion=196, reasoning=146, latency_s=4.453, http_status=None, router_waits_s=1.0 

- 429 probe gemini2/probe429: status=error, requests=1, ok=0, statuses=None, elapsed_s=4.25, first_error={"at_request": 1, "http_status": 503, "error_type": "_Exhausted", "error": "503: ServiceUnavailableError: litellm.ServiceUnavailableError: GeminiException - {\n  \"error\": {\n    \"code\": 503,\n    \"message\": \"This model is currently experiencing high demand. Spikes in demand are usually tempor

- 429 probe gemini2/probe429b: status=no_429, requests=20, ok=11, statuses=[503, 200, 503, 503, 503, 200, 503, 503, 503, 503, 200, 200, 503, 200, 200, 200, 200, 200, 200, 200], elapsed_s=312.89, first_error=null

- The API/litellm returned no x-ratelimit or retry-after headers. /models lists gemini-3.5-flash-lite, gemini-3.8-flash and gemini-3.5-flash; gemini-2.5-flash and gemini-2.5-flash-lite are listed but return 404 for new users.

## Requests spent

- T4.2b: 45 HTTP calls in the ledger (by status: {200: 27, 404: 1, 503: 17}); oversize probe in the first run: 3 calls.

- RISK: Gemini returned 503 (high demand) in 17 of 45 T4.2b HTTP calls (34 of them were Gemini calls); the free Gemini tier is unreliable and retries cost wall-clock time.

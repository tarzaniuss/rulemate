"""Smoke test of the Cerebras provider through the router (experiment mode, no fallback, ~2 real requests).

  conda run --no-capture-output -n rag python scripts/smoke_cerebras.py

Checks: reasoning_effort low vs high gives different reasoning/completion tokens; est+max_completion <= 6000;
an oversize request (estimate > 6000) raises RequestTooLarge WITHOUT any API call. Prints tokens, latency,
finish_reason, cost estimate; never prints keys. Stops at the first non-429 4xx error.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.llm.router import BudgetExceeded, RequestTooLarge, Router, TransportError, estimate_tokens  # noqa: E402

MODEL = "gpt-oss-120b"
MCT = 1500
QUESTION = ("In the made-up board game 'Zorblax', a player may move a pawn 2 spaces, or 3 spaces if the pawn "
            "starts on a red square. Another rule says a pawn on a blue square may never move more than 1 space. "
            "A pawn starts on a square that is both red and blue (the board is printed with stripes). "
            "How far may it move? Explain your reasoning briefly and say which rule wins and why.")


def main() -> int:
    router = Router(mode="experiment")
    msgs = [{"role": "user", "content": QUESTION}]
    est = estimate_tokens(msgs)
    assert est + MCT <= 6000, (est, MCT)
    print(f"prompt estimate {est} + max_completion {MCT} = {est + MCT} <= 6000")
    out = {}
    for effort in ("low", "high"):
        try:
            r = router.complete(MODEL, msgs, MCT, "smoke_cerebras", temperature=0, reasoning_effort=effort,
                                use_cache=False, allow_fallback=False)
        except TransportError as e:
            print(f"[{effort}] HTTP error status={e.status}: {str(e)[:400]}")
            return 1
        except BudgetExceeded as e:
            print(f"[{effort}] budget stop: {e}")
            return 1
        cost = r.prompt_tokens * 0.35 / 1e6 + r.completion_tokens * 0.75 / 1e6
        out[effort] = r
        print(f"[{effort}] provider={r.provider} prompt={r.prompt_tokens} completion={r.completion_tokens} "
              f"reasoning={r.reasoning_tokens} latency={r.latency_s:.2f}s finish={r.finish_reason} "
              f"cost~${cost:.6f}")
    lo, hi = out["low"], out["high"]
    differs = (lo.reasoning_tokens != hi.reasoning_tokens) or (lo.completion_tokens != hi.completion_tokens)
    print(f"reasoning_effort has effect: {differs} (reasoning low={lo.reasoning_tokens}, high={hi.reasoning_tokens})")

    big = [{"role": "user", "content": "word " * 6500}]
    print(f"oversize estimate {estimate_tokens(big)}")
    try:
        router.complete(MODEL, big, 100, "smoke_cerebras_oversize", use_cache=False, allow_fallback=False)
        print("ERROR: oversize request was not refused")
        return 1
    except RequestTooLarge as e:
        print(f"oversize refused locally (RequestTooLarge): {e}")
    print(f"cumulative spend estimate: ${router._spend_usd('cerebras'):.6f}")
    return 0 if differs else 2


if __name__ == "__main__":
    sys.exit(main())

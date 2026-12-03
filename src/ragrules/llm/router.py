"""Single entry point for all LLM calls: size guard, rate limits, cache, ledger, fallback."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import yaml
from pydantic import BaseModel

DEFAULT_LIMITS = Path(__file__).with_name("limits.yaml")
RETRYABLE = {429, 503}
TIMEOUT_STATUSES = {408, 504}   # no answer in time: system mode goes to the next candidate (a retry would wait as long)


class RequestTooLarge(Exception):
    pass


class SmallerRequestNeeded(Exception):
    """System mode: every candidate that could take the request failed (rate limit / exhausted) and the remaining ones were
    skipped because the request is larger than THEIR per-model cap. The caller may rebuild the request for `cap` (the
    largest cap among the skipped candidates) and call again with `exclude=tried`."""

    def __init__(self, cap: int, tried: list[str], cause: Exception | None):
        super().__init__(f"fallback candidates accept at most {cap} tokens per request (tried: {tried}): {cause}")
        self.cap, self.tried, self.cause = cap, tried, cause


class DailyLimitExceeded(Exception):
    pass


class BudgetExceeded(Exception):
    """Cumulative estimated spend of a provider (cache/spend_<provider>.json) passed `budget_usd_stop`."""


class _Exhausted(Exception):
    pass


class RetriesExhausted(_Exhausted):
    """Experiment mode: the requested model kept answering 429/503; no silent substitution."""


class DeadlineExceeded(RuntimeError):
    """The call's total time budget (`deadline_s`, yaml `deadline_ops`) ran out before any candidate answered."""


class _WaitTooLong(_Exhausted):
    """System mode with fallback: this candidate would have to wait longer than max_wait_s -> try the next one."""

    def __init__(self, model: str, wait: float):
        super().__init__(f"{model}: rate-limit wait {wait:.1f}s > max_wait_s")
        self.wait = wait


class TransportError(Exception):
    def __init__(self, status: int | None, message: str = "", headers: dict | None = None):
        super().__init__(f"{status}: {message}")
        self.status = status
        self.headers = {k.lower(): str(v) for k, v in (headers or {}).items()}


class TransportResult(BaseModel):
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    cached_tokens: int = 0
    headers: dict[str, str] = {}
    http_status: int = 200
    finish_reason: str | None = None
    usage_raw: dict = {}       # provider usage object as returned (for probes; token counts only)


class LLMResponse(BaseModel):
    text: str
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    reasoning_tokens: int = 0
    cached_tokens: int = 0
    latency_s: float
    cached: bool = False
    fallback_from: str | None = None
    finish_reason: str | None = None   # "length" = answer truncated by max_completion_tokens


IMAGE_TOKENS = 1200      # flat estimate of one image part (base64 text must not be tokenised as text)


def has_image(messages: list[dict]) -> bool:
    return any(isinstance(m.get("content"), list) and any(isinstance(p, dict) and p.get("type") == "image_url"
                                                          for p in m["content"]) for m in messages)


def estimate_tokens(messages: list[dict]) -> int:
    """tiktoken o200k_base + 5% margin + small per-message overhead. Content may be a list of parts
    ({"type": "text"} / {"type": "image_url"}): text parts are tokenised, every image counts IMAGE_TOKENS."""
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    n = 0
    for m in messages:
        c = m.get("content", "")
        if isinstance(c, list):
            for part in c:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    n += IMAGE_TOKENS
                elif isinstance(part, dict) and part.get("type") == "text":
                    n += len(enc.encode(str(part.get("text", "")), disallowed_special=()))
                else:
                    n += len(enc.encode(json.dumps(part, ensure_ascii=False), disallowed_special=()))
            n += 4
            continue
        if not isinstance(c, str):
            c = json.dumps(c, ensure_ascii=False)
        n += len(enc.encode(c, disallowed_special=())) + 4
    return int(n * 1.05) + 3


class _Window:
    """Sliding 60 s window of (time, tokens) for rpm/tpm."""

    def __init__(self) -> None:
        self.events: deque[tuple[float, int]] = deque()

    def wait_needed(self, now: float, rpm, tpm, tokens: int) -> float:
        while self.events and now - self.events[0][0] >= 60:
            self.events.popleft()
        wait = 0.0
        if rpm is not None and len(self.events) >= rpm:
            wait = max(wait, self.events[len(self.events) - rpm][0] + 60 - now)
        if tpm is not None:
            total = sum(t for _, t in self.events)
            if total + tokens > tpm:
                run = total
                for ts, t in self.events:
                    run -= t
                    if run + tokens <= tpm:
                        wait = max(wait, ts + 60 - now)
                        break
        return max(wait, 0.0)

    def add(self, now: float, tokens: int) -> None:
        self.events.append((now, tokens))

    def settle(self, t: float, reserved: int, actual: int) -> None:
        """Replace the reservation made at `t` (prompt estimate + max_completion) by the tokens the call really used."""
        for i, (et, tok) in enumerate(self.events):
            if et == t and tok == reserved:
                self.events[i] = (et, actual)
                return

    def used_tokens(self, now: float) -> int:
        while self.events and now - self.events[0][0] >= 60:
            self.events.popleft()
        return sum(t for _, t in self.events)


def _default_transport(provider, model, messages, max_completion_tokens, temperature,
                       reasoning_effort, response_format, api_key, timeout: float | None = None) -> TransportResult:
    import litellm

    kwargs: dict[str, Any] = dict(
        model=f"{provider}/{model}", messages=messages, max_tokens=max_completion_tokens,
        temperature=temperature, api_key=api_key, num_retries=0,
    )
    if reasoning_effort:
        kwargs["reasoning_effort"] = reasoning_effort
    if timeout:
        kwargs["timeout"] = timeout
    if response_format:
        kwargs["response_format"] = response_format
    try:
        r = litellm.completion(**kwargs)
    except Exception as e:  # litellm exceptions carry status_code / response
        headers = {}
        resp = getattr(e, "response", None)
        if resp is not None and getattr(resp, "headers", None):
            headers = dict(resp.headers)
        raise TransportError(getattr(e, "status_code", None),
                             f"{type(e).__name__}: {str(e)[:600]}", headers) from e
    u = getattr(r, "usage", None)
    details = getattr(u, "completion_tokens_details", None)
    pdetails = getattr(u, "prompt_tokens_details", None)
    headers = {}
    hidden = getattr(r, "_hidden_params", {}) or {}
    for k, v in (hidden.get("additional_headers") or {}).items():
        headers[str(k).lower()] = str(v)
    try:
        usage_raw = u.model_dump(mode="json") if u is not None else {}
    except Exception:  # noqa: BLE001
        usage_raw = {}
    return TransportResult(
        finish_reason=getattr(r.choices[0], "finish_reason", None), usage_raw=usage_raw,
        text=r.choices[0].message.content or "",
        prompt_tokens=getattr(u, "prompt_tokens", 0) or 0,
        completion_tokens=getattr(u, "completion_tokens", 0) or 0,
        reasoning_tokens=(getattr(details, "reasoning_tokens", 0) or 0) if details else 0,
        cached_tokens=(getattr(pdetails, "cached_tokens", 0) or 0) if pdetails else 0,
        headers=headers,
    )


class Router:
    def __init__(self, limits_path=DEFAULT_LIMITS, cache_dir="cache", ledger_path="cache/ledger.jsonl",
                 transport: Callable | None = None, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep, mode: str = "system"):
        """mode "system": on 429/503 retry, then fall back to the next model in `fallbacks`.
        mode "experiment": only the requested model; 429/503 are retried on the SAME model with
        exponential pause (2 s .. 60 s, up to `exp_max_attempts` attempts), then an exception is raised.
        transport(provider, model, messages, max_completion_tokens, temperature, reasoning_effort,
        response_format) -> TransportResult; raise TransportError on HTTP errors.
        clock/sleep are injectable for tests."""
        self.cfg = yaml.safe_load(Path(limits_path).read_text(encoding="utf-8"))
        self.max_request_tokens = int(self.cfg.get("max_request_tokens", 6000))
        self.max_retries = int(self.cfg.get("max_retries", 3))
        self.max_wait_s = float(self.cfg.get("max_wait_s", 120))
        # per HTTP call: no answer within this -> timeout (None = no limit, the pilot yaml); `request_timeout_ops` per operation
        t = self.cfg.get("request_timeout_s")
        self.request_timeout_s = float(t) if t is not None else None
        self.request_timeout_ops = {k: float(v) for k, v in (self.cfg.get("request_timeout_ops") or {}).items()}
        # total wall time of one complete() call per operation (all candidates, retries and waits together)
        self.deadline_ops = {k: float(v) for k, v in (self.cfg.get("deadline_ops") or {}).items()}
        if mode not in ("system", "experiment"):
            raise ValueError(f"mode must be 'system' or 'experiment', got {mode!r}")
        self.mode = mode
        self.exp_max_attempts = int(self.cfg.get("exp_max_attempts", 6))
        self.exp_backoff_start_s, self.exp_backoff_max_s = 2.0, 60.0
        self.exp_retry_after_cap_s = 120.0
        self.cache_dir = Path(cache_dir)
        self.ledger_path = Path(ledger_path)
        self.transport = transport
        self.clock, self.sleep = clock, sleep
        self._windows: dict[str, _Window] = {}
        self._provider_of: dict[str, str] = {}
        for prov, pc in self.cfg["providers"].items():
            for m in pc["models"]:
                self._provider_of[m] = prov

    # ---- helpers
    def model_for(self, role: str) -> str:
        """Model assigned to a role in limits.yaml `roles:` (do not mix models inside one experiment)."""
        return self.cfg["roles"][role]

    def _limits(self, model: str) -> dict:
        return self.cfg["providers"][self._provider_of[model]]["models"][model]

    def request_cap(self, model: str) -> int:
        """Max tokens (estimate + max_completion) of one request to `model`. System mode: `max_request_tokens` of the model
        in the yaml, else the global value. Experiment mode: always the global value (equal budgets in experiments)."""
        if self.mode == "experiment":
            return self.max_request_tokens
        return int(self._limits(model).get("max_request_tokens", self.max_request_tokens))

    def _usage_path(self) -> Path:
        return self.cache_dir / f"usage_{datetime.now(timezone.utc).date().isoformat()}.json"

    def _load_usage(self) -> dict:
        p = self._usage_path()
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def _add_usage(self, model: str, tokens: int) -> None:
        u = self._load_usage()
        e = u.setdefault(model, {"requests": 0, "tokens": 0})
        e["requests"] += 1
        e["tokens"] += tokens
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._usage_path().write_text(json.dumps(u), encoding="utf-8")

    # ---- spend (providers with a price in limits.yaml; cumulative over all days, not per day)
    def _spend_path(self, provider: str) -> Path:
        return self.cache_dir / f"spend_{provider}.json"

    def _spend_usd(self, provider: str) -> float:
        p = self._spend_path(provider)
        return float(json.loads(p.read_text(encoding="utf-8")).get("usd", 0.0)) if p.exists() else 0.0

    def _cost_usd(self, model: str, prompt_tokens: int, completion_tokens: int) -> float | None:
        lim = self._limits(model)
        if lim.get("usd_per_m_input") is None or lim.get("usd_per_m_output") is None:
            return None
        return prompt_tokens * lim["usd_per_m_input"] / 1e6 + completion_tokens * lim["usd_per_m_output"] / 1e6

    def _add_spend(self, provider: str, usd: float) -> None:
        p = self._spend_path(provider)
        d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"usd": 0.0, "requests": 0}
        d["usd"] = float(d.get("usd", 0.0)) + usd
        d["requests"] = int(d.get("requests", 0)) + 1
        d["updated"] = datetime.now(timezone.utc).isoformat()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d), encoding="utf-8")

    def _daily_exhausted(self, model: str, need: int) -> bool:
        lim = self._limits(model)
        e = self._load_usage().get(model, {"requests": 0, "tokens": 0})
        if lim.get("rpd") is not None and e["requests"] >= lim["rpd"]:
            return True
        return lim.get("tpd") is not None and e["tokens"] + need > lim["tpd"]

    def daily_remaining_fraction(self, model: str) -> float:
        """Share (0..1) of today's daily budget left for `model`: min over tpd and rpd (limits that are null are
        ignored; no daily limit at all -> 1.0). Same usage file as the daily-limit check."""
        lim = self._limits(model)
        e = self._load_usage().get(model, {"requests": 0, "tokens": 0})
        fr = [1.0]
        if lim.get("tpd"):
            fr.append(max(0.0, 1 - e["tokens"] / lim["tpd"]))
        if lim.get("rpd"):
            fr.append(max(0.0, 1 - e["requests"] / lim["rpd"]))
        return min(fr)

    def _ledger(self, **rec) -> None:
        rec = {"ts": datetime.now(timezone.utc).isoformat(), "mode": self.mode, **rec}
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with self.ledger_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    @staticmethod
    def _rl_headers(headers: dict) -> dict:
        return {k: v for k, v in headers.items() if k.startswith("x-ratelimit") or k == "retry-after"}

    @staticmethod
    def _cache_key(model, messages, mct, temperature, effort, rf) -> str:
        blob = json.dumps([model, messages, mct, temperature, effort, rf], sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def timeout_for(self, operation: str) -> float | None:
        return self.request_timeout_ops.get(operation, self.request_timeout_s)

    def _call(self, provider, model, messages, mct, temperature, effort, rf, timeout: float | None = None) -> TransportResult:
        if not timeout:
            return self._call_now(provider, model, messages, mct, temperature, effort, rf, None)
        # the transport runs in a worker thread: a call that hangs (overloaded provider) is abandoned after `timeout`
        # whatever the transport does; litellm also gets the timeout and closes the connection itself
        box: dict[str, Any] = {}

        def run():
            try:
                box["r"] = self._call_now(provider, model, messages, mct, temperature, effort, rf, timeout)
            except BaseException as e:  # noqa: BLE001
                box["e"] = e
        th = threading.Thread(target=run, name="llm-call", daemon=True)
        th.start()
        th.join(timeout)
        if th.is_alive():
            raise TransportError(408, f"Timeout: no answer in {timeout:g}s")
        if "e" in box:
            raise box["e"]
        return box["r"]

    def _call_now(self, provider, model, messages, mct, temperature, effort, rf, timeout) -> TransportResult:
        if self.transport is not None:
            return self.transport(provider, model, messages, mct, temperature, effort, rf)
        if provider == "ollama":   # local model: no key, no quotas
            from ragrules.llm.ollama_client import transport as ollama_transport

            return ollama_transport(provider, model, messages, mct, temperature, effort, rf)
        from dotenv import load_dotenv

        load_dotenv()
        key = os.environ.get(self.cfg["providers"][provider]["api_key_env"])
        return _default_transport(provider, model, messages, mct, temperature, effort, rf, key, timeout)

    # ---- public
    def complete(self, model: str, messages: list[dict], max_completion_tokens: int, operation: str,
                 temperature: float = 0, reasoning_effort: str | None = None,
                 response_format: dict | None = None, use_cache: bool = True,
                 allow_oversize: bool = False, allow_fallback: bool | None = None,
                 use_model_params: bool = False, max_wait_s: float | None = None,
                 prefer_available: bool | None = None, exclude: tuple[str, ...] | list[str] = (),
                 timeout_s: float | None = None, deadline_s: float | None = None) -> LLMResponse:
        """allow_oversize bypasses the 6000-token guard; ONLY for the explicit P4 oversize probe.
        allow_fallback: None -> False in experiment mode, True in system mode.
        use_model_params: per-candidate parameters from limits.yaml `models.<id>.params`
        ({reasoning_effort, max_completion_tokens, temperature}); a fallback model gets ITS OWN params
        (missing keys fall back to the arguments of this call). Default False = pilot behaviour.
        max_wait_s: per-call override of the rate-limit wait threshold (background jobs may wait for the per-minute
        window); None = the yaml value. prefer_available=False pins the requested model first (no reordering).
        timeout_s: per HTTP call (None = yaml `request_timeout_ops[operation]` / `request_timeout_s`); a call without an
        answer in time is a 408, and system mode goes to the next candidate.
        deadline_s: total wall time of this call over all candidates (None = yaml `deadline_ops[operation]`, else none);
        when it runs out DeadlineExceeded is raised (callers fall back to their no-LLM behaviour)."""
        max_wait = self.max_wait_s if max_wait_s is None else float(max_wait_s)
        timeout = self.timeout_for(operation) if timeout_s is None else float(timeout_s)
        budget = self.deadline_ops.get(operation) if deadline_s is None else float(deadline_s)
        end = None if budget is None else self.clock() + budget
        if allow_fallback is None:
            allow_fallback = self.mode == "system"
        if model not in self._provider_of:
            raise ValueError(f"unknown model {model!r}; add it to limits.yaml")
        est = estimate_tokens(messages)
        chain = [model] + (list(self.cfg.get("fallbacks", {}).get(model, [])) if allow_fallback else [])
        chain = [c for c in chain if c in self._provider_of]

        def _eff(cand):   # (max_completion_tokens, temperature, reasoning_effort) for one candidate
            if not use_model_params:
                return max_completion_tokens, temperature, reasoning_effort
            p = self._limits(cand).get("params") or {}
            mct = int(p.get("max_completion_tokens", max_completion_tokens))
            if "max_completion_tokens_max" in p and max_completion_tokens > mct:   # caller asks for more: allowed up to the max
                mct = min(max_completion_tokens, int(p["max_completion_tokens_max"]))
            return mct, p.get("temperature", temperature), p.get("reasoning_effort", reasoning_effort)

        if exclude:
            chain = [c for c in chain if c not in set(exclude)]
        if has_image(messages):     # image parts go only to models that can read them (limits `vision:` key, default: gemini*)
            chain = [c for c in chain if self._limits(c).get("vision", c.startswith("gemini"))]
        too_big = [] if allow_oversize else [c for c in chain if est + _eff(c)[0] > self.request_cap(c)]
        chain = [c for c in chain if c not in too_big]
        if not chain:
            if too_big:
                c = max(too_big, key=self.request_cap)
                raise RequestTooLarge(f"estimated {est} + max_completion {_eff(c)[0]} > {self.request_cap(c)}")
            raise DailyLimitExceeded(f"no model available for {model}")
        cap_skipped = max((self.request_cap(c) for c in too_big), default=0)
        k_mct, k_temp, k_eff = _eff(model)
        key = self._cache_key(model, messages, k_mct, k_temp, k_eff, response_format)
        cpath = self.cache_dir / "llm" / f"{key}.json"
        if use_cache and model in chain and cpath.exists():
            d = json.loads(cpath.read_text(encoding="utf-8"))
            self._ledger(provider=d["provider"], model=d["model"], operation=operation,
                         prompt_tokens=d["prompt_tokens"], completion_tokens=d["completion_tokens"],
                         reasoning_tokens=d["reasoning_tokens"], cached_tokens=d["cached_tokens"],
                         latency_s=0.0, http_status=None, from_cache=True, fallback_from=d.get("fallback_from"),
                         **({"cost_usd": 0.0} if self._limits(d["model"]).get("usd_per_m_input") is not None else {}))
            d["cached"] = True
            d["latency_s"] = 0.0
            return LLMResponse(**d)

        if allow_fallback and len(chain) > 1 and prefer_available is not False and self._prefers_available(model):
            chain = self._reorder_available(chain, {c: est + _eff(c)[0] for c in chain})
        # system mode + fallback: a candidate that must wait > max_wait_s is skipped, not waited for
        skip_long = self.mode == "system" and allow_fallback and len(chain) > 1
        last_exc: Exception | None = None
        waits: list[float] = []
        tried: list[str] = []
        for cand in chain:
            tried.append(cand)
            fb_from = model if cand != model else None
            c_mct, c_temp, c_eff = _eff(cand)
            try:
                resp = self._try_model(cand, messages, c_mct, c_temp, c_eff, response_format, operation,
                                       est + c_mct, fb_from, allow_fallback, skip_long_wait=skip_long, max_wait=max_wait,
                                       timeout=timeout, end=end)
            except _WaitTooLong as e:
                waits.append(e.wait)
                last_exc = e
                continue
            except (DailyLimitExceeded, _Exhausted) as e:
                last_exc = e
                continue
            if use_cache:
                cpath.parent.mkdir(parents=True, exist_ok=True)
                cpath.write_text(resp.model_dump_json(), encoding="utf-8")
            return resp
        if end is not None and self.clock() >= end:
            raise DeadlineExceeded(f"{operation}: no answer within {budget:g}s (tried {', '.join(tried)})") from last_exc
        if waits and len(waits) == len(chain):
            if cap_skipped:        # a smaller request may go through a candidate that was skipped for size
                raise SmallerRequestNeeded(cap_skipped, tried, last_exc)
            # every candidate is rate-limited: wait the shortest (at most max_wait_s), then report exhaustion
            self.sleep(min(min(waits), max_wait))
            raise _Exhausted(f"all models rate-limited (shortest wait {min(waits):.0f}s): limits exhausted")
        if cap_skipped:
            raise SmallerRequestNeeded(cap_skipped, tried, last_exc)
        raise last_exc or DailyLimitExceeded(f"no model available for {model}")

    def _prefers_available(self, model: str) -> bool:
        """limits yaml: `prefer_available: true` + `prefer_available_roles: [content, service]` (default off)."""
        if not self.cfg.get("prefer_available", False):
            return False
        roles = self.cfg.get("prefer_available_roles") or []
        return any(self.cfg["roles"].get(r) == model for r in roles)

    def _reorder_available(self, chain: list[str], need: dict[str, int]) -> list[str]:
        """If the first candidate used > 70% of its minute TPM, put the first free candidate in front."""
        now = self.clock()
        first = chain[0]
        tpm = self._limits(first).get("tpm")
        win = self._windows.get(first)
        if tpm is None or win is None or win.used_tokens(now) <= 0.7 * tpm:
            return chain
        for c in chain[1:]:
            lim = self._limits(c)
            w = self._windows.setdefault(c, _Window()).wait_needed(now, lim.get("rpm"), lim.get("tpm"), need[c])
            if w <= 0 and not self._daily_exhausted(c, need[c]):
                return [c] + [x for x in chain if x != c]
        return chain

    def _try_model(self, model, messages, mct, temperature, effort, rf, operation, need, fb_from,
                   allow_fallback=True, skip_long_wait=False, max_wait=None, timeout=None, end=None):
        max_wait = self.max_wait_s if max_wait is None else max_wait

        def left() -> float | None:          # seconds of the call's deadline still left
            return None if end is None else end - self.clock()
        provider = self._provider_of[model]
        lim = self._limits(model)
        win = self._windows.setdefault(model, _Window())
        if self._daily_exhausted(model, need):
            self._ledger(provider=provider, model=model, operation=operation, http_status=None,
                         from_cache=False, fallback_from=fb_from, error="daily limit exhausted")
            raise DailyLimitExceeded(f"{model}: daily limit exhausted")
        strict = not allow_fallback
        n_attempts = self.exp_max_attempts if strict else self.max_retries + 1
        stop_usd = self.cfg["providers"][provider].get("budget_usd_stop")
        for attempt in range(n_attempts):
            if stop_usd is not None and self._spend_usd(provider) > stop_usd:
                spent = self._spend_usd(provider)
                self._ledger(provider=provider, model=model, operation=operation, http_status=None,
                             from_cache=False, fallback_from=fb_from,
                             error=f"budget stop: estimated spend {spent:.4f} > {stop_usd} USD")
                raise BudgetExceeded(f"{provider}: estimated spend {spent:.4f} USD > stop {stop_usd} USD")
            rest = left()
            if rest is not None and rest <= 0:
                self._ledger(provider=provider, model=model, operation=operation, http_status=None,
                             from_cache=False, fallback_from=fb_from, error="deadline exceeded: skipped")
                raise _Exhausted(f"{model}: deadline exceeded")
            w = win.wait_needed(self.clock(), lim.get("rpm"), lim.get("tpm"), need)
            if rest is not None and w >= rest:
                self._ledger(provider=provider, model=model, operation=operation, http_status=None,
                             from_cache=False, fallback_from=fb_from,
                             error=f"rate-limit wait {w:.1f}s > deadline left {rest:.1f}s: skipped")
                raise _WaitTooLong(model, w)
            if w > max_wait and skip_long_wait:
                self._ledger(provider=provider, model=model, operation=operation, http_status=None,
                             from_cache=False, fallback_from=fb_from,
                             error=f"rate-limit wait {w:.1f}s > max_wait_s: skipped")
                raise _WaitTooLong(model, w)
            if w > 0:
                self.sleep(w)
            t0 = self.clock()
            win.add(t0, need)
            rest = left()
            t_call = timeout if rest is None else (max(0.5, rest) if timeout is None else max(0.5, min(timeout, rest)))
            try:
                r = self._call(provider, model, messages, mct, temperature, effort, rf, t_call)
            except TransportError as e:
                self._ledger(provider=provider, model=model, operation=operation,
                             latency_s=self.clock() - t0, http_status=e.status, from_cache=False,
                             fallback_from=fb_from, error=str(e), attempt=attempt + 1,
                             **self._rl_headers(e.headers))
                if e.status in TIMEOUT_STATUSES and not strict:
                    raise _Exhausted(f"{model}: HTTP {e.status} (timeout)") from e
                if e.status not in RETRYABLE:
                    raise
                if e.status == 429 and "request too large" in str(e).lower():
                    raise  # Groq answers 429 when one request exceeds the TPM limit: retrying cannot help
                if attempt >= n_attempts - 1:
                    if strict:
                        raise RetriesExhausted(
                            f"{model}: HTTP {e.status} on all {n_attempts} attempts; experiment mode does not "
                            f"substitute another model (retry later or pass allow_fallback=True)") from e
                    raise _Exhausted(f"{model}: retries exhausted") from e
                if strict:
                    delay = min(self.exp_backoff_start_s * 2.0 ** attempt, self.exp_backoff_max_s)
                else:
                    delay = min(2.0 ** attempt, 30.0)
                ra = e.headers.get("retry-after")
                try:
                    if ra is not None:
                        delay = float(ra)
                except ValueError:
                    pass
                if strict:
                    delay = min(delay, self.exp_retry_after_cap_s)
                elif delay > max_wait:
                    raise _Exhausted(f"{model}: retry-after {delay}s too long") from e
                rest = left()
                if rest is not None and delay >= rest:
                    raise _Exhausted(f"{model}: retry in {delay}s > deadline left") from e
                self.sleep(delay)
                continue
            except Exception as e:
                self._ledger(provider=provider, model=model, operation=operation,
                             latency_s=self.clock() - t0, http_status=None, from_cache=False,
                             fallback_from=fb_from, error=f"{type(e).__name__}: {e}", attempt=attempt + 1)
                raise
            latency = self.clock() - t0
            used = r.prompt_tokens + r.completion_tokens
            if used > 0:             # the minute window counts what the call really used, not the reservation
                win.settle(t0, need, used)
            self._add_usage(model, used)
            cost = self._cost_usd(model, r.prompt_tokens, r.completion_tokens)
            extra = {}
            if cost is not None:
                self._add_spend(provider, cost)
                extra["cost_usd"] = round(cost, 6)
            self._ledger(provider=provider, model=model, operation=operation, **extra,
                         prompt_tokens=r.prompt_tokens, completion_tokens=r.completion_tokens,
                         reasoning_tokens=r.reasoning_tokens, cached_tokens=r.cached_tokens,
                         latency_s=round(latency, 3), http_status=r.http_status, from_cache=False,
                         fallback_from=fb_from, finish_reason=r.finish_reason, attempt=attempt + 1,
                         **self._rl_headers(r.headers))
            return LLMResponse(text=r.text, model=model, provider=provider, prompt_tokens=r.prompt_tokens,
                               completion_tokens=r.completion_tokens, reasoning_tokens=r.reasoning_tokens,
                               cached_tokens=r.cached_tokens, latency_s=latency, cached=False,
                               fallback_from=fb_from, finish_reason=r.finish_reason)
        raise _Exhausted(model)

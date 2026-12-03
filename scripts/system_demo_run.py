"""Before/after evaluation run: quality_demo questions (+ dialogs) through rulesapp.qa.service.ask, like the app.

  python scripts/system_demo_run.py --label after_v7 --plan-only                       # plan + quota check, no LLM
  python scripts/system_demo_run.py --label after_v7 --model openai/gpt-oss-120b --limit 3
  python scripts/system_demo_run.py --label after_v7 --pool gemini-3.5-flash-lite,gemini-3.1-flash-lite,openai/gpt-oss-120b [--dialogs]
  python scripts/system_demo_run.py --label t --fake --limit 3                         # fake LLM, real retrieval; out *_fake

No document is selected (like a user); documents named in the question are auto-included by the app itself.
--model PIN: the answer call uses exactly that model, no fallback (gpt-oss: low reasoning effort, as system_ab_two_stage).
--pool a,b,c: answer call tries the models in order; DailyLimit / rate limit / transport error -> next model; the model
actually used is recorded. Rewrite / term bridge / simplify keep the router's normal `service` role (with its fallbacks).
Without --model/--pool: the app default (role chat with fallbacks).
CACHE: key = (id, question, prompt versions, sha1(ordered context chunk ids+texts from select_context), two_stage) and the
recorded model must be among the requested ones; searched in all runs/*_demo_*/results.jsonl (not *_fake). Questions
whose standalone form needs an LLM (follow-up rewrite, term bridge) are never result-cached.
Out: runs/<date>_demo_<label>/{config.yaml,results.jsonl,summary.md}. Rerun with the same label resumes (done ids skipped).
Conversations created in the app DB are deleted at the end (--keep-db to keep).
FLAGS (experiments/answer_critic.yaml; set in the process only, .env is not touched, both are part of the cache key):
--critic = Settings.ANSWER_CRITIC (critic call on the draft answer); --hrag-all-langs = Settings.HRAG_ALL_LANGS (uk V3 layers for
questions in any language). --chat-reasoning low|medium|high = Settings.CHAT_REASONING (reasoning_effort of the chat answer
call only; part of the cache key; experiments/chat_thinking.yaml); per-row `ledger_calls` = router ledger lines of this question
(operation, model, tokens, reasoning_tokens, latency). --hrag-questions adds annotations/questions/hrag_questions.jsonl; --lang en keeps one language."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend"), str(ROOT / "scripts")]
if "--fake" in sys.argv:
    os.environ["RULESAPP_LLM"] = "fake"
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

import system_demo_common as C  # noqa: E402

TOKENS_PER_ANSWER_DEFAULT = 4500
TOKENS_PER_SERVICE = 800


PINNED: list[str] = []      # answer models of this run (set in main): the context budget depends on the model's request cap


class NoLLM:
    """No LLM calls; only the model/cap lookups of the real system limits (the context budget depends on the cap)."""

    def __init__(self):
        from ragrules.llm.router import Router
        from rulesapp.deps import LIMITS_SYSTEM
        self._r = Router(LIMITS_SYSTEM, "cache", "cache/ledger.jsonl", mode="system")

    def model_for(self, role):
        return PINNED[0] if (role == "chat" and PINNED) else self._r.model_for(role)

    def request_cap(self, model):
        return self._r.request_cap(model)

    def __getattr__(self, name):
        raise RuntimeError("LLM must not be called while preparing the context")


def load_coverage_module():
    """scripts/system_retrieval_coverage.py forces RULESAPP_LLM=fake at import: restore the env afterwards."""
    prev = os.environ.get("RULESAPP_LLM")
    spec = importlib.util.spec_from_file_location("system_retrieval_coverage", ROOT / "scripts" / "system_retrieval_coverage.py")
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    finally:
        if prev is None:
            os.environ.pop("RULESAPP_LLM", None)
        else:
            os.environ["RULESAPP_LLM"] = prev
    return mod


class AnswerRouter:
    """Router view for the answer call (operation app_answer). models=[] -> untouched app behaviour."""

    def __init__(self, router, models: list[str], pool: bool, no_router_cache: bool = False):
        self._r, self.models, self.pool = router, models, pool
        self.no_router_cache = no_router_cache      # --no-cache also bypasses the router's own reply cache (answer calls)
        self.failures: list[str] = []

    def model_for(self, role):
        return self.models[0] if (role == "chat" and self.models) else self._r.model_for(role)

    def request_cap(self, model):
        return self._r.request_cap(model)

    def complete(self, *a, **kw):
        if self.no_router_cache and len(a) >= 4 and a[3] == "app_answer":
            kw["use_cache"] = False
        if self.models and len(a) >= 4 and a[3] == "app_answer":
            return self._answer(a, kw)
        return self._r.complete(*a, **kw)

    def _answer(self, a, kw):
        from ragrules.llm.router import RequestTooLarge
        last = None
        for mdl in self.models:
            k = dict(kw, allow_fallback=False)
            if "gpt-oss" in mdl:    # yaml params (medium effort) would eat the 1600 cap
                k["use_model_params"] = False
                k["reasoning_effort"] = "low"
            try:
                return self._r.complete(mdl, *a[1:], **k)
            except RequestTooLarge:
                raise
            except Exception as e:  # noqa: BLE001  (DailyLimitExceeded, rate limit, transport error, ...)
                if not self.pool:
                    raise
                last = e
                self.failures.append(f"{mdl}: {type(e).__name__}: {str(e)[:120]}")
        raise last or RuntimeError("empty model pool")


# ---------------------------------------------------------------- items
HRAG_QUESTIONS = ROOT / "annotations" / "questions" / "hrag_questions.jsonl"


def build_items(a) -> list[dict]:
    from rulesapp.seed import slugify
    items: list[dict] = []
    if not a.only_dialogs:
        for q in C.load_jsonl(C.QUESTIONS):
            items.append({**q, "kind": "question", "dialog": None, "turn": 0})
        if getattr(a, "hrag_questions", False):
            for q in C.load_jsonl(HRAG_QUESTIONS):
                items.append({**q, "kind": "question", "dialog": None, "turn": 0, "key_facts": q.get("key_facts") or [],
                              "scope": [], "pdf_has_answer": None})
    if getattr(a, "lang", None):
        items = [x for x in items if x.get("language") == a.lang]
    if a.dialogs or a.only_dialogs:
        for d in C.load_jsonl(C.DIALOGS):
            for i, t in enumerate(d["turns"]):
                items.append({"id": f"{d['id']}_t{i + 1}", "game": d["game"], "text": t["text"], "language": d.get("language"),
                              "key_facts": t.get("key_facts") or [], "pdf_has_answer": t.get("pdf_has_answer"),
                              "qtype": t.get("followup_type"), "answer_type": None, "scope": d.get("scope", []),
                              "kind": "dialog", "dialog": d["id"], "turn": i, "dataset_standalone": t.get("standalone")})
    if a.ids:
        want = {x.strip() for x in a.ids.split(",") if x.strip()}
        items = [x for x in items if x["id"] in want or x.get("dialog") in want]
    if a.games:
        gs = {slugify(x) for x in a.games.split(",")}
        items = [x for x in items if slugify(x["game"]) in gs]
    if a.limit:
        if a.only_dialogs or not a.dialogs:
            items = items[: a.limit]
        else:       # --dialogs with --limit: first N questions + whole first N dialogs
            qs = [x for x in items if x["kind"] == "question"][: a.limit]
            dl = list(dict.fromkeys(x["dialog"] for x in items if x["kind"] == "dialog"))[: a.limit]
            items = qs + [x for x in items if x["kind"] == "dialog" and x["dialog"] in dl]
    return items


# ---------------------------------------------------------------- cache
def ctx_sha(chunks) -> str:
    h = hashlib.sha1()
    for c in chunks:
        h.update(f"{c.id}\x00{c.text}\x01".encode("utf-8"))
    return h.hexdigest()


def key_of(item: dict, versions: str, sha: str, two_stage: bool) -> dict:
    return {"id": item["id"], "question": item["text"], "prompt_versions": versions, "ctx_sha1": sha, "two_stage": two_stage}


def key_sha(k: dict) -> str:
    return hashlib.sha1(json.dumps(k, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def load_cache(exclude: Path) -> dict[str, list[dict]]:
    idx: dict[str, list[dict]] = {}
    for d in sorted(C.RUNS.glob("*_demo_*")):
        if not d.is_dir() or d.name.endswith("_fake") or d.resolve() == exclude.resolve():
            continue
        for r in C.load_jsonl(d / "results.jsonl"):
            if r.get("cache_sha") and not r.get("error") and not r.get("parse_failed"):
                idx.setdefault(r["cache_sha"], []).append({**r, "_src": d.name})
    return idx


# ---------------------------------------------------------------- plan / quota
def mean_tokens() -> int:
    ab = C.RUNS / "2026-10-18_two_stage_ab" / "results.jsonl"
    ts = [r["tokens"]["prompt"] + r["tokens"]["completion"] for r in C.load_jsonl(ab)
          if r.get("variant") == "off" and r.get("tokens")]
    return int(sum(ts) / len(ts)) + 100 if ts else TOKENS_PER_ANSWER_DEFAULT


def quota_plan(router, models: list[str], n_answer: int, n_service: int, tok_answer: int) -> tuple[list[str], bool]:
    """Greedy allocation of the planned requests over the models against today's remaining daily quota."""
    usage = router._load_usage()

    def remaining(m):
        lim = router._limits(m)
        u = usage.get(m, {"requests": 0, "tokens": 0})
        rr = None if lim.get("rpd") is None else max(0, lim["rpd"] - u["requests"])
        rt = None if lim.get("tpd") is None else max(0, lim["tpd"] - u["tokens"])
        return rr, rt, lim

    rem = {}
    for m in dict.fromkeys(models + [router.model_for("service")]):
        rr, rt, lim = remaining(m)
        rem[m] = [rr, rt]
    lines, ok = [], True

    def take(m, n, tok) -> int:
        rr, rt = rem[m]
        cap = n
        if rr is not None:
            cap = min(cap, rr)
        if rt is not None:
            cap = min(cap, rt // tok)
        rem[m][0] = None if rr is None else rr - cap
        rem[m][1] = None if rt is None else rt - cap * tok
        return cap

    svc = router.model_for("service")
    got = take(svc, n_service, TOKENS_PER_SERVICE)
    if got < n_service:
        ok = False
    lines.append(f"  service calls (rewrite/term bridge/simplify) on {svc}: need {n_service}, can {got}")
    left = n_answer
    for m in models:
        got = take(m, left, tok_answer)
        lines.append(f"  answers on {m}: take {got} (remaining before: rpd={remaining(m)[0]}, tpd={remaining(m)[1]})")
        left -= got
        if left <= 0:
            break
    if left > 0:
        ok = False
        lines.append(f"  NOT COVERED: {left} answer request(s)")
    return lines, ok


# ---------------------------------------------------------------- run
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", required=True)
    ap.add_argument("--model", default=None, help="pin the answer model, no fallback")
    ap.add_argument("--pool", default=None, help="comma list; try in order")
    ap.add_argument("--ids", default=None, help="comma list of question ids or dialog ids")
    ap.add_argument("--games", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--dialogs", action="store_true", help="also run annotations/followups/quality_demo_dialogs.jsonl")
    ap.add_argument("--only-dialogs", action="store_true")
    ap.add_argument("--two-stage", action="store_true", help="enable the simplify stage (default off)")
    ap.add_argument("--no-coverage", action="store_true", help="switch the coverage step (hidden inventory + repair) off")
    ap.add_argument("--use-scope", action="store_true", help="select the documents of the dataset `scope` (default: none)")
    ap.add_argument("--critic", action="store_true", help="Settings.ANSWER_CRITIC on for this run (variant B)")
    ap.add_argument("--hrag-all-langs", action="store_true", help="Settings.HRAG_ALL_LANGS on for this run (variant C)")
    ap.add_argument("--chat-reasoning", default=None, choices=["low", "medium", "high"], help="Settings.CHAT_REASONING for this run")
    ap.add_argument("--hrag-questions", action="store_true", help="also run annotations/questions/hrag_questions.jsonl")
    ap.add_argument("--lang", default=None, help="keep only questions of this language code (e.g. en)")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="with --no-cache: also bypass the router's reply cache on answer calls (independent generations)")
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--force", action="store_true", help="run even if the quota plan does not fit")
    ap.add_argument("--keep-db", action="store_true")
    ap.add_argument("--fake", action="store_true", help="fake LLM (RULESAPP_LLM=fake); out dir gets suffix _fake")
    a = ap.parse_args(argv)
    if a.model and a.pool:
        ap.error("use either --model or --pool")
    models = [a.model] if a.model else ([m.strip() for m in a.pool.split(",") if m.strip()] if a.pool else [])
    cov_flag = False if a.no_coverage else None          # None -> generation.COVERAGE_PASS
    os.environ["ANSWER_CRITIC"] = "true" if a.critic else "false"        # process-only flags (env beats .env)
    os.environ["HRAG_ALL_LANGS"] = "true" if a.hrag_all_langs else "false"
    os.environ["CHAT_REASONING"] = a.chat_reasoning or ""
    from rulesapp.config import get_settings
    get_settings.cache_clear()
    assert get_settings().ANSWER_CRITIC == a.critic and get_settings().HRAG_ALL_LANGS == a.hrag_all_langs
    assert (get_settings().CHAT_REASONING or None) == a.chat_reasoning
    flag_ver = ("+critic2" if a.critic else "") + ("+hrag-all-langs" if a.hrag_all_langs else "") + (f"+think-{a.chat_reasoning}" if a.chat_reasoning else "")
    out = C.RUNS / f"{dt.date.today().isoformat()}_demo_{a.label}{'_fake' if a.fake else ''}"

    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from ragrules.corpus.inspect import detect_language
    from ragrules.llm.router import Router, estimate_tokens
    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.db import get_engine
    from rulesapp.deps import LIMITS_SYSTEM, make_router
    from rulesapp.ingest import indexer
    from rulesapp import budget as caps
    from rulesapp.qa import generation, general, ordering, retrieval, service, simplify
    from rulesapp.qa import terms as terms_mod
    from rulesapp.qa import quote_translation as qt
    from rulesapp.seed import slugify

    router = make_router()
    for mdl in models:
        if mdl not in router._provider_of:
            ap.error(f"unknown model {mdl!r} (not in limits_system.yaml)")
    PINNED[:] = models
    ar = AnswerRouter(router, models, pool=bool(a.pool), no_router_cache=bool(a.fresh))
    db = Session(get_engine())
    games = {g.slug: g for g in db.query(m.Game)}
    embed, rerank = indexer.get_encoder(), retrieval.default_rerank()
    cov = load_coverage_module()

    items = build_items(a)
    done = {r["id"]: r for r in C.load_jsonl(out / "results.jsonl") if not r.get("error")}
    skipped = [x["id"] for x in items if slugify(x["game"]) not in games]
    items = [x for x in items if slugify(x["game"]) in games]
    cache = {} if a.no_cache else load_cache(out)
    allowed = set(models)

    # ---- plan (no LLM): context key, cache hit?
    plan: dict[str, dict] = {}
    for x in items:
        if x["id"] in done:
            continue
        g = games[slugify(x["game"])]
        docs = [d for d in x.get("scope", []) if a.use_scope] if a.use_scope else []
        lang = terms_mod.guess_lang(x["text"], detect_language(x["text"]))
        p = {"game": g, "docs": docs, "lang": lang, "key": None, "sha": None, "hit": None, "svc": 0, "sel": None}
        needs_rw = x["turn"] > 0 and general.needs_rewrite(x["text"])
        if needs_rw:
            p["svc"] += 1
        else:
            sel = service.select_context(db, NoLLM(), g, x["text"], x["text"], docs, lang, embed=embed, rerank=rerank, bridge=False, coverage=cov_flag)
            p["sel"] = sel
            if sel.term_bridge_skipped:
                p["svc"] += 1
            else:
                ver = (generation.TERM_PROMPT_VERSION if sel.is_term else generation.PROMPT_VERSION) + \
                    (f"+{simplify.PROMPT_VERSION}" if a.two_stage else "") +                     ("" if a.no_coverage or not generation.COVERAGE_PASS else generation.COVERAGE_VERSION) + flag_ver
                p["key"] = key_of(x, ver, ctx_sha(sel.res.chunks), a.two_stage)
                p["sha"] = key_sha(p["key"])
                for r in cache.get(p["sha"], []):
                    if not allowed or r.get("model") in allowed:
                        p["hit"] = r
                        break
        if a.two_stage:
            p["svc"] += 1
        plan[x["id"]] = p
    todo = [x for x in items if x["id"] in plan and plan[x["id"]]["hit"] is None]
    n_cached = sum(1 for p in plan.values() if p["hit"] is not None)
    n_svc = sum(plan[x["id"]]["svc"] for x in todo)
    tok = mean_tokens()
    print(f"plan: {len(items)} items, {len(done)} already in {out.name}, {n_cached} from cache, {len(todo)} LLM answer request(s) "
          f"(+{n_svc} service), skipped (game not in library): {len(skipped)}")
    qmodels = models or [router.model_for("chat")]
    lines, ok = quota_plan(router, qmodels, len(todo), n_svc, tok)
    print(f"quota (today UTC; ~{tok} tokens per answer request"
          f"{'' if models else '; default chat model, fallbacks not counted'}):\n" + "\n".join(lines))
    if a.critic:                  # one critic call per answer on the `content` model (own quota)
        cm = router.model_for("content")
        lim, u = router._limits(cm), router._load_usage().get(cm, {"requests": 0})
        left = None if lim.get("rpd") is None else max(0, lim["rpd"] - u["requests"])
        print(f"critic calls on {cm}: need <= {len(todo)}, remaining rpd today: {left}")
        if left is not None and left < len(todo):
            ok = False
    if not ok and not a.force:
        if a.fake or a.plan_only:
            print("(plan does not fit today's quota; ignored in --fake / --plan-only)")
        else:
            print("STOP: the plan does not fit the remaining daily quota. Use --force to run anyway, or --limit / --pool.")
            return 2
    if a.plan_only:
        return 0

    # ---- run
    out.mkdir(parents=True, exist_ok=True)
    state = out / "results.jsonl"
    rows = list(done.values())
    errors: list[dict] = []
    convs: dict[str, dict] = {}         # dialog id -> {"conv": id|None, "in_db": n, "hist": [(q, a)]}
    created_convs: list[int] = []
    consec_limit = 0
    settings_dump = S.AskRequest(question="?").settings.model_dump()

    def inject(g, st, upto):
        for q, ans, lang in st["hist"][st["in_db"]:upto]:
            if st["conv"] is None:
                st["conv"] = service._conversation(db, g.id, None, "").id
                created_convs.append(st["conv"])
            db.add(m.Message(conversation_id=st["conv"], role=m.MessageRole.user, text=q, lang=lang))
            db.add(m.Message(conversation_id=st["conv"], role=m.MessageRole.assistant, text=ans, lang=lang))
        db.commit()
        st["in_db"] = max(st["in_db"], upto)

    def coverage(x, g, docs, lang, understood):
        standalone = understood or x["text"]
        sel = service.select_context(db, NoLLM(), g, x["text"], standalone, docs, lang, embed=embed, rerank=rerank, bridge=False, coverage=cov_flag)
        chunks = sel.res.chunks
        used = []
        if chunks:
            _, used = generation.build_messages(standalone, chunks, lang, settings_dump,
                                                mode="term" if sel.is_term else ("general" if sel.is_general else None),
                                                known_terms=sel.memory, doc_rank=ordering.document_ranks(db, g.id),
                                                sequence=sel.is_seq_q, coverage=cov_flag,
                                                cap=caps.model_cap(NoLLM(), (models or [None])[0]))
        shown = {c.id for c in used}
        facts = [cov.analyse_fact(db, f, sel, shown, sel.res.scope, rerank, standalone) for f in x.get("key_facts") or []]
        return used, sel, {"n_facts": len(facts), "n_in_retrieved": sum(f["in_retrieved"] for f in facts),
                           "n_in_model": sum(f["in_model_context"] for f in facts),
                           "facts": [{k: f.get(k) for k in ("fact", "document_id", "page", "in_retrieved", "in_model_context", "reason")}
                                     for f in facts]}

    for x in items:
        if x["id"] in done or x["id"] not in plan:
            continue
        p = plan[x["id"]]
        g, docs, lang = p["game"], p["docs"], p["lang"]
        st = convs.setdefault(x["dialog"], {"conv": None, "in_db": 0, "hist": []}) if x["dialog"] else None
        t0 = time.perf_counter()
        try:
            if p["hit"] is not None:
                rec = {k: v for k, v in p["hit"].items() if k not in ("_src",)}
                rec.update(id=x["id"], cached=True, cache_source=p["hit"]["_src"], label=a.label)
            else:
                if st is not None:
                    inject(g, st, x["turn"])
                req = S.AskRequest(question=x["text"], document_ids=docs, conversation_id=st["conv"] if st else None)
                led = ROOT / "cache" / "ledger.jsonl"
                n_led = len(led.read_text(encoding="utf-8").splitlines()) if led.exists() else 0
                r = service.ask(db, ar, g.id, req, two_stage=a.two_stage, coverage=cov_flag)
                if st is not None:
                    st["conv"] = r.conversation_id
                    if r.conversation_id not in created_convs:
                        created_convs.append(r.conversation_id)
                    st["in_db"] = x["turn"] + 1
                led_rows = [json.loads(z) for z in led.read_text(encoding="utf-8").splitlines()[n_led:]] if led.exists() else []
                led_calls = [{k: z.get(k) for k in ("operation", "model", "prompt_tokens", "completion_tokens", "reasoning_tokens",
                                                    "latency_s", "finish_reason", "from_cache")} for z in led_rows]
                mj = db.get(m.Message, r.message_id).answer_json or {}
                used, sel, cv = coverage(x, g, docs, lang, r.understood_as)
                src = [c.quote for c in r.citations] + [c.quote_translation for c in r.citations if c.quote_translation]
                ctx_nums = sorted(qt.numbers(" ".join(c.text for c in used), True))
                rec = {
                    "id": x["id"], "label": a.label, "game": x["game"], "language": x.get("language"), "question": x["text"],
                    "kind": x["kind"], "dialog": x["dialog"], "turn": x["turn"], "qtype": x.get("qtype"),
                    "answer_type": x.get("answer_type"), "pdf_has_answer": x.get("pdf_has_answer"),
                    "key_facts": x.get("key_facts"), "understood_as": r.understood_as,
                    "answer": r.answer, "refusal": r.refusal, "parse_failed": bool(mj.get("parse_failed")),
                    "simplified": r.simplified, "prompt_version": mj.get("prompt_version"),
                    "critic": mj.get("critic"), "hrag": mj.get("hrag"), "plan": mj.get("plan"), "flags": {"critic": a.critic, "hrag_all_langs": a.hrag_all_langs},
                    "coverage_step": mj.get("coverage"), "lang_check": mj.get("lang_check"), "foreign": mj.get("foreign"), "truncation": mj.get("truncation"), "lang": lang, "inventory": mj.get("inventory"),
                    "citations": [c.model_dump() for c in r.citations],
                    "citation_spans": [s.model_dump() for s in r.citation_spans],
                    "continues": r.continues.model_dump() if r.continues else None,
                    "auto_documents": [d.model_dump() for d in r.auto_documents],
                    "mode": r.mode, "model": r.model, "provider": r.provider, "fallback_used": r.fallback_used,
                    "tokens": r.tokens.model_dump(), "latency_s": r.latency_s, "timings": r.timings.model_dump(),
                    "context_chunk_ids": [c.id for c in used], "retrieved_chunk_ids": [c.id for c in sel.res.chunks],
                    "context_numbers": ctx_nums, "coverage": cv,
                    "numbers_not_in_sources": [] if r.refusal else C.numbers_not_in_sources(
                        r.answer, src + [x["text"]], set(ctx_nums)),
                    "ledger_calls": led_calls, "chat_reasoning": a.chat_reasoning,
                    "cache_key": p["key"], "cache_sha": p["sha"], "cached": False, "two_stage": a.two_stage,
                    "answer_model_requested": models or None, "pool_failures": list(ar.failures)}
                ar.failures.clear()
            consec_limit = 0
        except Exception as e:  # noqa: BLE001  (recorded, not "done": a rerun retries it)
            err = {"id": x["id"], "error": f"{type(e).__name__}: {str(e)[:300]}"}
            errors.append(err)
            import traceback; traceback.print_exc()
            print("ERROR", err, flush=True)
            consec_limit = consec_limit + 1 if any(s in type(e).__name__ for s in ("Limit", "Exhausted", "Transport")) else 0
            if consec_limit >= 3:
                print("STOP: 3 limit errors in a row; rerun later (finished answers are kept).")
                break
            continue
        if st is not None:
            st["hist"] = st["hist"][:x["turn"]] + [(x["text"], rec["answer"], lang)]
        with state.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        rows.append(rec)
        c = rec["coverage"] or {}
        print(f"{x['id']} {'CACHED' if rec['cached'] else rec['model']} refusal={rec['refusal']} "
              f"facts_in_ctx={c.get('n_in_model')}/{c.get('n_facts')} {time.perf_counter() - t0:.1f}s", flush=True)

    if created_convs and not a.keep_db:
        db.rollback()
        for cid in created_convs:
            obj = db.get(m.Conversation, cid)
            if obj is not None:
                db.delete(obj)
        db.commit()
    from ragrules.runmeta import write_config
    write_config(out, {"label": a.label, "questions": str(C.QUESTIONS.relative_to(ROOT)),
                       "dialogs": bool(a.dialogs or a.only_dialogs), "model_pin": a.model, "model_pool": models if a.pool else None,
                       "two_stage": a.two_stage, "coverage_step": not a.no_coverage and generation.COVERAGE_PASS, "documents": "dataset scope" if a.use_scope else "none (auto-included by the app)",
                       "prompt_version": generation.PROMPT_VERSION, "fake": a.fake, "limit": a.limit, "ids": a.ids,
                       "games": a.games, "cache": not a.no_cache, "critic": a.critic, "hrag_all_langs": a.hrag_all_langs, "chat_reasoning": a.chat_reasoning, "hrag_questions": a.hrag_questions, "lang": a.lang, "llm_limits": "limits_system.yaml (mode system)"}, seed=0)
    (out / "summary.md").write_text(summarize(rows, skipped, errors, a, models), encoding="utf-8")
    print(f"{len(rows)} rows, {len(errors)} errors -> {out}")
    return 0


def summarize(rows: list[dict], skipped: list[str], errors: list[dict], a, models: list[str]) -> str:
    n = len(rows)
    ver = [c["verified"] for r in rows for c in r["citations"]]
    ref = [r for r in rows if r["refusal"]]
    wrong_ref = [r["id"] for r in ref if r.get("pdf_has_answer")]
    cov_rows = [r for r in rows if (r.get("coverage") or {}).get("n_facts")]
    nf = sum(r["coverage"]["n_facts"] for r in cov_rows)
    ni = sum(r["coverage"]["n_in_model"] for r in cov_rows)
    by_model: dict[str, int] = {}
    for r in rows:
        by_model[r.get("model") or "?"] = by_model.get(r.get("model") or "?", 0) + 1
    L = [f"# Demo run `{a.label}`", "",
         f"- items: {n} (cached: {sum(bool(r.get('cached')) for r in rows)}); skipped (game not in library): {len(skipped)}",
         f"- models used: {', '.join(f'{k} x{v}' for k, v in sorted(by_model.items()))}; requested: {models or 'app default'}",
         f"- refusals: {len(ref)}/{n}; refusal where pdf_has_answer=true: {len(wrong_ref)} ({', '.join(wrong_ref) or '-'})",
         f"- verified citation share: {sum(1 for v in ver if v)}/{len(ver)}",
         f"- coverage step: repair calls {sum((r.get('coverage_step') or {}).get('repair_calls', 0) for r in rows)}, "
         f"repaired {sum(bool((r.get('coverage_step') or {}).get('repaired')) for r in rows)}",
         f"- answers with numbers not in sources: {sum(bool(r.get('numbers_not_in_sources')) for r in rows)}",
         f"- gold facts in the model context: {ni}/{nf}" + (f" ({100 * ni / nf:.0f}%)" if nf else ""),
         f"- mean answer length: {sum(len(r['answer']) for r in rows) / max(n, 1):.0f} chars; "
         f"continues label: {sum(bool(r.get('continues')) for r in rows)}; auto-included docs: {sum(bool(r.get('auto_documents')) for r in rows)}",
         ""]
    if errors:
        L += [f"Errors ({len(errors)}; rerun retries them):", *[f"- {e['id']}: {e['error']}" for e in errors], ""]
    L += ["Compare with: python scripts/system_demo_compare.py RUN_A RUN_B"]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())

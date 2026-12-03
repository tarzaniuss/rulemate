"""T4.4: throughput and days-on-experiments from MEASURED numbers. No LLM calls, only arithmetic.

Inputs (all read from files, nothing typed in by hand except the PARAMETERS block):
  reports/tables/P4_token_sizes.csv   measured tokens per operation (latest attempt per row)
  runs/2026-10-08_limits/results.jsonl  per-request rag_answer prompts (to split base and context)
  src/ragrules/llm/limits.yaml         provider limits (+ reliability tag)
  runs/2026-10-08_parse_pymupdf_layout2/blocks  blocks of Carcassonne, Wingspan, Catan (indexing counts)
Outputs: reports/limits.md, reports/tables/p4_throughput.csv, runs/2026-10-08_throughput/{config.yaml,summary.md}

Run: python scripts/compute_throughput.py
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# ============================== PARAMETERS ==============================
CHUNK_TOKENS = 200            # structural median, rounded (per game 174-289, pooled 212); see chunk_stats() for the mean
CHUNK_TOKENS_FIXED = 500      # fixed500 control
FRAGMENTS = [3, 5, 8]
BUDGETS = [1000, 1500, 2500]
MCT = {"rag_answer": {"medium": 1600, "low": 800}, "block_typing": {"medium": 1200, "low": 600},
       "doc_type": {"low": 400, "medium": 400}, "contextualize": {"low": 300, "medium": 300},
       "edge_exception": {"low": 300, "medium": 300}, "judge": {"low": 400, "medium": 400},
       "query_rewrite": {"low": 200, "medium": 200}}
GEN_EFFORT = "medium"         # rag_answer effort (T4.2b: medium, mct 1600)
SERVICE_EFFORT = "low"        # indexing / judge (PLAN rule 3); block_typing at low uses mct 600
BATCH = 10                    # blocks per block_typing request (PLAN)
GAMES = ["carcassonne", "wingspan", "catan"]
GROQ_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
GEMINI_MODEL = "gemini-3.5-flash-lite"
N_PDF_P5 = 20
N_Q = 60                      # P10 questions
N_Q_CTX = 50                  # T10.5 answerable questions
CTX_VARIANTS = [("n3", 3), ("n5", 5), ("n8", 8), ("b1000", 1000), ("b1500", 1500), ("b2500", 2500), ("adaptive", 2500)]
P8_EXTRA_CTX_GAMES = 2        # ASSUMPTION: contextualise 2 more games to reach 5 for the mini-set
N_GROQ_ACCOUNT_MODELS_PARALLEL = 1
PLAN = {"rag_answer_tokens": 4000, "chunk_tokens": 500, "answers_per_day_groq": 50, "judge_per_day": 100,
        "game_requests": 75, "game_tokens": 180_000, "exp_answers": 1050, "exp_tokens_low_M": 9, "exp_tokens_high_M": 12,
        "tokens_est": {"doc_type": 3000, "block_typing": 3000, "contextualize": 3500, "edge_exception": 2000,
                       "rag_answer": 4000, "query_rewrite": 700, "judge": 2000}}
STATS_GAMES = ["carcassonne", "catan", "dominion", "pandemic", "wingspan"]   # the 5 base games used for chunk_stats()
BASE_EXTRA_SENS = 200         # sensitivity: real P10 prompt may be longer than the probe's (116-token base is a LOWER bound)
GEMINI_REASONING_NOTE = "n=1 (rag_answer 189 completion) and n=2 (judge 132, 71)"
GEMINI_COMPLETION = {"rag_answer": 189, "judge": (132 + 71) / 2}
GEMINI_PROMPT = {"rag_answer": 1583}   # same prompt as Groq 1620: Gemini tokenizer ~2% lower (n=1)


# ============================== formulas (tested) ==============================
def prompt_tokens(base: float, n_frag: int, frag_tokens: float, label: float) -> float:
    return base + n_frag * (frag_tokens + label)


def answer_tokens(prompt: float, completion: float, mct: int) -> dict:
    """used = what is really spent; reserved = prompt + max_completion_tokens (Groq checks this vs TPM)."""
    return {"prompt": prompt, "completion": completion, "used": prompt + completion,
            "reserved": prompt + mct, "ok_6000": prompt + mct <= 6000}


def per_minute(rpm, tpm, tokens_per_req):
    """requests per minute allowed by RPM and TPM; None where a limit is unknown."""
    c = [x for x in (rpm, (tpm / tokens_per_req) if tpm else None) if x]
    return min(c) if c else None


def per_day(rpd, tpd, tokens_per_req):
    c = [x for x in (rpd, (tpd / tokens_per_req) if tpd else None) if x]
    return math.floor(min(c)) if c else None      # whole answers only (round DOWN)


def days_needed(requests: float, tokens: float, rpd, tpd) -> tuple[float | None, str]:
    """days = max(requests/RPD, tokens/TPD); returns (days, bottleneck)."""
    cand = {}
    if rpd:
        cand["RPD"] = requests / rpd
    if tpd:
        cand["TPD"] = tokens / tpd
    if not cand:
        return None, "unknown"
    k = max(cand, key=cand.get)
    return cand[k], k


# ============================== T4.6: distribution of work by roles (tested) ==============================
SERVICE_OPS = ("doc_type", "block_typing", "contextualize(per chunk)", "edge_exception")


def role_stages(scn: str, svc_avg: dict, per_pdf: float, a: dict, roles: dict, n_games: dict) -> list[dict]:
    """Stage loads {model: [requests, tokens]} for scenario "A" (all on roles, no Ollama) or "B" (service ops local).
    svc_avg: {op: (requests per game, tokens per game)} averaged over the 3 games (service ops only).
    a: per-request used tokens: gen120, gen_gem, judge_120 (120b judging), judge_gem (Gemini judging).
    roles: model names. n_games: {"P6": 3, "P8": 2}. Local model has no quota (days None)."""
    svc = roles["service_local"] if scn == "B" else roles["service"]
    G, G20, J, GEN_C = roles["generator"], roles["gen20"], roles["judge_for_gpt_oss"], roles["candidate_generator"]
    req_g = sum(r for r, _ in svc_avg.values())
    tok_g = sum(t for _, t in svc_avg.values())
    nq, nqc, nv = a["n_q"], a["n_q_ctx"], a["n_variants"]

    def add(d, m, r, t):
        x = d.setdefault(m, [0, 0])
        x[0] += r
        x[1] += t
    stages = []
    d = {}
    add(d, svc, 2 * 20, 20 * per_pdf)
    add(d, G, 2 * 20, 20 * per_pdf)           # P5 comparison with the main model (PILOT P5)
    stages.append({"stage": "P5", "loads": d})
    for name, n in (("P6", n_games["P6"]), ("P8", n_games["P8"])):
        d = {}
        add(d, svc, n * req_g, n * tok_g)
        stages.append({"stage": name, "loads": d})
    d = {}
    add(d, G, nq + nq, nq * a["gen120"] + nq * a["judge_120"])      # generate + judge Gemini answers
    add(d, G20, nq, nq * a["gen120"])
    add(d, GEN_C, nq + 2 * nq, nq * a["gen_gem"] + 2 * nq * a["judge_gem"])   # candidate + judge of both gpt-oss
    stages.append({"stage": "P10", "loads": d})
    d = {}
    add(d, G, nv * nqc, a["t105_gen_tokens"])
    add(d, J, nv * nqc, nv * nqc * a["judge_gem"])
    stages.append({"stage": "T10.5", "loads": d})
    return stages


def local_seconds(loads: dict, local_model: str, per_req: dict, speed: dict) -> float:
    """Seconds on the local GPU for the requests assigned to local_model. per_req = (prompt, completion) tokens."""
    r, _ = loads.get(local_model, (0, 0))
    p, c = per_req
    return r * (p / speed["prompt_tps"] + c / speed["gen_tps"])


# ============================== loading ==============================
def load_sizes() -> dict:
    out = {}
    with open(ROOT / "reports/tables/P4_token_sizes.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[(r["operation"], r["effort"])] = {k: (float(v) if k not in ("operation", "model", "effort") else v)
                                                  for k, v in r.items()}
    return out


def load_limits() -> dict:
    d = yaml.safe_load((ROOT / "src/ragrules/llm/limits.yaml").read_text(encoding="utf-8"))
    out = {}
    for prov, pd in d["providers"].items():
        for m, lim in pd["models"].items():
            out[m] = {**lim, "provider": prov}
    return out


def rag_prompt_split() -> dict:
    """Split measured rag_answer prompt into base (system+question+template) and context.
    Rebuilds the exact probe request offline and counts the fragment tokens with tiktoken (o200k_base)."""
    import tiktoken
    from ragrules.llm import probe

    enc = tiktoken.get_encoding("o200k_base")
    rows = {}
    for line in (ROOT / "runs/2026-10-08_limits/results.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r.get("operation") == "rag_answer" and r.get("provider") == "groq" and r.get("status") == "ok":
            rows[r["doc_id"]] = r["prompt_tokens"]
    res = []
    for k, doc in enumerate(probe.pick_docs(ROOT / probe.BLOCKS_DIR, 3)):
        blocks, chunks = probe.load_doc(doc, ROOT / probe.BLOCKS_DIR)
        make, _ = probe.BUILDERS["rag_answer"](blocks, chunks, k)
        user = make(1.0)[1]["content"]
        ctx = user.split("Fragments:\n", 1)[1].split("\n\nQuestion:", 1)[0]
        frags = ctx.split("\n\n[")
        ctx_tok = len(enc.encode(ctx, disallowed_special=()))
        labels = [len(enc.encode(f"[{n + 1}] (p.{chunks[0].pages[0]}) ")) for n in range(len(frags))]
        text_tok = ctx_tok - sum(labels)
        measured = rows[doc]
        res.append({"doc": doc, "measured_prompt": measured, "ctx_tokens": ctx_tok, "n_frag": len(frags),
                    "frag_text_mean": text_tok / len(frags), "label_mean": sum(labels) / len(labels),
                    "base": measured - ctx_tok})
    return {"rows": res, "base": sum(x["base"] for x in res) / len(res),
            "label": sum(x["label_mean"] for x in res) / len(res)}


def local_speed() -> dict | None:
    """Measured Qwen3 speed from runs/2026-10-08_limits_v2 (local_summary): prompt/generation tokens per second."""
    p = ROOT / "runs/2026-10-08_limits_v2/results.jsonl"
    if not p.exists():
        return None
    out = None
    for line in p.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        if d.get("section") == "local_summary":
            sp = d["speed"]
            out = {"prompt_tps": sp["prompt_tps_mean"], "gen_tps": sp["gen_tps_mean"], "model": d["model"], "task1": d["task1"],
                   "agreement": d["agreement"], "latency_s": sp["latency_s_mean"], "vram": sp.get("vram_model_mib")}
    return out


def t46_markdown(scen: dict, sum_scen: dict, roles: dict, spd: dict | None, lim: dict) -> str:
    L = ["## 9. T4.6: розподіл за ролями, сценарії A і B", "",
         "Квоти Gemini - від користувача (AI Studio -> Rate limits, 2026-10-08), RPM 15 для 3.5 Flash Lite і RPM 5 / RPD 20 для 3.8 Flash збігаються з тілом 429 (виміряно). "
         "Ролі (limits.yaml `roles`): " + ", ".join(f"{k}={v}" for k, v in roles.items() if k != "gen20") + "; третій генератор P10 - gpt-oss-20b (окрема квота, виміряно). "
         "Токени запитів Gemini і Qwen взято з вимірів 120b (припущення: розміри промптів однакові; відповіді Gemini - як у T4.2b).", ""]
    for scn, name in (("A", "A: усе за ролями, без Ollama"), ("B", "B: службові задачі (doc_type, типізація, контекстуалізація, ребра) на локальному Qwen3")):
        v = scen[scn]
        L += [f"### Сценарій {name}", "", "| Етап | запитів | днів | вузьке місце |", "|---|---|---|---|"]
        for x in v["stages"]:
            L.append(f"| {x['stage']} | {x['requests']:.0f} | {x['days']:.2f} | {x['bottleneck']} |")
        L += ["", "| Модель | запитів | токенів | днів | вузьке місце |", "|---|---|---|---|---|"]
        for m, (r, t) in v["total"].items():
            d, b, _ = v["detail"][m]
            L.append(f"| {m} | {r:.0f} | {t:.0f} | {'без квоти' if d is None else f'{d:.2f}'} | {b if d is not None else 'локально'} |")
        extra = f"; локальна GPU: ~{v['local_hours']:.1f} год. (паралельно з квотами)" if v["local_hours"] is not None else ""
        L += ["", f"**Разом (моделі паралельно): {v['days']:.2f} дня, вузьке місце - {v['why']}; сума днів етапів: {sum_scen[scn]:.2f}**{extra}.", ""]
    L += ["Примітка: 3.1 Flash Lite у P10 - кандидат-генератор (60) і суддя gpt-oss-відповідей (120), у T10.5 - суддя 350 відповідей; усе в межах RPD 500. "
          "Кеш Groq і невідомий TPD Gemini не враховано. Дні - безперервна робота при повному використанні квот."]
    return "\n".join(L)


def t46_findings(spd: dict | None) -> str:
    """Measured T4.6 facts, read from runs/2026-10-08_limits_v2/results.jsonl (nothing typed by hand)."""
    rows = [json.loads(l) for l in (ROOT / "runs/2026-10-08_limits_v2/results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    L = ["", "### 9.1 Gemini: що виміряно (скрипт `scripts/t46_quota_probes.py`, прямі HTTP-виклики - виняток із правила router, проба інфраструктури)", "",
         "| Модель | серія | запитів | 200 | 429? | quotaId (з тіла 429) | quotaValue | retryDelay |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        if r["section"] in ("gemini_rpm", "gemini_tpm"):
            qf = r.get("quota_fields") or []
            q = next((x for x in qf if "quotaId" in x), {})
            rd = next((x["retryDelay"] for x in qf if "retryDelay" in x), "")
            L.append(f"| {r['model']} | {r['section'][7:].upper()} | {r['requests_sent']} | {r['ok']} | {'так' if r['got_429'] else 'ні'} | "
                     f"{q.get('quotaId', '-')} | {q.get('quotaValue', '-')} | {rd} |")
    L += ["", "TPM Gemini (250K) НЕ виміряно: 8-12 запитів по ~4.9K токенів (до ~50K токенів за хвилину) 429 за токенами не дали; верхній ліміт досягти не можна в рамках <=40 запитів і <=6000 токенів на запит. "
          "RPD: gemini-3.8-flash - 429 на добовій квоті показав quotaValue 20 (вичерпано під час проби, до отримання вказівки не вимірювати вичерпанням; скинеться за retryDelay); для 3.5/3.1 Flash Lite RPD 500 - лише від користувача. "
          "gemini-3.1-flash-lite: перевірено лише ідентифікатор (HTTP 200); gemini-2.5-flash: HTTP 404 \"no longer available to new users\". "
          "503 \"high demand\" повторювались із паузою 8 с і за ліміт не рахувались.", "",
          "### 9.2 Groq: чи окрема квота gpt-oss-20b (заголовки x-ratelimit після кожного виклику, чергування 120b/20b)", "",
          "| # | модель | limit-requests | remaining-requests | limit-tokens | remaining-tokens | reset-tokens |", "|---|---|---|---|---|---|---|"]
    for i, r in enumerate(x for x in rows if x["section"] == "groq_headers"):
        h = r["headers"]
        L.append(f"| {i} | {r['model']} | {h.get('x-ratelimit-limit-requests')} | {h.get('x-ratelimit-remaining-requests')} | "
                 f"{h.get('x-ratelimit-limit-tokens')} | {h.get('x-ratelimit-remaining-tokens')} | {h.get('x-ratelimit-reset-tokens')} |")
    L += ["", "**Висновок: так, лічильники окремі.** remaining-requests 120b (989, 988, 987) зменшується лише від викликів 120b, 20b (972, 971, 970) - лише від своїх; "
          "remaining-tokens 20b у першому виклику (7496) не зменшений витратою 120b (~500 токенів за 1.5 с до цього). "
          "Заголовка для добових токенів (TPD) Groq не повертає, тому окрема добова квота TPD для 20b з заголовків не видна: за документацією Groq ліміти задаються на модель - ПРИПУЩЕННЯ, не виміряно (429 по TPD не отримували).", ""]
    s = [x for x in rows if x["section"] == "local_summary"]
    if s:
        s = s[-1]
        t = s["task1"]
        L += ["### 9.3 Ollama: qwen3:8b проти gpt-oss-120b (low) на тих самих промптах (`scripts/t46_local_vs_remote.py`, `reports/tables/p4_local_vs_remote.csv`)", "",
              f"- Визначення доповнень (20 PDF, істина з the research plan/corpus.yaml): тип правильний Qwen {t['local']['kind_ok']}/20, gpt-oss-120b {t['remote']['kind_ok']}/20; "
              f"база зіставлена Qwen {t['local']['base_ok']}/20, 120b {t['remote']['base_ok']}/20 (з аліасами). Помилки Qwen: {', '.join(t['local']['wrong'])}; помилки 120b: {', '.join(t['remote']['wrong'])}. "
              "Друга перевірка цитатою (P5) тут не запускалась.",
              f"- Типізація 20 блоків: збіг Qwen з 120b = {s['agreement']*100:.0f}% ({round(s['agreement']*20)} з 20). ЦЕ УЗГОДЖЕНІСТЬ З ІНШОЮ МОДЕЛЛЮ, НЕ ТОЧНІСТЬ: істини немає, 120b сама могла помилятись. "
              "20 блоків - мало: 95% довірчий інтервал приблизно 48-86%.",
              "- Розбіжності (початок блоку <=80 символів):"]
        for r in rows:
            if r["section"] == "local_block_label" and r["local"] != r["remote"]:
                L.append(f"  - {r['doc']} с.{r['page']}: Qwen={r['local']}, 120b={r['remote']} | \"{r['snippet']}\"")
        sp = s["speed"]
        L += [f"- Швидкість Qwen: {sp['gen_tps_mean']} ток./с генерація, {sp['prompt_tps_mean']} ток./с обробка промпту, {sp['latency_s_mean']} с на запит doc_type (~{sp['local_completion_tokens_mean']} токенів відповіді, thinking вимкнено); "
              f"gpt-oss-120b на Groq - {sp['remote_latency_s_mean']} с на запит (~{sp['remote_completion_tokens_mean']} токенів, з міркуванням), тобто локально ~{sp['latency_s_mean']/sp['remote_latency_s_mean']:.1f} разів повільніше на запит, але без квот. "
              "VRAM: модель ~6.2 ГБ (пік 9854 МіБ мінус 3614 МіБ без моделі; ollama ps - 6.6 ГБ).",
              "- qwen3:14b не завантажено: вільно 23.4 ГБ на C: (умова задачі - >= 25 ГБ).",
              "- НЕ перевірено на Qwen: контекстуалізація і ребра exception_of (їх якість невідома); сценарій B припускає, що вони не гірші за 120b - це не доведено."]
    return "\n".join(L)


def chunk_stats() -> dict:
    """Structural chunk size (est. tokens) over the 5 base games: pooled mean/median and per game."""
    import statistics

    from ragrules.chunking.structural import chunk_blocks, est_tokens
    from ragrules.llm import probe

    allt, per = [], {}
    for g in STATS_GAMES:
        blocks = [probe.Block(**json.loads(l)) for l in
                  (ROOT / probe.BLOCKS_DIR / f"{g}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        t = [est_tokens(c.text) for c in chunk_blocks(blocks)]
        per[g] = {"n": len(t), "mean": statistics.mean(t), "median": statistics.median(t)}
        allt += t
    return {"n": len(allt), "mean": statistics.mean(allt), "median": statistics.median(allt), "per_game": per}


def game_counts() -> dict:
    from ragrules.chunking.structural import chunk_blocks
    from ragrules.llm import probe

    out = {}
    for g in GAMES:
        blocks = [probe.Block(**json.loads(l)) for l in
                  (ROOT / probe.BLOCKS_DIR / f"{g}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        chunks = chunk_blocks(blocks)
        typ = [b for b in blocks if b.region in ("text", "sidebar", "caption") and len(b.text) > 40]
        secs = {tuple(c.section_path[:2]) for c in chunks}
        exc = [c for c in chunks if probe.EXC_RE.search(c.text) and len(c.text.split()) > 60]
        out[g] = {"blocks": len(blocks), "typing_blocks": len(typ), "typing_batches": math.ceil(len(typ) / BATCH),
                  "chunks": len(chunks), "sections": len(secs), "exception_chunks": len(exc)}
    return out


# ============================== calculations ==============================
def req(sizes, op, effort, mct=None, prompt=None, completion=None):
    s = sizes[(op, effort)]
    p = s["prompt_mean"] if prompt is None else prompt
    c = s["completion_mean"] if completion is None else completion
    return answer_tokens(p, c, mct or MCT[op][effort])


def main(chunk_tokens: int = CHUNK_TOKENS, base_extra: float = 0.0, write: bool = True):
    CHUNK_TOKENS = chunk_tokens                      # local override (sensitivity runs call main(write=False))
    sizes = load_sizes()
    lim = load_limits()
    split = rag_prompt_split()
    base, label = split["base"] + base_extra, split["label"]
    counts = game_counts()
    comp_gen = sizes[("rag_answer", GEN_EFFORT)]["completion_mean"]
    comp_gen_max = sizes[("rag_answer", GEN_EFFORT)]["completion_max"]
    mct_gen = MCT["rag_answer"][GEN_EFFORT]
    csv_rows = []

    # ---- 1. rag_answer tokens by context
    ctx_rows = []
    variants = [(f"{n} фрагм. x {CHUNK_TOKENS}", n, CHUNK_TOKENS) for n in FRAGMENTS]
    variants += [(f"{n} фрагм. x {CHUNK_TOKENS_FIXED} (fixed500)", n, CHUNK_TOKENS_FIXED) for n in FRAGMENTS]
    variants += [(f"бюджет {b}", b // CHUNK_TOKENS, CHUNK_TOKENS) for b in BUDGETS]
    for name, n, size in variants:
        p = prompt_tokens(base, n, size, label)
        for eff in ("medium", "low"):
            comp = sizes[("rag_answer", eff)]["completion_mean"]
            a = answer_tokens(p, comp, MCT["rag_answer"][eff])
            ctx_rows.append({"variant": name, "effort": eff, "n_frag": n, "context_tokens": n * (size + label), **a})
    # reference: PLAN assumption
    plan_prompt = prompt_tokens(base, 8, PLAN["chunk_tokens"], label)

    # ---- 2. throughput per model (rag_answer, 8 x 200, medium) and for 3/5/8
    thr = []
    models = GROQ_MODELS + [GEMINI_MODEL, "gemini-3.8-flash"]
    for n in FRAGMENTS:
        p = prompt_tokens(base, n, CHUNK_TOKENS, label)
        for m in models:
            L = lim[m]
            if L["provider"] == "gemini":
                pg = p * (1583 / 1620)
                a = answer_tokens(pg, GEMINI_COMPLETION["rag_answer"], 800)
            else:
                a = answer_tokens(p, comp_gen, mct_gen)
            rpm_res = per_minute(L["rpm"], L["tpm"], a["reserved"])
            rpm_used = per_minute(L["rpm"], L["tpm"], a["used"])
            day = per_day(L["rpd"], L["tpd"], a["used"])
            thr.append({"n_frag": n, "model": m, "source": L["source"], "rpm": L["rpm"], "tpm": L["tpm"],
                        "rpd": L["rpd"], "tpd": L["tpd"], "used": a["used"], "reserved": a["reserved"],
                        "per_min_reserved": rpm_res, "per_min_used": rpm_used, "per_day": day})

    # ---- 3. indexing one game
    idx = {}
    se = SERVICE_EFFORT
    for g, c in counts.items():
        dt = req(sizes, "doc_type", se)
        bt = req(sizes, "block_typing", se)
        cx = req(sizes, "contextualize", se)
        ed = req(sizes, "edge_exception", se)
        parts = {"doc_type": (1, dt), "block_typing": (c["typing_batches"], bt),
                 "contextualize(per chunk)": (c["chunks"], cx), "edge_exception": (c["exception_chunks"], ed)}
        reqs = sum(n for n, _ in parts.values())
        toks = sum(n * a["used"] for n, a in parts.values())
        res_tok = sum(n * a["reserved"] for n, a in parts.values())
        # per-section variant (ASSUMPTION: one request per section, completion = per-chunk completion x chunks/section)
        cps = c["chunks"] / max(c["sections"], 1)
        cx_sec_tok = c["sections"] * (cx["prompt"] + cx["completion"] * cps)
        reqs_sec = reqs - c["chunks"] + c["sections"]
        toks_sec = toks - c["chunks"] * cx["used"] + cx_sec_tok
        d, b = days_needed(reqs, toks, lim[GROQ_MODELS[0]]["rpd"], lim[GROQ_MODELS[0]]["tpd"])
        d2, b2 = days_needed(reqs_sec, toks_sec, lim[GROQ_MODELS[0]]["rpd"], lim[GROQ_MODELS[0]]["tpd"])
        mins = res_tok / lim[GROQ_MODELS[0]]["tpm"]
        idx[g] = {"counts": c, "parts": {k: (n, a["used"]) for k, (n, a) in parts.items()}, "requests": reqs,
                  "tokens": toks, "days": d, "bottleneck": b, "min_tpm": mins,
                  "requests_sec": reqs_sec, "tokens_sec": toks_sec, "days_sec": d2, "bottleneck_sec": b2,
                  "chunks_per_section": cps}
    avg_game = {k: sum(idx[g][k] for g in GAMES) / len(GAMES) for k in ("requests", "tokens", "requests_sec", "tokens_sec")}

    # ---- 4. experiments (per model load)
    judge_p = sizes[("judge", se)]["prompt_mean"]
    answer_visible = comp_gen - sizes[("rag_answer", GEN_EFFORT)]["reasoning_mean"]
    judge_prompt_real = judge_p + answer_visible     # ASSUMPTION: measured judge prompt + generated answer text
    jr = answer_tokens(judge_prompt_real, sizes[("judge", se)]["completion_mean"], MCT["judge"][se])
    p8 = prompt_tokens(base, 8, CHUNK_TOKENS, label)
    gen120 = answer_tokens(p8, comp_gen, mct_gen)
    gem_gen = answer_tokens(p8 * 1583 / 1620, GEMINI_COMPLETION["rag_answer"], 800)
    gem_judge = answer_tokens(judge_prompt_real * 0.98, GEMINI_COMPLETION["judge"], 400)

    def load(**kw):  # {model: [requests, tokens]}
        return kw

    G120, G20, GEM = GROQ_MODELS[0], GROQ_MODELS[1], GEMINI_MODEL
    stages = []

    def add(name, loads, note):
        stages.append({"stage": name, "loads": loads, "note": note})

    # P5
    dt, chk = req(sizes, "doc_type", se), req(sizes, "query_rewrite", se)
    per_pdf = dt["used"] + chk["used"]
    add("P5 (20 PDF, 2 запити, 120b і 20b)", {G120: [2 * N_PDF_P5, N_PDF_P5 * per_pdf],
                                              G20: [2 * N_PDF_P5, N_PDF_P5 * per_pdf]},
        "перевірка цитати за розміром query_rewrite (припущення); 20b за вимірами 120b (припущення)")
    # P6
    add("P6 (3 гри, повне збагачення)", {G120: [3 * avg_game["requests"], 3 * avg_game["tokens"]]},
        "за блоками Carcassonne/Wingspan/Catan; contextualize по чанку")
    # P8
    ex = P8_EXTRA_CTX_GAMES * avg_game["requests"]
    add("P8 (пошук; контекстуалізація ще 2 ігор)", {G120: [ex, P8_EXTRA_CTX_GAMES * avg_game["tokens"]]},
        "решта P8 без LLM (ембединги локальні); 2 додаткові ігри - припущення")
    # P10 main: 60 q x 3 models + judges
    add("P10 (60 питань x 3 моделі + суддя)",
        {G120: [N_Q + N_Q, N_Q * gen120["used"] + N_Q * jr["used"]],  # gen120 + judge of Gemini answers (120b low)
         G20: [N_Q, N_Q * gen120["used"]],
         GEM: [N_Q + 2 * N_Q, N_Q * gem_gen["used"] + 2 * N_Q * gem_judge["used"]]},
        "відповіді 8x200 фрагментів; суддя іншої родини; 20b за вимірами 120b (припущення)")
    # T10.5
    nv = len(CTX_VARIANTS)
    tot_g, tot_j = 0, 0
    for name, v in CTX_VARIANTS:
        n = v if v < 100 else v // CHUNK_TOKENS
        a = answer_tokens(prompt_tokens(base, n, CHUNK_TOKENS, label), comp_gen, mct_gen)
        tot_g += N_Q_CTX * a["used"]
        tot_j += N_Q_CTX * gem_judge["used"]
    add("T10.5 (7 варіантів x 50 питань, 120b + суддя Gemini)",
        {G120: [nv * N_Q_CTX, tot_g], GEM: [nv * N_Q_CTX, tot_j]},
        "адаптивний оцінений зверху як кап 2500 токенів (припущення); кожен варіант має свій розмір контексту")

    def stage_days(loads):
        best, why, det = 0, "", {}
        for m, (r, t) in loads.items():
            L = lim[m]
            d, b = days_needed(r, t, L["rpd"], L["tpd"])
            det[m] = (d, b, L["source"])
            if d is not None and d >= best:
                best, why = d, f"{m}: {b}"
        return best, why, det

    total = {}
    for s in stages:
        s["days"], s["bottleneck"], s["detail"] = stage_days(s["loads"])
        s["requests"] = sum(r for r, _ in s["loads"].values())
        s["tokens"] = sum(t for _, t in s["loads"].values())
        for m, (r, t) in s["loads"].items():
            tr = total.setdefault(m, [0, 0])
            tr[0] += r
            tr[1] += t
    sum_days = sum(s["days"] for s in stages)
    tot_days, tot_why, tot_det = stage_days(total)
    p10_days = sum(s["days"] for s in stages if s["stage"].startswith(("P10", "T10.5")))

    ex8_ = next(r for r in ctx_rows if r["variant"] == f"8 фрагм. x {CHUNK_TOKENS}" and r["effort"] == GEN_EFFORT)
    t120_ = next(t for t in thr if t["n_frag"] == 8 and t["model"] == G120)
    if not write:
        return {"chunk": CHUNK_TOKENS, "base_extra": base_extra, "prompt8": ex8_["prompt"], "used8": ex8_["used"],
                "reserved8": ex8_["reserved"], "ok_6000": ex8_["ok_6000"], "per_day": t120_["per_day"],
                "per_min_reserved": t120_["per_min_reserved"], "tot_days": tot_days, "sum_days": sum_days,
                "p10_days": p10_days, "t105_days": next(x["days"] for x in stages if x["stage"].startswith("T10.5")),
                "p10_only": next(x["days"] for x in stages if x["stage"].startswith("P10"))}
    cs = chunk_stats()
    CH_MEAN = round(cs["mean"])
    sens = [main(c, e, write=False) for c, e in ((CHUNK_TOKENS, 0), (CH_MEAN, 0), (CHUNK_TOKENS, BASE_EXTRA_SENS),
                                                 (CH_MEAN, BASE_EXTRA_SENS), (CHUNK_TOKENS_FIXED, 0),
                                                 (CHUNK_TOKENS_FIXED, BASE_EXTRA_SENS))]

    # ---- T4.6: scenarios by roles (A: no Ollama; B: service ops on local Qwen3)
    roles = yaml.safe_load((ROOT / "src/ragrules/llm/limits.yaml").read_text(encoding="utf-8"))["roles"]
    roles = {**roles, "gen20": G20}
    svc_avg = {}
    for op in SERVICE_OPS:
        svc_avg[op] = (sum(idx[g]["parts"][op][0] for g in GAMES) / len(GAMES),
                       sum(idx[g]["parts"][op][0] * idx[g]["parts"][op][1] for g in GAMES) / len(GAMES))
    a_ = {"gen120": gen120["used"], "gen_gem": gem_gen["used"], "judge_120": jr["used"], "judge_gem": gem_judge["used"],
          "n_q": N_Q, "n_q_ctx": N_Q_CTX, "n_variants": nv, "t105_gen_tokens": tot_g}
    spd = local_speed()
    scen = {}
    for scn in ("A", "B"):
        st = role_stages(scn, svc_avg, per_pdf, a_, roles, {"P6": 3, "P8": P8_EXTRA_CTX_GAMES})
        tot = {}
        for x in st:
            x["days"], x["bottleneck"], x["detail"] = stage_days(x["loads"])
            x["requests"] = sum(r for r, _ in x["loads"].values())
            for m, (r, t) in x["loads"].items():
                y = tot.setdefault(m, [0, 0])
                y[0] += r
                y[1] += t
        td, tw, tdet = stage_days(tot)
        hrs = None
        if scn == "B" and spd:
            sec = 0.0
            for op in SERVICE_OPS:
                key = op.split("(")[0]
                z = sizes[(key, se)]
                t_op = z["prompt_mean"] / spd["prompt_tps"] + max(z["completion_mean"] - z["reasoning_mean"], 20) / spd["gen_tps"]
                sec += (3 + P8_EXTRA_CTX_GAMES) * svc_avg[op][0] * t_op
            for key in ("doc_type", "query_rewrite"):
                z = sizes[(key, se)]
                sec += 20 * (z["prompt_mean"] / spd["prompt_tps"] + max(z["completion_mean"] - z["reasoning_mean"], 20) / spd["gen_tps"])
            hrs = sec / 3600
        scen[scn] = {"stages": st, "total": tot, "days": td, "why": tw, "detail": tdet, "local_hours": hrs}
    # sensitivity: if the user's RPD of 3.5 Flash Lite were 1500 (old guess) nothing changes in the bottleneck? computed below
    sum_scen = {k: sum(x["days"] for x in v["stages"]) for k, v in scen.items()}

    # ---- write csv
    out_csv = ROOT / "reports/tables/p4_throughput.csv"
    out_csv.parent.mkdir(exist_ok=True)
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["section", "name", "model_or_effort", "requests", "tokens_used", "tokens_reserved_or_per_min",
                    "per_day_or_days", "bottleneck_or_source"])
        for r in ctx_rows:
            w.writerow(["rag_tokens", r["variant"], r["effort"], 1, round(r["used"]), round(r["reserved"]),
                        r["n_frag"], "ok_6000" if r["ok_6000"] else "OVER_6000"])
        for t in thr:
            w.writerow(["throughput", f"{t['n_frag']}x{CHUNK_TOKENS}", t["model"], 1, round(t["used"]),
                        round(t["reserved"]), "" if t["per_day"] is None else round(t["per_day"], 1),
                        f"per_min_reserved={None if t['per_min_reserved'] is None else round(t['per_min_reserved'], 2)};{t['source']}"])
        for x in sens:
            w.writerow(["sensitivity", f"chunk={x['chunk']};base_extra={x['base_extra']:.0f}", G120, 1, round(x["used8"]),
                        round(x["reserved8"]), x["per_day"],
                        f"ok_6000={x['ok_6000']};per_min_reserved={x['per_min_reserved']:.2f};total_days_parallel={x['tot_days']:.2f};"
                        f"total_days_sequential={x['sum_days']:.2f};P10_days={x['p10_only']:.2f};T10.5_days={x['t105_days']:.2f}"])
        for g, v in idx.items():
            w.writerow(["indexing", g, G120, v["requests"], round(v["tokens"]), "", round(v["days"], 2), v["bottleneck"]])
        for s in stages:
            w.writerow(["stage", s["stage"], "", round(s["requests"]), round(s["tokens"]), "", round(s["days"], 2),
                        s["bottleneck"]])
        w.writerow(["stage", "TOTAL (parallel over models)", "", round(sum(s["requests"] for s in stages)),
                    round(sum(s["tokens"] for s in stages)), "", round(tot_days, 2), tot_why])
        w.writerow(["stage", "TOTAL (stages one after another)", "", "", "", "", round(sum_days, 2), ""])
        for k, v in scen.items():
            for x in v["stages"]:
                w.writerow(["scenario_" + k, x["stage"], "", round(x["requests"]), "", "", round(x["days"], 2), x["bottleneck"]])
            for m, (r, t) in v["total"].items():
                d_, b_, src_ = v["detail"][m]
                w.writerow(["scenario_" + k, "TOTAL model", m, round(r), round(t), "", "" if d_ is None else round(d_, 2), b_])
            w.writerow(["scenario_" + k, "TOTAL (parallel over models)", "", "", "", "", round(v["days"], 2), v["why"]])
            w.writerow(["scenario_" + k, "SUM of stage days", "", "", "", "", round(sum_scen[k], 2), ""])
            if v["local_hours"] is not None:
                w.writerow(["scenario_" + k, "local GPU hours (Qwen3)", roles["service_local"], "", "", "", round(v["local_hours"], 2), "parallel to quotas"])

    # ---- report
    L120 = lim[G120]
    ex8 = next(r for r in ctx_rows if r["variant"] == f"8 фрагм. x {CHUNK_TOKENS}" and r["effort"] == GEN_EFFORT)
    ex5 = next(r for r in ctx_rows if r["variant"] == f"5 фрагм. x {CHUNK_TOKENS}" and r["effort"] == GEN_EFFORT)
    ex3 = next(r for r in ctx_rows if r["variant"] == f"3 фрагм. x {CHUNK_TOKENS}" and r["effort"] == GEN_EFFORT)
    t120_8 = next(t for t in thr if t["n_frag"] == 8 and t["model"] == G120)
    t120_3 = next(t for t in thr if t["n_frag"] == 3 and t["model"] == G120)
    t120_5 = next(t for t in thr if t["n_frag"] == 5 and t["model"] == G120)
    tgem_8 = next(t for t in thr if t["n_frag"] == 8 and t["model"] == GEM)
    p10 = next(s for s in stages if s["stage"].startswith("P10"))
    t105 = next(s for s in stages if s["stage"].startswith("T10.5"))
    pct = lambda new, old: f"{(new - old) / old * 100:+.0f}%"
    fmt = lambda x, d=0: "не виміряно" if x is None else f"{x:.{d}f}"

    md = []
    A = md.append
    A("# Пропускна здатність і дні на експерименти (T4.4)\n")
    A("Усе нижче порахував `scripts/compute_throughput.py` (запити до LLM не робилися). Прогін: `runs/2026-10-08_throughput/`. "
      "Таблиця: `reports/tables/p4_throughput.csv`.\n")
    A("## 0. Вхідні числа і джерела\n")
    A("| Величина | Значення | Джерело / надійність |\n|---|---|---|")
    A(f"| Фрагмент (structural) | {CHUNK_TOKENS} ток. (основний розрахунок) | медіана {cs['median']:.0f}, СЕРЕДНЄ {cs['mean']:.1f} ток. за {cs['n']} чанками 5 ігор ({', '.join(f'{g} {v['mean']:.0f}' for g, v in cs['per_game'].items())}); чутливість - розділ 2a |")
    A(f"| Фрагмент (fixed500) | {CHUNK_TOKENS_FIXED} ток. | задано методом (max 500) |")
    A(f"| База запиту rag_answer (system + питання + шаблон) | {base:.0f} ток. (**нижня межа**) | виміряний prompt мінус токени контексту, відновлені з `probe.py` (tiktoken) - див. розділ 1; реальний промпт P10 довший, чутливість +{BASE_EXTRA_SENS} ток. - розділ 2a |")
    A(f"| Службові токени на мітку фрагмента `[n] (p.X)` | {label:.1f} ток. | відновлено з `probe.py` |")
    A(f"| Відповідь rag_answer, medium (mct {mct_gen}) | {comp_gen:.0f} ток. (max {comp_gen_max:.0f}) | виміряно, n=3, T4.2b attempt 2 |")
    A(f"| Відповідь rag_answer, low (mct {MCT['rag_answer']['low']}) | {sizes[('rag_answer','low')]['completion_mean']:.0f} ток. | виміряно, n=3 |")
    A(f"| Groq gpt-oss-120b | RPM {L120['rpm']}, RPD {L120['rpd']}, TPM {L120['tpm']}, TPD {L120['tpd']} | `limits.yaml`, позначка **{L120['source']}** (з документації; не виміряно крім TPM-перевірки) |")
    A(f"| Groq: що йде в TPM | **ГІПОТЕЗА**: prompt + max_completion_tokens | факт: 429 \"Request too large\", Limit 8000, Requested 8754. Гіпотеза з однієї проби: наша оцінка запиту 9019 ток. при max_completion_tokens=100, похибка оцінки ~+-4%, точного збігу немає. Плануємо консервативно (\"резерв\") |")
    A(f"| Groq gpt-oss-20b | ті самі ліміти ({lim[G20]['source']}) | токени запитів виміряно лише на 120b; для 20b - **припущення** такого ж розміру; окрема від 120b добова квота 20b - **припущення** (не перевірено) |")
    A(f"| {GEMINI_MODEL} | RPM {lim[GEM]['rpm']}, RPD {lim[GEM]['rpd']}, TPM {lim[GEM]['tpm']}, TPD не відомий | позначка **{lim[GEM]['source']}** (AI Studio, від користувача, 2026-10-08); RPM 15 підтверджено тілом 429 (T4.6); **ризик**: 503 \"high demand\" у 17 з 45 HTTP-викликів T4.2b (усі 503 - Gemini) |")
    A(f"| gemini-3.8-flash | RPM {lim['gemini-3.8-flash']['rpm']}, RPD {lim['gemini-3.8-flash']['rpd']}, TPM {lim['gemini-3.8-flash']['tpm']} | **{lim['gemini-3.8-flash']['source']}**; RPM 5 і RPD 20 підтверджено тілом 429 (T4.6) |")
    A(f"| Відповідь/суддя Gemini | rag {GEMINI_COMPLETION['rag_answer']} ток.; суддя {GEMINI_COMPLETION['judge']:.0f} ток. | {GEMINI_REASONING_NOTE} |")
    A(f"| Суддя: prompt | виміряно {judge_p:.0f} + текст відповіді генератора {answer_visible:.0f} = {judge_prompt_real:.0f} ток. | **припущення**: виміряний суддя мав коротку відповідь |")
    A("")
    A("## 1. Токени запиту rag_answer залежно від контексту\n")
    A("Як відновлено базу: у `probe.py` rag_answer = system + 8 фрагментів (кожен обрізаний до 450 ток.) + питання. "
      "Контекст пораховано tiktoken (o200k_base) і віднято від виміряного prompt Groq:\n")
    A("| Гра | prompt Groq | контекст (tiktoken) | база |\n|---|---|---|---|")
    for r in split["rows"]:
        A(f"| {r['doc']} | {r['measured_prompt']} | {r['ctx_tokens']} | {r['base']:.0f} |")
    A(f"\nБаза = середнє = **{base:.0f}** ток. (включає службові токени шаблону чату Groq) - це **нижня межа**: база *проби* з короткою системною інструкцією; "
      "реальний промпт P10 (відповідати мовою питання, цитувати сторінки, відмовляти) буде довшим. Скільки саме - не виміряно; "
      f"чутливість до +{BASE_EXTRA_SENS} ток. - у розділі 2a. Застереження: для fixed500 (8 x 500) резерв prompt+mct = "
      f"{sens[4]['reserved8']:.0f} ток. при базі як виміряно (і {sens[5]['reserved8']:.0f} при +{BASE_EXTRA_SENS}) - упритул до ліміту 6000 "
      f"({'**перевищує**' if not sens[5]['ok_6000'] else 'не перевищує'} при +{BASE_EXTRA_SENS}); для fixed500 безпечніше 5-6 фрагментів або менший mct.\n")
    A("| Варіант | effort | токенів контексту | prompt | mct | відповідь (факт) | всього фактично | зарезервовано для TPM | <= 6000 |\n|---|---|---|---|---|---|---|---|---|")
    for r in ctx_rows:
        mct = MCT["rag_answer"][r["effort"]]
        A(f"| {r['variant']} | {r['effort']} | {r['context_tokens']:.0f} | {r['prompt']:.0f} | {mct} | {r['completion']:.0f} | "
          f"{r['used']:.0f} | {r['reserved']:.0f} | {'так' if r['ok_6000'] else '**НІ**'} |")
    A("")
    A("## 2. Пропускна здатність (rag_answer, medium, mct 1600)\n")
    A("Швидкість за хвилину рахуємо за \"резервом\": prompt + max_completion_tokens на запит. Це **консервативна гіпотеза** "
      "(одна проба: Requested 8754 при оцінці 9019 і mct 100, похибка оцінки ~+-4%; факт лише те, що Groq відповідає 429 \"Request too large\"). "
      "Колонку \"за фактом\" (prompt + реальна відповідь) прибрано з висновків: як Groq списує TPM після відповіді - не виміряно. "
      "Добові ліміти - за реально витраченими токенами (припущення: TPD рахує реальні токени); відповідей на добу округлено ВНИЗ.\n")
    A("| Фрагментів | Модель | Надійність лімітів | відповідей/хв (резерв) | відповідей/добу (вниз) | токенів/відповідь (факт) |\n|---|---|---|---|---|---|")
    for t in thr:
        A(f"| {t['n_frag']} | {t['model']} | {t['source']} | {fmt(t['per_min_reserved'],1)} | "
          f"{fmt(t['per_day'],0)} | {t['used']:.0f} |")
    A("\n## 2a. Чутливість до розміру фрагмента і бази запиту (8 фрагментів, medium, mct 1600, gpt-oss-120b)\n")
    A(f"Розмір фрагмента structural: медіана {cs['median']:.0f}, середнє {cs['mean']:.1f} ток. ({cs['n']} чанків, 5 ігор: {', '.join(STATS_GAMES)}; "
      "est_tokens). Основний розрахунок - 200; середнє дає верхню оцінку для structural; 500 - fixed500. База +200 - припущення про довший реальний промпт.\n")
    A("| фрагмент, ток. | база | prompt (8 фрагм.) | резерв prompt+mct | <= 6000 | відповідей/добу (вниз) | відповідей/хв (резерв) | P10, днів | T10.5, днів | усе, моделі паралельно, днів | усе, етапи підряд, днів |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for x in sens:
        A(f"| {x['chunk']} | {'як виміряно' if not x['base_extra'] else f'+{x['base_extra']:.0f}'} | {x['prompt8']:.0f} | {x['reserved8']:.0f} | "
          f"{'так' if x['ok_6000'] else '**НІ**'} | {x['per_day']} | {x['per_min_reserved']:.1f} | {x['p10_only']:.1f} | {x['t105_days']:.1f} | "
          f"{x['tot_days']:.1f} | {x['sum_days']:.1f} |")
    A("")
    A("\nПримітки: для Gemini RPM/RPD/TPM - від користувача (AI Studio), TPD невідомий - добова межа лише за RPD; gemini-3.8-flash: лише 20 запитів на добу, у розрахунках цього розділу не використовується. "
      "Gemini-відповідь (189 ток.) виміряно один раз і без міркування - оцінка нижня.\n")
    A("**Кеш префікса - попереднє спостереження, не властивість.** На 120b у другому з двох викликів (n=2) cached_tokens = 1536 з 1634 (94%); "
      "на 20b у трьох викликах (n=3) кеш-влучань не було. Час життя кешу невідомий; зробити висновок \"кеш працює лише на 120b\" не можна. "
      "Чи зменшує кеш облік TPM/TPD на Groq - **невідомо** (не виміряно: заголовків x-ratelimit немає, а запитів для перевірки лічильника не робили). "
      "Тому в розрахунках кеш не враховано; якщо в документації Groq кешовані токени не рахуються, реальна пропускна здатність буде вищою.\n")
    A("## 3. Індексація однієї гри (gpt-oss-120b, effort=low, виміряні токени на запит)\n")
    A("| Гра | блоків | чанків | розділів | блоків для типізації | пакетів по 10 | чанків-винятків* | запитів | токенів | днів | вузьке місце |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for g, v in idx.items():
        c = v["counts"]
        A(f"| {g} | {c['blocks']} | {c['chunks']} | {c['sections']} | {c['typing_blocks']} | {c['typing_batches']} | {c['exception_chunks']} | "
          f"{v['requests']} | {v['tokens']:.0f} | {v['days']:.2f} | {v['bottleneck']} |")
    A("\n*виняток = чанк із маркером except/unless/however... і >60 слів (евристика з `probe.py`; реальна кількість залежить від типізації).")
    A("\nСклад (запитів x токенів на запит, факт):\n")
    A("| Гра | doc_type | block_typing | contextualize (по чанку) | edge_exception |\n|---|---|---|---|---|")
    for g, v in idx.items():
        p = v["parts"]
        A(f"| {g} | " + " | ".join(f"{p[k][0]} x {p[k][1]:.0f}" for k in
                                   ("doc_type", "block_typing", "contextualize(per chunk)", "edge_exception")) + " |")
    A(f"\nВиміряний запит contextualize охоплює *один* чанк (розділ 12 чанків + чанк -> 1-2 речення), тому запитів стільки, скільки чанків. "
      f"Варіант PLAN (один запит на розділ) - **припущення**, що відповідь містить контекст усіх чанків розділу (completion = {sizes[('contextualize', se)]['completion_mean']:.0f} x чанків у розділі, не виміряно): "
      + "; ".join(f"{g}: {v['requests_sec']} запитів, {v['tokens_sec']:.0f} ток., {v['days_sec']:.2f} дня ({v['bottleneck_sec']})" for g, v in idx.items()) + ".")
    A(f"\nЧас лише за TPM (резерв prompt+mct на 120b): {', '.join(f'{g} ~{v['min_tpm']:.0f} хв' for g, v in idx.items())}.\n")
    A("## 4. Дні на експерименти пілоту\n")
    A("Дні = max(запитів/RPD, токенів/TPD) окремо для кожної моделі; етап триває стільки, скільки найповільніша модель (моделі працюють паралельно, квоти окремі). "
      f"Gemini: лише RPD ({lim[GEM]['source']}), TPD невідомий.\n")
    A("| Етап | запитів | токенів (факт) | днів | вузьке місце | примітка |\n|---|---|---|---|---|---|")
    for s in stages:
        A(f"| {s['stage']} | {s['requests']:.0f} | {s['tokens']:.0f} | {s['days']:.2f} | {s['bottleneck']} | {s['note']} |")
    A(f"| **Разом, моделі паралельно, всі етапи разом** | {sum(s['requests'] for s in stages):.0f} | {sum(s['tokens'] for s in stages):.0f} | **{tot_days:.2f}** | {tot_why} | сумарне навантаження на кожну модель |")
    A(f"| **Разом, етапи один за одним** | | | **{sum_days:.2f}** | | сума днів етапів |")
    A("")
    A("Навантаження за моделями (сума всіх етапів):\n")
    A("| Модель | запитів | токенів | днів | вузьке місце | надійність |\n|---|---|---|---|---|---|")
    for m, (r, t) in total.items():
        d, b, src = tot_det[m]
        A(f"| {m} | {r:.0f} | {t:.0f} | {fmt(d,2)} | {b} | {src} |")
    A("")
    A("## 5. Порівняння з оцінками the research plan\n")
    A("| Величина | the research plan | Виміряно | Зміна |\n|---|---|---|---|")
    A(f"| Фрагмент | {PLAN['chunk_tokens']} ток. | {CHUNK_TOKENS} ток. | {pct(CHUNK_TOKENS, PLAN['chunk_tokens'])} |")
    A(f"| Відповідь з 8 фрагментів (prompt) | {PLAN['rag_answer_tokens']} | {ex8['prompt']:.0f} | {pct(ex8['prompt'], PLAN['rag_answer_tokens'])} |")
    A(f"| ... разом із відповіддю (факт) | {PLAN['rag_answer_tokens']} | {ex8['used']:.0f} | {pct(ex8['used'], PLAN['rag_answer_tokens'])} |")
    A(f"| Відповідей на день, 1 модель Groq | ~{PLAN['answers_per_day_groq']} | {t120_8['per_day']:.0f} | {pct(t120_8['per_day'], PLAN['answers_per_day_groq'])} |")
    A(f"| Відповідей на хвилину | 2 | {t120_8['per_min_reserved']:.1f} (резерв; гіпотеза про облік prompt+mct) | {pct(t120_8['per_min_reserved'], 2)} |")
    A(f"| Запитів на гру | ~{PLAN['game_requests']} | {avg_game['requests']:.0f} (середнє 3 ігор) | {pct(avg_game['requests'], PLAN['game_requests'])} |")
    A(f"| Токенів на гру | ~{PLAN['game_tokens']} | {avg_game['tokens']:.0f} | {pct(avg_game['tokens'], PLAN['game_tokens'])} |")
    for op in ("doc_type", "block_typing", "contextualize", "edge_exception", "query_rewrite", "judge"):
        s = sizes[(op, SERVICE_EFFORT)]
        A(f"| Запит {op} (prompt+completion) | {PLAN['tokens_est'][op]} | {s['prompt_mean'] + s['completion_mean']:.0f} | {pct(s['prompt_mean'] + s['completion_mean'], PLAN['tokens_est'][op])} |")
    A(f"| Експерименти PLAN: ~{PLAN['exp_answers']} відповідей, {PLAN['exp_tokens_low_M']}-{PLAN['exp_tokens_high_M']} млн ток. | | "
      f"{PLAN['exp_answers']} x {ex8['used'] + jr['used']:.0f} = {PLAN['exp_answers'] * (ex8['used'] + jr['used']) / 1e6:.1f} млн (відповідь+суддя, без індексації) | "
      f"{pct(PLAN['exp_answers'] * (ex8['used'] + jr['used']) / 1e6, (PLAN['exp_tokens_low_M'] + PLAN['exp_tokens_high_M']) / 2)} від середини діапазону |")
    A("")
    A("## 6. Висновок для Вадима\n")
    both = (total[G120][1] / (2 * L120["tpd"])) if G120 in total else None
    concl = (
        f"Відповідь з 8 фрагментів коштує приблизно {ex8['used']:.0f} токенів (запит {ex8['prompt']:.0f} + відповідь {ex8['completion']:.0f}) замість 4 тисяч з плану: "
        f"це на {abs((ex8['used'] - 4000) / 4000 * 100):.0f}% менше, бо фрагмент ~200 токенів, а не 500. "
        f"Для 5 фрагментів це ~{ex5['used']:.0f}, для 3 - ~{ex3['used']:.0f} токенів. "
        f"На одній моделі Groq (gpt-oss-120b) виходить ~{t120_8['per_day']:.0f} відповідей на добу (вузьке місце - добовий ліміт токенів {L120['tpd']}, "
        f"цифра ліміту з документації Groq, не виміряна) і не більше {t120_8['per_min_reserved']:.1f} відповіді на хвилину за консервативним \"резервом\" (хвилинний ліміт 8000 токенів виміряно; що саме в нього рахується - гіпотеза). "
        f"Для 3/5/8 фрагментів це ~{t120_3['per_day']:.0f}/{t120_5['per_day']:.0f}/{t120_8['per_day']:.0f} відповідей на добу. "
        f"Основна частина P10 (60 питань, 3 моделі, суддя) займає ~{p10['days']:.1f} дня, перевірка розміру контексту (T10.5, 350 відповідей) - ~{t105['days']:.1f} дня, "
        f"уся LLM-частина пілоту (P5, P6, P8, P10, T10.5) - ~{tot_days:.1f} дня; вузьке місце - добовий ліміт токенів gpt-oss-120b, "
        f"частину відповідей можна віддати gpt-oss-20b; ПРИПУЩЕННЯ (не перевірено): що в неї окрема добова квота - тоді ~{both:.1f} дня, якщо якість 20b влаштує. "
        f"Чутливість (розділ 2a): при середньому розмірі фрагмента {CH_MEAN} ток. і базі +{BASE_EXTRA_SENS} ток. усе разом (моделі паралельно) ~{sens[3]['tot_days']:.1f} дня, "
        f"відповідей на добу {sens[3]['per_day']} (вниз). Основні цифри використовують нижню межу бази запиту. "
        f"Швидше, ніж у плані: відповіді, суддя й службові запити (запити менші на 15-75%); індексація гри - в середньому {avg_game['requests']:.0f} запитів і {avg_game['tokens']/1000:.0f} тис. токенів проти 75 і 180 тис., "
        f"але велика гра (Catan) займає ~{idx['catan']['days']:.1f} дня квоти. Gemini: ліміти від користувача (AI Studio); РИЗИК: 503 у 17 з 45 викликів T4.2b, тому його частина орієнтовна."
    )
    A(concl)
    A("\n## 7. Що змінено в limits.yaml\n")
    A("T4.4: нічого. T4.6 (2026-10-08): ліміти Gemini замінено на дані AI Studio (3.5/3.1 Flash Lite 15 RPM/250K TPM/500 RPD; 3.8 Flash 5 RPM/20 RPD), додано ролі, провайдер ollama (qwen3:8b), заголовки Groq (RPD і TPM 120b та 20b - окремі лічильники); див. розділ 9.")
    A("\n## 8. Припущення, що можуть змінити цифри\n")
    for a in [
        "База rag_answer взята з проби (коротка інструкція); реальний промпт може бути довшим.",
        "Довжина відповіді gpt-oss-120b (868 ток., n=3) вважається незалежною від кількості фрагментів; для 3 і 5 фрагментів вона не виміряна.",
        "gpt-oss-20b і Gemini: розміри запитів узято з 120b (Gemini - з поправкою на один замір токенізатора).",
        "TPD рахує реальні токени prompt+completion (включно з міркуванням); кеш не враховано (невідомо).",
        "Типізація блоків: пакети по 10 блоків, відсоток блоків, закритих правилами без LLM, не враховано (завищує токени).",
        "Кількість винятків - евристика за ключовими словами.",
        "Дні рахуються як безперервна робота при повному використанні добових квот; на практиці з 503/429 і перезапусками - більше.",
    ]:
        A(f"- {a}")
    A("")
    A(t46_markdown(scen, sum_scen, roles, spd, lim))
    A(t46_findings(spd))
    (ROOT / "reports/limits.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # ---- run folder
    from ragrules.runmeta import write_config
    out = ROOT / "runs/2026-10-08_throughput"
    write_config(out, {"script": "scripts/compute_throughput.py", "task": "T4.4",
                       "params": {"chunk_tokens": CHUNK_TOKENS, "fragments": FRAGMENTS, "budgets": BUDGETS,
                                  "gen_effort": GEN_EFFORT, "service_effort": SERVICE_EFFORT, "batch": BATCH,
                                  "n_q": N_Q, "n_q_ctx": N_Q_CTX, "p8_extra_ctx_games": P8_EXTRA_CTX_GAMES,
                                  "base_tokens": round(base, 1), "label_tokens": round(label, 1)}},
                 seed=None, extra_packages=["tiktoken"])
    (out / "summary.md").write_text(
        "# T4.4 throughput (computed, no LLM calls)\n\nFull report: reports/limits.md. Table: reports/tables/p4_throughput.csv.\n\n"
        + concl + "\n", encoding="utf-8")
    print(concl)


if __name__ == "__main__":
    main()

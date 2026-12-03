"""Game model (hierarchical RAG, stage 2), shared by the product job (understanding/service.py) and
scripts/hrag_game_model.py: sections, map/reduce prompts, no-LLM verification, units. LLM calls are injected (`call`)."""
from __future__ import annotations

import re
from collections import Counter

PROMPT_VERSION = "hrag-gm-v1"
SENT_RE = re.compile(r"\s+")
# section grouping and request sizes; the scripts add models / call caps to a copy of this
CFG_DEFAULT = {
    "request_cap": 6000,            # request incl. max_completion_tokens
    "map_completion": 2200,
    "reduce_completion": 2600,
    "repair_completion": 1500,
    "batch_chunk_tokens": 2000,     # chunk text per map batch
    "min_section_tokens": 150,      # smaller sections are merged into the neighbour
    "max_section_tokens": 1200,     # larger sections are split at chunk boundaries
    "page_window": 2,               # fallback grouping: pages per section
    "min_distinct_sections": 3,     # fewer section keys than this -> page windows
    "support_threshold": None,      # None = qa/cite_align.SUPPORT_THRESHOLD (0.60, reports/system/support_score_check.md)
    "lang": "uk",
}
CFG = CFG_DEFAULT


# ------------------------------------------------------------------------------------------------ sections / batches
def chunk_order(c) -> tuple:
    m = re.search(r"(\d+)$", c.id)
    return (min(c.pages or [0]), int(m.group(1)) if m else 0, c.id)


def _path(c) -> list[str]:
    return [p.strip() for p in (c.section_path or "").split(" > ") if p.strip()]


def section_keys(chunks: list) -> list[str]:
    """Section key per chunk (document order): the first path component that is not the shared root; a chunk without
    a path inherits the previous key."""
    paths = [_path(c) for c in chunks]
    firsts = Counter(p[0] for p in paths if p)
    drop_root = bool(firsts) and firsts.most_common(1)[0][1] >= 0.6 * max(1, sum(1 for p in paths if p))
    root = firsts.most_common(1)[0][0] if firsts else None
    keys: list[str] = []
    for p in paths:
        q = p[1:] if (drop_root and p and p[0] == root) else p
        keys.append(q[0] if q else (keys[-1] if keys else (root or "Intro")))
    return keys


def build_sections(chunks: list, cfg: dict = CFG) -> list[dict]:
    """[{title, chunk_ids, tokens, pages}] in document order. Section structure first, page windows as fallback; tiny
    sections merged into the previous one, huge ones split at chunk boundaries."""
    chunks = sorted(chunks, key=chunk_order)
    keys = section_keys(chunks)
    if len(set(keys)) < cfg["min_distinct_sections"]:
        w = cfg["page_window"]
        p0 = min(min(c.pages or [1]) for c in chunks)
        keys = [f"pp. {p0 + ((min(c.pages or [p0]) - p0) // w) * w}-{p0 + ((min(c.pages or [p0]) - p0) // w) * w + w - 1}"
                for c in chunks]
    groups: list[dict] = []
    for c, k in zip(chunks, keys):
        if groups and groups[-1]["title"] == k:
            groups[-1]["chunks"].append(c)
        else:
            groups.append({"title": k, "chunks": [c]})
    tok = lambda g: sum(c.tokens or 0 for c in g["chunks"])  # noqa: E731
    merged: list[dict] = []
    for g in groups:
        if merged and (tok(g) < cfg["min_section_tokens"] or tok(merged[-1]) < cfg["min_section_tokens"]):
            if g["title"] not in merged[-1]["title"].split(" + "):
                merged[-1]["title"] += " + " + g["title"]
            merged[-1]["chunks"] += g["chunks"]
        else:
            merged.append({"title": g["title"], "chunks": list(g["chunks"])})
    out: list[dict] = []
    for g in merged:
        parts, cur = [], []
        for c in g["chunks"]:
            if cur and sum(x.tokens or 0 for x in cur) + (c.tokens or 0) > cfg["max_section_tokens"]:
                parts.append(cur)
                cur = []
            cur.append(c)
        if cur:
            parts.append(cur)
        for i, p in enumerate(parts):
            out.append({"title": g["title"] + (f" (part {i + 1})" if len(parts) > 1 else ""),
                        "chunk_ids": [c.id for c in p], "tokens": sum(c.tokens or 0 for c in p),
                        "pages": sorted({pg for c in p for pg in (c.pages or [])})})
    return out


def make_batches(sections: list[dict], budget: int) -> list[list[int]]:
    """Greedy packing of consecutive sections (indices) so that the chunk tokens of a batch stay <= budget."""
    batches: list[list[int]] = []
    cur: list[int] = []
    used = 0
    for i, s in enumerate(sections):
        if cur and used + s["tokens"] > budget:
            batches.append(cur)
            cur, used = [], 0
        cur.append(i)
        used += s["tokens"]
    if cur:
        batches.append(cur)
    return batches


# ------------------------------------------------------------------------------------------------ prompts
MAP_SYSTEM = (
    "You summarise parts of a board-game rulebook for a newcomer who speaks Ukrainian and does not know the game.\n"
    "The user sends SECTIONS; each has numbered PASSAGES [k#] of the rulebook (original language). Use ONLY these passages.\n"
    "For every section write a summary of 3-8 SHORT sentences in plain, correct Ukrainian: what this part of the rules is "
    "about, what the player does in it, what it affects or why it matters in play. Explain in your own simple words; do not "
    "copy or calque the rulebook wording. Do not add rules, numbers or advice that the passages do not state.\n"
    "Game terms: write the Ukrainian name; if the rulebook is not Ukrainian, put the original term in parentheses once.\n"
    "EVERY sentence lists the passages it is based on in \"chunks\" (use only the given [k#] ids).\n"
    'Reply with ONE JSON object and nothing else: {"sections": [{"section": int, "summary": [{"text": str, "chunks": ["k1"]}]}]}'
)

REDUCE_COMMON = (
    "You build a GAME MODEL: an understanding of how a board game works, for a newcomer who speaks Ukrainian. The user "
    "sends SUMMARIES of the rulebook sections; every sentence has an id [s#]. Use ONLY these sentences. Do not look for "
    "definitions: SYNTHESISE how the game works from the procedures (what each component, term, status or phase is FOR "
    "and how it interacts with the others, why each phase exists). Plain, correct Ukrainian, short sentences, no invented "
    "rules or numbers. Every statement lists the sentence ids it is based on in \"from\" (only given [s#] ids).\n"
)
REDUCE_OVERVIEW = REDUCE_COMMON + (
    'Reply with ONE JSON object: {"essence": [{"text": str, "from": ["s1"]}] (2-4 sentences: what the game is and how you '
    'win), "turn_flow": [{"step": str, "text": str (1-2 sentences: what happens and WHY this step exists), "from": []}] '
    "(ordered phases/steps of play), "
    '"setup_overview": [{"text": str, "from": []}], "end_and_scoring": [{"text": str, "from": []}], '
    '"common_pitfalls": [{"text": str, "from": []}] (ONLY mistakes or traps the rules themselves state; otherwise [])}'
)
REDUCE_CONCEPTS = REDUCE_COMMON + (
    "List 8-14 KEY CONCEPTS a newcomer meets: components, resources, statuses, phases, special terms. Reply with ONE JSON "
    'object: {"key_concepts": [{"name_as_in_rules": str (the term as written in the rules), "plain_ukrainian_name": str, '
    '"role_in_play": str (1-2 sentences: what it is FOR and how it interacts with other parts), "from": ["s1"]}]}'
)
REPAIR_SYSTEM = (
    "You fix sentences of a Ukrainian board-game explanation. The user sends ITEMS: a sentence, the PROBLEMS found by "
    "checks, and the rulebook PASSAGES it must follow from. Rewrite each sentence in plain, correct Ukrainian so that it "
    "says ONLY what the passages support (translate foreign words; keep a game term in the original language only in "
    "parentheses). If the passages cannot support the sentence, set text to null.\n"
    'Reply with ONE JSON object: {"items": [{"i": int, "text": str|null}]}'
)


def render_map_user(sections: list[dict], idx: list[int], chunks: dict, alias: dict[str, str]) -> str:
    parts = []
    for n, i in enumerate(idx, 1):
        s = sections[i]
        parts.append(f"### SECTION {n}: {s['title']}")
        for cid in s["chunk_ids"]:
            c = chunks[cid]
            parts.append(f"[{alias[cid]}] (p.{','.join(map(str, c.pages or []))}) {SENT_RE.sub(' ', c.text).strip()}")
    return "\n".join(parts)


def est(msgs: list[dict]) -> int:
    from ragrules.llm.router import estimate_tokens
    return estimate_tokens(msgs)


def render_reduce_user(sums: list[dict], max_input: int, system: str) -> tuple[str, dict]:
    """Input of the reduce step built ONLY from verified section summaries. Sentences get ids s1..sn (document order).
    If the input does not fit, the last sentence of the longest section is dropped until it does (recorded)."""
    keep = [[(sid, txt) for sid, txt in zip(s["sentence_ids"], s["texts"])] for s in sums]
    trimmed = 0

    def render() -> str:
        out = []
        for s, items in zip(sums, keep):
            if not items:
                continue
            out.append(f"## {s['title']}")
            out += [f"[{sid}] {t}" for sid, t in items]
        return "\n".join(out)

    while True:
        text = render()
        if est([{"role": "system", "content": system}, {"role": "user", "content": text}]) <= max_input:
            return text, {"trimmed_sentences": trimmed}
        longest = max(range(len(keep)), key=lambda i: len(keep[i]))
        if len(keep[longest]) <= 1:
            return text, {"trimmed_sentences": trimmed, "still_over": True}
        keep[longest].pop()
        trimmed += 1


# ------------------------------------------------------------------------------------------------ checks (no LLM)
def sentences_of(text: str) -> list[str]:
    from ..qa import cite_align as ca
    return [text[a:b].strip() for a, b in ca.split_sentences(text or "") if text[a:b].strip()]


def support_score(sentence: str, source_texts: list[str], embed) -> float | None:
    """Max cosine (bge-m3) between the sentence and (a) every 1-2 sentence window of the sources, (b) every whole source
    chunk, (c) all sources together (a synthesised sentence may combine chunks).  None = nothing to compare with."""
    from ..qa import cite_align as ca
    cands: list[str] = []
    for t in source_texts:
        t = (t or "").strip()
        if not t:
            continue
        sp = ca.split_sentences(t)
        wins = [t[a:b] for a, b in sp] + [t[sp[i][0]:sp[i + 1][1]] for i in range(len(sp) - 1)]
        cands += wins + [t]
    if len(source_texts) > 1:
        cands.append("\n".join(t for t in source_texts if t)[:3000])
    if not cands:
        return None
    v = ca._unit(embed([sentence] + cands))
    return float((v[1:] @ v[0]).max())


def check_sentence(sentence: str, source_texts: list[str], embed, thr: float, lang: str = "uk",
                   trusted: tuple = ()) -> dict:
    """{ok, support, problems:[...]} — language, mixed script, foreign words, support. No LLM."""
    from ..qa import foreign, langcheck
    problems: list[str] = []
    if langcheck.mixed_script_words(sentence):
        problems.append("mixed_script")
    verdict = langcheck.check(sentence, lang)
    if verdict == "wrong":
        problems.append("language_wrong")
    rep = foreign.check(sentence, source_texts, trusted=trusted)
    if rep.leaks:
        problems.append("foreign_words: " + "; ".join(rep.leaks[:5]))
    sc = support_score(sentence, source_texts, embed)
    if sc is not None and sc < thr:
        problems.append(f"unsupported (support {sc:.2f} < {thr:.2f})")
    return {"ok": not problems, "support": None if sc is None else round(sc, 4), "problems": problems}


def verify_units(units: list[dict], texts_of, embed, thr: float, lang: str, trusted: tuple, repair_fn=None) -> dict:
    """units = [{"text", "src": [chunk ids]}]: every sentence is checked against the chunks of its unit; failing ones go to
    ONE repair (repair_fn(fail records) -> {index: text|None}) and are re-checked, else dropped; the unit text is rebuilt
    from the kept sentences (a unit without sentences is dropped). Returns stats."""
    stats = Counter()
    fails: list[dict] = []
    for u in units:
        src_texts = texts_of(u["src"])
        u["sentences"] = []
        for s in sentences_of(u["text"]):
            chk = check_sentence(s, src_texts, embed, thr, lang, trusted)
            rec = {"text": s, "support": chk["support"], "problems": chk["problems"],
                   "status": "supported" if chk["ok"] else "failed", "src": list(u["src"]), "_srct": src_texts}
            u["sentences"].append(rec)
            stats["checked"] += 1
            if chk["ok"]:
                stats["supported"] += 1
            else:
                fails.append(rec)
    if fails:
        repaired = repair_fn(fails) if repair_fn else {}
        n = Counter()
        for i, rec in enumerate(fails):
            new = repaired.get(i)
            if not new or not new.strip():
                rec["status"] = "dropped"
                rec["drop_reason"] = "no_repair"
                n["dropped"] += 1
                continue
            chk = check_sentence(new.strip(), rec["_srct"], embed, thr, lang, trusted)
            if chk["ok"]:
                rec.update(status="repaired", before=rec["text"], text=new.strip(), support=chk["support"], problems=[])
                n["repaired"] += 1
            else:
                rec.update(status="dropped", drop_reason="repair_failed: " + "; ".join(chk["problems"]),
                           rejected=new.strip())
                n["dropped"] += 1
        stats.update(n)
        stats["repair_attempted"] = len(fails)
        for rec in fails:
            for p in rec["problems"]:
                stats["problem:" + p.split(" (")[0].split(":")[0]] += 1
    kept_units = 0
    for u in units:
        kept = [s["text"] for s in u["sentences"] if s["status"] != "dropped"]
        u["text"] = " ".join(kept)
        u["dropped"] = not kept
        kept_units += bool(kept)
        for s in u["sentences"]:
            s.pop("_srct", None)
    stats["units"] = len(units)
    stats["units_kept"] = kept_units
    return dict(stats)



# ------------------------------------------------------------------------------------------------ MAP
def parse_map_reply(obj: dict, n_sections: int, valid_aliases: set[str]) -> dict[int, list[dict]]:
    """{section number (1-based): [{"text", "chunks":[alias,...valid only]}]}; unknown aliases removed."""
    out: dict[int, list[dict]] = {}
    for s in obj.get("sections", []) or []:
        try:
            n = int(s.get("section"))
        except (TypeError, ValueError):
            continue
        if not 1 <= n <= n_sections:
            continue
        items = []
        for it in s.get("summary", []) or []:
            if isinstance(it, str):
                it = {"text": it, "chunks": []}
            t = (it.get("text") or "").strip()
            if t:
                items.append({"text": t, "chunks": [a for a in (it.get("chunks") or []) if a in valid_aliases]})
        out[n] = items
    return out


def attach_missing_sources(items: list[dict], section_aliases: list[str], alias_text: dict[str, str], embed) -> int:
    """A sentence with no (valid) chunk id gets the best-matching chunk of its own section (bge-m3), so that it can be
    verified; the support check afterwards decides whether it stays. Returns how many were attached."""
    from ..qa import cite_align as ca
    n = 0
    for it in items:
        if it["chunks"] or not section_aliases:
            continue
        v = ca._unit(embed([it["text"]] + [alias_text[a] for a in section_aliases]))
        it["chunks"] = [section_aliases[int((v[1:] @ v[0]).argmax())]]
        it["attached"] = True
        n += 1
    return n



# ------------------------------------------------------------------------------------------------ REDUCE
def resolve_from(ids: list, sid2chunks: dict[str, list[str]]) -> list[str]:
    out: list[str] = []
    for s in ids or []:
        for c in sid2chunks.get(str(s), []):
            if c not in out:
                out.append(c)
    return out


def build_model_units(ov: dict, cc: dict, sid2chunks: dict[str, list[str]]) -> tuple[list[dict], list[dict]]:
    """From the two reduce replies: statement units for verification ({kind,text,src,...}) + the list of concept records.
    Statements without resolvable source ids are discarded (reason recorded in 'no_source')."""
    units, discarded = [], []

    def add(kind, text, frm, **extra):
        text = (text or "").strip()
        src = resolve_from(frm, sid2chunks)
        if not text:
            return
        if not src:
            discarded.append({"kind": kind, "text": text, "reason": "no_source"})
            return
        units.append({"kind": kind, "text": text, "src": src, **extra})

    for it in ov.get("essence", []) or []:
        add("essence", it.get("text") if isinstance(it, dict) else it, it.get("from") if isinstance(it, dict) else [])
    for k, it in enumerate(ov.get("turn_flow", []) or [], 1):
        if isinstance(it, dict):
            add("turn_flow", it.get("text"), it.get("from"), step=(it.get("step") or "").strip(), order=k)
    for kind in ("setup_overview", "end_and_scoring", "common_pitfalls"):
        for it in ov.get(kind, []) or []:
            if isinstance(it, dict):
                add(kind, it.get("text"), it.get("from"))
    for it in cc.get("key_concepts", []) or []:
        if isinstance(it, dict) and (it.get("name_as_in_rules") or "").strip():
            add("key_concept", it.get("role_in_play"), it.get("from"), name_as_in_rules=it["name_as_in_rules"].strip(),
                plain_ukrainian_name=(it.get("plain_ukrainian_name") or "").strip())
    return units, discarded


def assemble_model(units: list[dict], chunks: dict) -> dict:
    """Game model JSON from the verified units (dropped units / sentences are gone)."""
    gm = {"essence": [], "turn_flow": [], "key_concepts": [], "setup_overview": [], "end_and_scoring": [],
          "common_pitfalls": []}
    for u in sorted(units, key=lambda x: x.get("order", 0)):
        if u.get("dropped"):
            continue
        k = u["kind"]
        if k == "key_concept":
            body = " ".join(chunks[c].text for c in u["src"] if c in chunks)
            norm = lambda s: re.sub(r"\W+", " ", s.lower()).strip()  # noqa: E731
            gm["key_concepts"].append({"name_as_in_rules": u["name_as_in_rules"],
                                       "plain_ukrainian_name": u["plain_ukrainian_name"], "role_in_play": u["text"],
                                       "source_chunk_ids": u["src"],
                                       "name_in_sources": norm(u["name_as_in_rules"]) in norm(body)})
        elif k == "turn_flow":
            gm["turn_flow"].append({"step": u.get("step", ""), "text": u["text"], "source_chunk_ids": u["src"]})
        else:
            gm[k].append({"text": u["text"], "source_chunk_ids": u["src"]})
    return gm


def retrieval_units(game_key: str, summaries: list[dict], gm: dict) -> list[dict]:
    """One text unit per section summary and per key concept (+ essence / turn-flow steps), each with source chunk ids,
    ready to be embedded (bge-m3) and retrieved next to ordinary chunks in stage 3."""
    out = []
    for i, s in enumerate(summaries, 1):
        if s["texts"]:
            out.append({"unit_id": f"{game_key}:gm:section:{i}", "kind": "section_summary", "title": s["title"],
                        "text": f"{s['title']}. " + " ".join(s["texts"]), "source_chunk_ids": s["chunk_ids_union"]})
    for i, k in enumerate(gm["key_concepts"], 1):
        out.append({"unit_id": f"{game_key}:gm:concept:{i}", "kind": "key_concept", "title": k["name_as_in_rules"],
                    "text": f"{k['name_as_in_rules']} ({k['plain_ukrainian_name']}): {k['role_in_play']}",
                    "source_chunk_ids": k["source_chunk_ids"]})
    for i, t in enumerate(gm["turn_flow"], 1):
        out.append({"unit_id": f"{game_key}:gm:turn:{i}", "kind": "turn_flow_step", "title": t["step"],
                    "text": f"{t['step']}: {t['text']}", "source_chunk_ids": t["source_chunk_ids"]})
    if gm["essence"]:
        out.append({"unit_id": f"{game_key}:gm:essence", "kind": "essence", "title": "essence",
                    "text": " ".join(e["text"] for e in gm["essence"]),
                    "source_chunk_ids": sorted({c for e in gm["essence"] for c in e["source_chunk_ids"]})})
    return out




# ------------------------------------------------------------------------------------------------ LLM steps (injected)
# call(stage, system, user, completion) -> dict   (stage: "map" | "repair" | "reduce_overview" | "reduce_concepts");
# the caller decides the model(s), caps, retries and logging.
def run_map(call, sections, chunks, cfg, embed, log) -> dict[int, list[dict]]:
    """Section index -> list of {"text","chunk_ids","attached"} (raw, unverified). A batch whose reply is not valid JSON
    (e.g. cut off by the completion cap) is split in halves and asked again; a single failing section stays empty."""
    raw: dict[int, list[dict]] = {}

    def one(idx: list[int], label: str) -> None:
        alias = {}
        for i in idx:
            for cid in sections[i]["chunk_ids"]:
                alias[cid] = f"k{len(alias) + 1}"
        back = {a: c for c, a in alias.items()}
        user = render_map_user(sections, idx, chunks, alias)
        log(f"  map batch {label}: {len(idx)} sections, ~{est([{'role': 'user', 'content': user}])} tokens")
        parsed: dict[int, list[dict]] = {}
        try:
            for attempt in range(2):
                obj = call("map", MAP_SYSTEM, user, cfg["map_completion"])
                parsed = parse_map_reply(obj, len(idx), set(back))
                if len(parsed) >= len(idx) or attempt == 1:
                    break
                log(f"    missing sections in reply ({len(parsed)}/{len(idx)}), asking once more")
        except (RuntimeError, ValueError) as e:
            # RuntimeError: invalid JSON twice (cut off); ValueError: the request is over the cap - the batches are packed
            # by the chunks' own token counts, while the cap is checked on the rendered request (Ukrainian text counts
            # higher there; the Mafia rulebook failed on this on 2026-11-21). Both: halve the batch.
            if len(idx) > 1:
                log(f"    {str(e)[:80]}; splitting the batch")
                h = len(idx) // 2
                one(idx[:h], label + "a")
                one(idx[h:], label + "b")
                return
            log(f"    single section failed: {str(e)[:80]}")
        for n, i in enumerate(idx, 1):
            items = parsed.get(n, [])
            sec_alias = [alias[c] for c in sections[i]["chunk_ids"]]
            alias_text = {alias[c]: chunks[c].text for c in sections[i]["chunk_ids"]}
            attach_missing_sources(items, sec_alias, alias_text, embed)
            raw[i] = [{"text": it["text"], "chunk_ids": [back[a] for a in it["chunks"]],
                       "attached": it.get("attached", False)} for it in items]

    batches = make_batches(sections, cfg["batch_chunk_tokens"])
    for bi, idx in enumerate(batches):
        one(idx, f"{bi + 1}/{len(batches)}")
    return dict(sorted(raw.items()))


def make_repair_fn(call, cfg, chunks: dict, log):
    def repair(fails: list[dict]) -> dict[int, str | None]:
        out: dict[int, str | None] = {}
        budget = cfg["request_cap"] - cfg["repair_completion"] - 400
        i = 0
        while i < len(fails):
            batch, parts, used = [], [], 0
            while i < len(fails):
                f = fails[i]
                srcs = [chunks[c].text for c in f["src"] if c in chunks][:3]
                block = (f"### ITEM {len(batch) + 1}\nSENTENCE: {f['text']}\nPROBLEMS: {'; '.join(f['problems'])}\nPASSAGES:\n"
                         + "\n".join("- " + SENT_RE.sub(" ", s)[:1200] for s in srcs))
                t = est([{"role": "user", "content": block}])
                if batch and used + t > budget:
                    break
                batch.append(i)
                parts.append(block)
                used += t
                i += 1
            try:
                obj = call("repair", REPAIR_SYSTEM, "\n".join(parts), cfg["repair_completion"])
            except Exception as e:  # noqa: BLE001
                log(f"    repair batch failed: {str(e)[:120]}")
                continue
            for it in obj.get("items", []) or []:
                try:
                    k = int(it.get("i")) - 1
                except (TypeError, ValueError):
                    continue
                if 0 <= k < len(batch):
                    out[batch[k]] = it.get("text")
        return out
    return repair


def build(call, rows: list, game_title: str, key: str, cfg: dict, embed, log) -> dict:
    """The whole game model of one document from its chunks (`rows`: objects with id, pages, text, tokens, section_path):
    MAP -> VERIFY -> REDUCE -> VERIFY. Returns {game_model, section_summaries, retrieval_units, verification, reduce_inputs,
    sections_plan}. LLM calls only through `call` (see above)."""
    from ..qa import cite_align as ca
    thr = cfg["support_threshold"] if cfg.get("support_threshold") is not None else ca.SUPPORT_THRESHOLD
    chunks = {c.id: c for c in rows}
    sections = build_sections(rows, cfg)
    texts_of = lambda ids: [chunks[c].text for c in ids if c in chunks]  # noqa: E731
    trusted = (game_title,)
    repair = make_repair_fn(call, cfg, chunks, log)

    raw = run_map(call, sections, chunks, cfg, embed, log)
    units = []
    attached = 0
    for i, items in raw.items():
        for it in items:
            attached += bool(it["attached"])
            units.append({"kind": "section_sentence", "section": i, "text": it["text"], "src": it["chunk_ids"],
                          "attached": it["attached"]})
    log(f"  map done: {len(units)} summary statements ({attached} got a source by embedding)")
    vs_map = verify_units(units, texts_of, embed, thr, cfg["lang"], trusted, repair)
    log(f"  verify map: {vs_map}")
    summaries = []
    sid = 0
    sid2chunks: dict[str, list[str]] = {}
    for i, s in enumerate(sections):
        sent = [(u, ss) for u in units if u["section"] == i for ss in u["sentences"] if ss["status"] != "dropped"]
        ids, texts, per = [], [], []
        n_gen = sum(len(u["sentences"]) for u in units if u["section"] == i)
        for u, ss in sent:
            sid += 1
            ids.append(f"s{sid}")
            texts.append(ss["text"])
            sid2chunks[f"s{sid}"] = list(u["src"])
            per.append({"id": f"s{sid}", "text": ss["text"], "source_chunk_ids": list(u["src"]), "support": ss["support"],
                        "status": ss["status"]})
        summaries.append({"title": s["title"], "pages": s["pages"], "chunk_ids": s["chunk_ids"], "sentence_ids": ids,
                          "n_generated": n_gen, "n_dropped": n_gen - len(sent), "texts": texts, "sentences": per,
                          "chunk_ids_union": sorted({c for p in per for c in p["source_chunk_ids"]}) or list(s["chunk_ids"])})

    reduce_stats, replies = {}, {}
    for name, sysmsg in (("overview", REDUCE_OVERVIEW), ("concepts", REDUCE_CONCEPTS)):
        max_in = cfg["request_cap"] - cfg["reduce_completion"] - 80
        user, info = render_reduce_user(summaries, max_in, sysmsg)
        reduce_stats[name] = info | {"input_tokens": est([{"role": "system", "content": sysmsg}, {"role": "user", "content": user}])}
        log(f"  reduce {name}: {reduce_stats[name]}")
        replies[name] = call("reduce_" + name, sysmsg, user, cfg["reduce_completion"])
    munits, discarded = build_model_units(replies["overview"], replies["concepts"], sid2chunks)
    vs_red = verify_units(munits, texts_of, embed, thr, cfg["lang"], trusted, repair)
    log(f"  verify game model: {vs_red}; no_source discarded: {len(discarded)}")
    gm = assemble_model(munits, chunks)
    return {"game_model": gm, "section_summaries": summaries, "retrieval_units": retrieval_units(key, summaries, gm),
            "verification": {"map": vs_map, "reduce": vs_red, "threshold": thr, "no_source_discarded": discarded},
            "reduce_inputs": reduce_stats, "sections_plan": sections, "n_chunks": len(rows), "n_sections": len(sections)}

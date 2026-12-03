"""Hierarchical-RAG variants (experiments/hierarchical_rag.yaml, amendment_1). In the product the default is V3
(Settings.HRAG_VARIANT; "off" disables it) with the artefacts of understanding/store.py (tables chunk_context, game_model);
a game without complete artefacts silently uses the plain path. The variants are assembled here and passed to
generation.answer as `HragLayers`.

  V0  the current system (nothing here is used)
  V1  every chunk is shown with its stage-1 context line (runs/<date>_hrag/contexts/<document_id>.json)
  V2  V1 + game-model units (essence always + the best units for the question by bge-m3 cosine) and the BoardGameGeek data of
      the game as a separate labelled source + the intent-first instruction
  V3  V2 + a hidden "plan" field written before the answer (the model's private plan)

Equal budget: the context tokens of a question are fixed by V0 (v0_tokens = what V0 sends). Context lines, units and the BGG
block are counted INSIDE that number: chunks are dropped from the end of the ranked list until everything fits."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Sequence

import numpy as np

from ragrules.llm.router import estimate_tokens

from . import generation

VARIANTS = ("V1", "V2", "V3")
ASSETS_DIR = Path(__file__).resolve().parents[4] / "runs" / "2026-11-02_hrag"
UNIT_SHARE = 0.20            # at most this share of the V0 context tokens for the units + BGG block (amendment_1)
BLOCK_OVERHEAD = 60          # tokens reserved for the labels of the notes block
MAX_UNITS = 5               # besides the essence unit

_UNIT_CACHE: dict[tuple, tuple[list[dict], np.ndarray]] = {}


def text_cost(text: str) -> int:
    return max(1, estimate_tokens([{"role": "user", "content": text}]) - 6)


def normalise(name: str | None) -> str:
    """Settings value -> "off" or V1/V2/V3 (anything else counts as off: the product path must not break on a typo)."""
    v = (name or "off").strip().upper()
    return v if v in VARIANTS else "off"


def load_contexts(document_id: str | None, root: Path | None = None) -> dict[str, str]:
    p = (root or ASSETS_DIR) / "contexts" / f"{document_id}.json"
    if not document_id or not p.exists():
        return {}
    return {k: v for k, v in json.loads(p.read_text(encoding="utf-8")).items() if isinstance(v, str) and v.strip()}


def units_path(base_document_id: str | None, root: Path | None = None) -> Path | None:
    """game_models/<name>.units.jsonl of the game whose model (game_models/<name>.json) was built for this base document."""
    d = (root or ASSETS_DIR) / "game_models"
    if not base_document_id or not d.exists():
        return None
    for j in sorted(d.glob("*.json")):
        try:
            meta = json.loads(j.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if isinstance(meta, dict) and meta.get("base_document") == base_document_id:
            u = j.with_suffix(".units.jsonl")
            return u if u.exists() else None
    return None


def load_units(base_document_id: str | None, embed: Callable[[list[str]], Any], root: Path | None = None):
    """(units, matrix of L2-normalised bge-m3 vectors) of the game model; ([], empty) if the game has none."""
    p = units_path(base_document_id, root)
    if p is None:
        return [], np.zeros((0, 1))
    key = (str(p), p.stat().st_mtime_ns, id(embed))
    if key not in _UNIT_CACHE:
        units = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
        v = np.asarray(embed([f"{u.get('title', '')}. {u['text']}" for u in units]), dtype=np.float32)
        v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
        _UNIT_CACHE[key] = (units, v)
    return _UNIT_CACHE[key]


def bgg_text(ext: Any) -> str:
    """The BoardGameGeek data as ONE labelled line; "" when there is no confirmed/auto match or no field is known."""
    status = getattr(getattr(ext, "status", None), "value", getattr(ext, "status", None))
    if ext is None or status not in ("auto", "confirmed"):
        return ""
    parts = []
    lo, hi = getattr(ext, "min_players", None), getattr(ext, "max_players", None)
    if lo and hi:
        parts.append(f"players: {lo}" if lo == hi else f"players: {lo}-{hi}")
    elif lo or hi:
        parts.append(f"players: {lo or hi}")
    if getattr(ext, "playing_time", None):
        parts.append(f"playing time: {ext.playing_time} minutes")
    if getattr(ext, "min_age", None):
        parts.append(f"minimum age: {ext.min_age}+")
    if not parts:
        return ""
    return "BoardGameGeek data (from the BoardGameGeek website, NOT from the rulebook, NOT citable; when you use it, name BoardGameGeek): " + "; ".join(parts) + "."


BGG_PAGE = "https://boardgamegeek.com/boardgame/{}"
_BGG_NAME = re.compile(r"boardgamegeek|\bbgg\b|бордгеймгік|бордгеймджік", re.I)


def external_sources(ext: Any, answer: str) -> list[dict]:
    """Which BGG fields (the ones bgg_text put in the prompt) the answer uses: a field counts when one of its values appears
    in the answer as a standalone number; single-digit values (players, age) must stand in the sentence that names the source,
    otherwise any rules sentence with "4 cards" would count. [] when none (-> no ExternalSource in the response)."""
    if not bgg_text(ext) or not answer:
        return []
    named = bool(_BGG_NAME.search(answer))
    num_re = r"(?<![\w.,])\d+(?![\w])"
    nums = {int(x) for x in re.findall(num_re, answer)}
    near = {int(x) for sent in re.split(r"(?<=[.!?])\s+|\n", answer) if _BGG_NAME.search(sent)       # numbers in the sentence
            for x in re.findall(num_re, sent)}                                                         # that names the source
    fields = {"playing_time": [ext.playing_time] if getattr(ext, "playing_time", None) else [],
              "players": sorted({v for v in (getattr(ext, "min_players", None), getattr(ext, "max_players", None)) if v}),
              "min_age": [ext.min_age] if getattr(ext, "min_age", None) else []}
    used = [f for f, vals in fields.items()
            if any(int(v) in (nums if int(v) >= 10 else near) for v in vals)]
    if not used and named:
        used = [f for f, vals in fields.items() if vals]          # named but numbers written in words: all given fields
    if not used:
        return []
    bid = getattr(ext, "bgg_id", None)
    return [{"kind": "bgg", "label": "BoardGameGeek", "url": BGG_PAGE.format(bid) if bid else None, "fields_used": used}]


def pick_units(units: list[dict], vecs: np.ndarray, qvec: np.ndarray, budget: int) -> list[dict]:
    """The essence unit always, then the units most similar to the question while they fit the budget (at most MAX_UNITS)."""
    chosen, used = [], 0
    for u in units:
        if u.get("kind") == "essence" and text_cost("- " + u["text"] + "\n") <= budget:
            chosen.append(u)
            used += text_cost("- " + u["text"] + "\n")
    order = np.argsort(-(vecs @ qvec)) if len(units) else []
    n_extra = 0
    for i in order:
        u = units[int(i)]
        if u.get("kind") == "essence" or n_extra >= MAX_UNITS:
            continue
        c = text_cost("- " + u["text"] + "\n")
        if used + c > budget:
            continue
        chosen.append(u)
        used += c
        n_extra += 1
    return chosen


def notes_block(units: Sequence[dict], bgg: str) -> str:
    parts = []
    if units:
        parts.append("Game notes (short summaries of how the game works, generated from this rulebook; NOT rules text, NOT "
                     "citable):\n" + "\n".join("- " + u["text"].strip() for u in units))
    if bgg:
        parts.append(bgg)
    return "\n\n".join(parts)


def prepare(variant: str, *, game: Any, ext: Any, question: str, chunks: Sequence[Any], v0_tokens: int,
            embed: Callable[[list[str]], Any] | None = None,
            root: Path | None = None, assets: Any = None, use_bgg: bool = True) -> tuple[list[Any], generation.HragLayers | None, dict]:
    """Returns (chunks to send, layers for generation.answer, info for diagnostics). variant "off"/V0 -> unchanged.
    assets: product storage (understanding.store.Assets: contexts(chunk_ids), units_and_vecs(embed)); None -> the run files of
    the experiment (root / ASSETS_DIR). The context tokens never exceed v0_tokens (= what the plain path sends, which fits the
    model's request cap); the units + BGG block take at most UNIT_SHARE of it. use_bgg=False: the BoardGameGeek block is not
    sent (the product sends it only when the question asks for box facts: players, playing time, age; planner.Plan.meta_facts)."""
    variant = normalise(variant)
    chunks = list(chunks)
    if variant == "off":
        return chunks, None, {"variant": "V0", "used_units": [], "fallback_reason": None}
    notes = assets.contexts([c.id for c in chunks]) if assets is not None else load_contexts(game.base_document_id, root)
    notes = {c.id: notes[c.id] for c in chunks if c.id in notes}
    units: list[dict] = []
    bgg = ""
    share = int(UNIT_SHARE * v0_tokens)
    if variant in ("V2", "V3"):
        bgg = bgg_text(ext) if use_bgg else ""
        if bgg and text_cost(bgg) > share:                      # the layers never take more than their share
            bgg = ""
        if embed is None:
            from ..ingest import indexer
            embed = indexer.get_encoder()
        all_units, vecs = assets.units_and_vecs(embed) if assets is not None else load_units(game.base_document_id, embed, root)
        if all_units:
            q = np.asarray(embed([question]), dtype=np.float32)[0]
            q /= max(float(np.linalg.norm(q)), 1e-9)
            units = pick_units(all_units, vecs, q, max(0, share - BLOCK_OVERHEAD - (text_cost(bgg) if bgg else 0)))
    block = notes_block(units, bgg)
    layers_tokens = text_cost(block + "\n\n") if block else 0

    def cost(c):
        return generation.fragment_cost(c, notes.get(c.id))

    dropped: list[str] = []
    while len(chunks) > 1 and sum(cost(c) for c in chunks) + layers_tokens > v0_tokens:
        dropped.append(chunks.pop().id)
    chunk_tokens = sum(cost(c) for c in chunks)
    notes = {c.id: notes[c.id] for c in chunks if c.id in notes}         # notes of the chunks that are kept
    layers = generation.HragLayers(name=variant, notes=notes, block=block, intent_first=variant in ("V2", "V3"),
                                   plan=variant == "V3")
    info = {"variant": variant, "v0_tokens": v0_tokens, "chunk_tokens": chunk_tokens,
            "note_tokens": sum(generation.fragment_cost(c, notes.get(c.id)) - generation.fragment_cost(c) for c in chunks),
            "layers_tokens": layers_tokens, "context_tokens": chunk_tokens + layers_tokens,
            "ratio": round((chunk_tokens + layers_tokens) / max(v0_tokens, 1), 4), "n_chunks": len(chunks),
            "dropped_chunk_ids": dropped, "n_notes": sum(1 for c in chunks if c.id in notes),
            "unit_ids": [u["unit_id"] for u in units], "used_units": [u["unit_id"] for u in units],
            "fallback_reason": None, "bgg": bool(bgg), "no_assets": not notes and not units}
    return chunks, layers, info

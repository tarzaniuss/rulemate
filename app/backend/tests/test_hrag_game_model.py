"""scripts/hrag_game_model.py: batching, reduce input building, verification / repair / drop logic (fake LLM, fake embedding)."""
import importlib.util
import re
import zlib
from types import SimpleNamespace

import numpy as np

from rulesapp.config import REPO_ROOT

SPEC = importlib.util.spec_from_file_location("hrag_gm", REPO_ROOT / "scripts" / "hrag_game_model.py")
H = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(H)


def ch(i, path, pages, tokens=100, text="text"):
    return SimpleNamespace(id=f"d:structural:{i}", section_path=path, pages=pages, tokens=tokens, text=text)


def fake_embed(texts):
    """Bag of lowercase word stems hashed into 64 dims: same words -> high cosine."""
    out = np.zeros((len(texts), 64), dtype="float32")
    for k, t in enumerate(texts):
        for w in re.findall(r"\w+", t.lower()):
            out[k, zlib.crc32(w[:5].encode()) % 64] += 1.0
    return out


def test_sections_follow_structure_and_merge_small():
    chunks = [ch(0, "Title", [1], 300), ch(1, "Title > Setup", [1], 300), ch(2, "Title > Setup > Cards", [2], 300),
              ch(3, "Title > Turn", [2], 40), ch(4, "Title > Turn", [3], 300), ch(5, "Title > End", [4], 300),
              ch(6, "Title > Scoring", [4], 300)]
    secs = H.build_sections(chunks)
    assert secs[0]["title"].startswith("Title") and "Setup" in secs[1]["title"]
    ids = [c for s in secs for c in s["chunk_ids"]]
    assert sorted(ids) == sorted(c.id for c in chunks) and len(ids) == len(set(ids))   # nothing lost or duplicated


def test_big_section_is_split_and_page_fallback():
    chunks = [ch(i, "Root > Big", [1 + i // 2], 500) for i in range(5)] + [ch(5, "Root > Other", [4], 500)]
    secs = H.build_sections(chunks, {**H.CFG, "max_section_tokens": 1200, "min_distinct_sections": 1})
    big = [s for s in secs if s["title"].startswith("Big")]
    assert len(big) == 3 and all(s["tokens"] <= 1200 for s in big)
    flat = [ch(i, None, [i + 1], 200) for i in range(6)]       # no structure at all -> page windows
    secs = H.build_sections(flat)
    assert all(s["title"].startswith("pp.") for s in secs) and sum(len(s["chunk_ids"]) for s in secs) == 6


def test_batches_respect_budget_and_order():
    secs = [{"tokens": t} for t in (900, 800, 700, 1200, 100, 100)]
    b = H.make_batches(secs, 2000)
    assert [i for x in b for i in x] == list(range(6))
    assert all(sum(secs[i]["tokens"] for i in x) <= 2000 or len(x) == 1 for x in b)


def test_reduce_input_is_trimmed_to_fit_and_uses_only_summaries():
    sums = [{"title": f"S{k}", "sentence_ids": [f"s{k}_{j}" for j in range(8)],
             "texts": [f"Речення номер {j} про розділ {k} з довгим текстом для заповнення. " * 2 for j in range(8)]}
            for k in range(6)]
    user, info = H.render_reduce_user(sums, 700, "sys")
    assert info["trimmed_sentences"] > 0
    assert H.est([{"role": "system", "content": "sys"}, {"role": "user", "content": user}]) <= 700
    assert "[s0_0]" in user and "## S5" in user          # every section keeps at least its first sentence
    _, info2 = H.render_reduce_user(sums, 10000, "sys")
    assert info2["trimmed_sentences"] == 0


def test_parse_map_reply_drops_unknown_aliases_and_attaches_best_chunk():
    obj = {"sections": [{"section": 1, "summary": [{"text": "Гравець бере карти.", "chunks": ["k1", "k99"]},
                                                  {"text": "джерела тут про джерела", "chunks": []}]},
                        {"section": 7, "summary": []}]}
    p = H.parse_map_reply(obj, 1, {"k1", "k2"})
    assert list(p) == [1] and p[1][0]["chunks"] == ["k1"] and p[1][1]["chunks"] == []
    texts = {"k1": "dealing cards to players", "k2": "Без джерела тут про джерела"}
    n = H.attach_missing_sources(p[1], ["k1", "k2"], texts, fake_embed)
    assert n == 1 and p[1][1]["chunks"] == ["k2"]


def test_verify_supports_repairs_and_drops():
    src = {"a": "Players draw two cards from the deck at the start of their turn.",
           "b": "The game ends when the last round is finished and points are counted."}
    texts_of = lambda ids: [src[i] for i in ids]  # noqa: E731
    units = [
        {"text": "Players draw cards from the deck at the start of the turn.", "src": ["a"]},        # supported at once
        {"text": "Dragons sleep inside enormous castles beyond mountains.", "src": ["a"]},           # unsupported -> rewritten
        {"text": "Wizards cast spells against orcs during thunderstorms.", "src": ["b"]},            # model gives up -> dropped
        {"text": "Knights ride horses across meadows every morning.", "src": ["b"]},                 # rewrite still bad -> dropped
    ]
    calls = []

    def repair(fails):
        calls.append(len(fails))
        out = {}
        for i, f in enumerate(fails):
            if "Dragons" in f["text"]:
                out[i] = "Players draw two cards from the deck at the start of their turn."
            elif "Wizards" in f["text"]:
                out[i] = None
            else:
                out[i] = "Dragons sleep inside castles."
        return out

    st = H.verify_units(units, texts_of, fake_embed, 0.6, "en", (), repair)
    assert len(calls) == 1                                                   # exactly ONE repair round
    assert st["supported"] >= 1 and st["repaired"] == 1 and st["dropped"] == 2
    assert units[0]["sentences"][0]["status"] == "supported" and not units[0]["dropped"]
    assert units[2]["dropped"] and units[2]["text"] == "" and units[3]["dropped"]
    assert any(s["status"] == "repaired" and s.get("before") for u in units for s in u["sentences"])
    assert st["units_kept"] == 2 and st["units"] == 4


def test_check_sentence_flags_language_mixed_script_and_foreign():
    ok = H.check_sentence("Гравець бере дві карти з колоди.", ["Гравець бере дві карти з колоди."], fake_embed, 0.0)
    assert ok["ok"]
    bad = H.check_sentence("Гравець бере карти з к" + "o" + "лоди.", ["Гравець бере карти з колоди."], fake_embed, 0.0)  # latin o
    assert "mixed_script" in bad["problems"]
    ru = H.check_sentence("Игрок берёт две карты из колоды и кладёт их перед собой, это очень важно для хода.",
                          ["Игрок берёт две карты"], fake_embed, 0.0, "uk")
    assert "language_wrong" in ru["problems"]


def test_units_resolve_sources_and_discard_unsourced():
    sid = {"s1": ["d:structural:1"], "s2": ["d:structural:2", "d:structural:1"]}
    ov = {"essence": [{"text": "Гра про птахів.", "from": ["s1"]}, {"text": "Без джерела.", "from": ["s9"]}],
          "turn_flow": [{"step": "Хід", "text": "Робиш дію.", "from": ["s2"]}], "setup_overview": [], "end_and_scoring": [],
          "common_pitfalls": []}
    cc = {"key_concepts": [{"name_as_in_rules": "Bird", "plain_ukrainian_name": "Птах", "role_in_play": "Дає бали.",
                            "from": ["s1", "s2"]}]}
    units, discarded = H.build_model_units(ov, cc, sid)
    assert [u["kind"] for u in units] == ["essence", "turn_flow", "key_concept"]
    assert units[2]["src"] == ["d:structural:1", "d:structural:2"] and len(discarded) == 1
    chunks = {"d:structural:1": SimpleNamespace(text="A Bird card"), "d:structural:2": SimpleNamespace(text="x")}
    for u in units:
        u["dropped"] = False
    gm = H.assemble_model(units, chunks)
    assert gm["key_concepts"][0]["name_in_sources"] is True and gm["turn_flow"][0]["step"] == "Хід"
    ru = H.retrieval_units("g", [{"title": "T", "texts": ["Речення."], "chunk_ids_union": ["d:structural:1"]}], gm)
    assert {u["kind"] for u in ru} == {"section_summary", "key_concept", "turn_flow_step", "essence"}
    assert all(u["source_chunk_ids"] for u in ru)

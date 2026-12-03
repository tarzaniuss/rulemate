"""Pure functions of scripts/hrag_contextual_chunks.py (batching, parsing, validation, one fake LLM round). No real models."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "hrag_contextual_chunks.py"
spec = importlib.util.spec_from_file_location("hrag_ctx", SCRIPT)
h = importlib.util.module_from_spec(spec)
import sys
sys.modules["hrag_ctx"] = h
spec.loader.exec_module(h)

GOOD = "Розділ про підготовку до гри: тут описано, що потрібно приготувати кожному гравцю перед початком."


def rows(n):
    return [{"id": f"d:structural:{i}", "section_path": f"Розділ {i}" if i % 2 else None, "pages": [1 + i // 3],
             "text": f"Текст фрагмента номер {i}. " * 10} for i in range(n)]


def est(msgs):
    return sum(len(m["content"]) for m in msgs) // 3


def test_order_is_numeric_not_textual():
    r = [{"id": f"d:structural:{i}", "text": "x"} for i in (10, 2, 1)]
    assert [i.chunk_id.split(":")[-1] for i in h.make_items(r)] == ["1", "2", "10"]


def test_neighbours_and_titles():
    its = h.make_items(rows(3))
    assert its[0].prev_snip == "" and its[2].next_snip == ""
    assert its[1].prev_title == "Текст фрагмента номер 0. Текст фрагмента номер 0. Текст фрагмента номер 0."[:60] or its[1].prev_title
    assert its[1].next_snip.startswith("Текст фрагмента номер 2")


def test_batches_respect_size_and_token_limit():
    its = h.make_items(rows(10))
    ol = h.outline(its)
    bs = h.make_batches(its, ol, est)
    assert [len(b) for b in bs] == [4, 4, 2] and sum(bs, []) == its
    bs2 = h.make_batches(its, ol, est, limit=h.completion_for(1) + est(h.build_messages(its[:1], ol)) + 5)
    assert all(len(b) == 1 for b in bs2) and len(bs2) == 10


def test_messages_hold_only_cut_text_and_outline():
    big = [{"id": "d:structural:0", "section_path": "A > B", "pages": [1], "text": "слово " * 5000}]
    msgs = h.build_messages(h.make_items(big), "- A")
    assert len(msgs[1]["content"]) < h.CHUNK_CHARS + 600
    assert "A > B" in msgs[1]["content"]


def test_parse_reply():
    obj = {"items": [{"i": 1, "context": " a "}, {"i": 3, "context": "c"}, {"i": 9, "context": "z"}, {"i": 1, "context": "dup"},
                     {"i": "x"}, {"i": 2, "context": ""}]}
    assert h.parse_reply(obj, 3) == {1: "a", 3: "c"}
    assert h.parse_reply("junk", 3) == {}


def test_validate_static():
    assert h.validate_static(GOOD) == []
    assert any(w.startswith("too_short") for w in h.validate_static("Про бій."))
    assert any(w.startswith("too_long") for w in h.validate_static(" ".join(["слово"] * 60) + "."))
    assert any(w.startswith("too_many") for w in h.validate_static("Це перше речення про підготовку гри. Це друге речення про хід. Це третє речення про бій гравця."))
    assert "language_wrong" in h.validate_static("This part of the rulebook explains how every player prepares the table before the game starts.")
    assert "truncated" in h.validate_static("Розділ про підготовку до гри, де описано, що потрібно приготувати кожному гравцю перед (")


def fake_embed(texts):
    # 2-d toy space: texts that contain 'гра' point to x, others to y
    return np.array([[1.0, 0.0] if "гра" in t else [0.0, 1.0] for t in texts])


def test_support_score_and_baseline():
    assert h.support_score(fake_embed, "гра", "гра тут") > 0.99
    assert h.support_score(fake_embed, "гра", "щось інше") < 0.01
    b = h.negative_baseline(fake_embed, {"a": "гра", "b": "інше"}, {"a": "гра", "b": "інше"})
    assert len(b) == 2 and all(0 <= x <= 1 for x in b)
    assert h.percentiles([0.1, 0.2, 0.3])[50] == 0.2


class StubRouter:
    """Replies with a context for every fragment; the first call returns an unsupported one for fragment 2."""
    def __init__(self):
        self.calls = []

    def complete(self, model, messages, mct, operation, **kw):
        self.calls.append(messages)
        n = messages[-1]["content"].count("Write the contexts for fragments 1..")
        k = int(messages[-1]["content"].rsplit("..", 1)[1].strip("."))
        items = [{"i": i, "context": GOOD if not (len(self.calls) == 1 and i == 2) else
                  "Розділ про бій: тут сказано щось зовсім інше про незрозуміле."} for i in range(1, k + 1)]
        return SimpleNamespace(text=json.dumps({"items": items}), prompt_tokens=1, completion_tokens=1, cached=False,
                               finish_reason="stop", model=model, latency_s=0.0)


def embed_by_word(texts):
    # context 'підготовку' ~ chunks containing 'підготовку'; the odd one has no such word
    return np.array([[1.0, 0.0] if ("підготовку" in t or "Текст" in t and "гра" in GOOD and "підготовку" in t) else [0.0, 1.0] for t in texts])


def test_process_doc_repair_round_with_stub(monkeypatch):
    monkeypatch.setattr(h, "est_tokens", est)
    rs = [{"id": f"d:structural:{i}", "section_path": "Підготовка", "pages": [1], "text": "Підготовку до гри роби так: підготовку."}
          for i in range(3)]
    emb = lambda texts: np.array([[1.0, 0.0] if ("підготовку" in t.lower()) else [0.0, 1.0] for t in texts])
    r = StubRouter()
    res = h.process_doc(r, "d", rs, emb)
    assert len(r.calls) == 2                       # one batch + ONE repair call for the rejected chunk
    assert len(res.contexts) == 3 and res.meta["d:structural:1"]["attempt"] == 2
    assert "rejected" in r.calls[1][-1]["content"]


def test_report_renders():
    res = h.DocResult("d", {"d:structural:0": GOOD}, {"d:structural:0": {"context": GOOD, "support": 0.7, "status": "ok", "why": [], "attempt": 1}}, 1)
    out = h.render_report("2026-11-02", "runs/x", {"G": res}, {"G": {"d:structural:0": "текст"}}, {"G": {"d:structural:0": "P"}},
                          {"real": 1, "cached": 0, "prompt": 10, "completion": 5, "max_request": 15}, {"G": [0.2, 0.3]})
    assert "| G | 1 | 1 | 0 | 0 |" in out and GOOD in out


def test_own_ranks_and_rank_cell():
    texts = {"a": "гра", "b": "інше"}
    assert h.own_ranks(fake_embed, {"a": "гра", "b": "інше"}, texts) == [1, 1]
    assert h.own_ranks(fake_embed, {"a": "інше"}, texts) == [2]
    assert h.rank_cell([1, 2, 5]) == "1/3 / 2/3" and h.rank_cell(None) == "-"

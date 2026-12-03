"""scripts/system_backfill_quote_translations.py: selection, write-back of only the two citation fields, idempotency,
a failed call leaves citations untouched. RULESAPP_LLM=fake (fake transport), test database, no network."""
import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from ragrules.llm.router import Router, TransportResult
from rulesapp import models as m
from rulesapp.db import Base, get_engine
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.fake_llm import fake_transport

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "system_backfill_quote_translations.py"
spec = importlib.util.spec_from_file_location("backfill_qt", SCRIPT)
bf = importlib.util.module_from_spec(spec)
sys.modules["backfill_qt"] = bf          # dataclasses look the module up
spec.loader.exec_module(bf)

P = "t_bfqt_"
SLUG = "t-bfqt-game"
EN, UK = P + "en", P + "uk"


def _clean(s):
    s.execute(text(f"DELETE FROM games WHERE slug='{SLUG}'"))
    s.execute(text(f"DELETE FROM documents WHERE id LIKE '{P}%'"))
    s.commit()


def cit(doc, quote, **kw):
    return {"document_id": doc, "page": 3, "quote": quote, "quote_display": quote, "verified": True,
            "page_match": True, "chunk_id": f"{doc}:structural:0", "kind": "text", "expansion_title": None, **kw}


@pytest.fixture()
def world():
    eng = get_engine()
    Base.metadata.create_all(eng)
    with Session(eng, expire_on_commit=False) as s:
        _clean(s)
        g = m.Game(slug=SLUG, title="T", status=m.GameStatus.ready)
        s.add(g)
        for did, lg in ((EN, "en"), (UK, "uk")):
            s.add(m.Document(id=did, title=did, kind=m.DocKind.standalone, language=lg, status=m.DocStatus.ready, pages=4))
        s.flush()
        conv = m.Conversation(game_id=g.id, documents_key=EN)
        s.add(conv)
        s.flush()
        old = {"citations": [cit(EN, "Each player draws 5 cards."),                       # old: needs a translation
                             cit(UK, "Кожен гравець бере 5 карт."),                        # same language as the answer
                             cit(EN, "Discard 2 cards.", verified=False),                  # unverified: UI hides it
                             cit(EN, "Gain 3 coins.", quote_translation=None, translation_checked=False)],  # rejected
               "refusal": False, "citation_spans": [{"start": 0, "end": 4, "citations": [0]}], "terms": [],
               "timings": {"total_s": 1.0}}
        new = {"citations": [cit(EN, "Take 1 card.", quote_translation="Візьміть 1 карту.", translation_checked=True)]}
        en_msg = {"citations": [cit(EN, "Each player draws 5 cards.")]}               # English answer, English doc
        unk = {"citations": [cit(EN, "Gain 4 coins from the general supply at the end of your turn.", quote_translation="Gain 4 coins from the general supply at the end of your turn.", translation_checked=True)]}
        msgs = [m.Message(conversation_id=conv.id, role=m.MessageRole.user, text="q", lang="uk"),
                m.Message(conversation_id=conv.id, role=m.MessageRole.assistant, text="Відповідь", lang="uk", answer_json=old),
                m.Message(conversation_id=conv.id, role=m.MessageRole.assistant, text="Друга", lang="uk", answer_json=new),
                m.Message(conversation_id=conv.id, role=m.MessageRole.assistant, text="Each one", lang="en", answer_json=en_msg),
                # stored as lang='unknown' but the answer is Ukrainian; an earlier run left a copy of the quote
                m.Message(conversation_id=conv.id, role=m.MessageRole.assistant, text="Отримайте 4 монети", lang="unknown",
                          answer_json=unk)]
        s.add_all(msgs)
        s.commit()
        yield s, g.id, msgs
        s.rollback()
        _clean(s)


def router(tmp_path, fail=False):
    calls = []

    def tr(provider, model, messages, mct, temp, effort, rf):
        calls.append(model)
        if fail:
            return TransportResult(text="not json", prompt_tokens=10, completion_tokens=2, finish_reason="stop")
        return fake_transport(provider, model, messages, mct, temp, effort, rf)

    r = Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/ledger.jsonl", transport=tr, clock=lambda: 0.0,
               sleep=lambda s: None, mode="system")
    return r, calls


def test_selection_only_old_foreign_verified_undecided(world):
    s, gid, msgs = world
    todos = bf.find_todos(s, gid)
    assert [(t.message_id, t.idx, t.lang) for t in todos] == [(msgs[1].id, [0], "uk"), (msgs[4].id, [0], "uk")]
    assert bf.find_todos(s, gid, limit=1)[0].quotes == ["Each player draws 5 cards."]


def test_write_back_only_citation_fields_and_idempotent(world, tmp_path):
    s, gid, msgs = world
    before = copy.deepcopy(msgs[1].answer_json)
    other = copy.deepcopy(msgs[2].answer_json)
    r, calls = router(tmp_path)
    st = bf.run(s, r, bf.find_todos(s, gid))
    assert (st.messages, st.citations, st.translated, st.rejected, st.failed) == (2, 2, 2, 0, 0)
    assert st.calls == 1 == len(calls) and st.prompt_tokens > 0

    s.expire_all()
    after = s.get(m.Message, msgs[1].id).answer_json
    c0 = after["citations"][0]
    assert c0["quote_translation"] == "(fake translation) Each player draws 5 cards." and c0["translation_checked"] is True
    exp = copy.deepcopy(before)
    exp["citations"][0].update(quote_translation=c0["quote_translation"], translation_checked=True)
    assert after == exp                                       # nothing else changed
    assert s.get(m.Message, msgs[2].id).answer_json == other
    assert s.get(m.Message, msgs[4].id).answer_json["citations"][0]["quote_translation"] == "(fake translation) Gain 4 coins from the general supply at the end of your turn."

    assert bf.find_todos(s, gid) == []                        # second run: nothing to do, no calls
    st2 = bf.run(s, r, [])
    assert st2.calls == 0 and len(calls) == 1


def test_failed_call_leaves_citation_untouched(world, tmp_path):
    s, gid, msgs = world
    before = copy.deepcopy(msgs[1].answer_json)
    r, _ = router(tmp_path, fail=True)
    st = bf.run(s, r, bf.find_todos(s, gid))
    assert (st.translated, st.rejected, st.failed) == (0, 0, 2)
    s.expire_all()
    assert s.get(m.Message, msgs[1].id).answer_json == before
    assert len(bf.find_todos(s, gid)) == 2                    # retried on the next run


def test_batches_split_by_count_and_dedupe():
    T = bf.Todo
    todos = [T(1, 7, "uk", [0, 1], ["a", "a"])] + [T(i, 7, "uk", [0], [f"q{i}"]) for i in range(2, 10)] \
        + [T(20, 8, "uk", [0], ["x"])]
    bs = bf.batches(todos)
    assert [(g, len({q for _, _, q in it})) for g, _, it in bs] == [(7, 6), (7, 3), (8, 1)]
    assert sum(len(it) for _, _, it in bs) == 11
    assert json.dumps(bs)  # plain data


def test_undo_same_lang_only_in_given_messages(world):
    s, gid, msgs = world
    bad = copy.deepcopy(msgs[3].answer_json)                 # English answer, English document: no translation wanted
    bad["citations"][0].update(quote_translation="Кожен гравець бере 5 карт.", translation_checked=True)
    msgs[3].answer_json = bad
    s.commit()
    assert bf.undo_same_lang(s, {msgs[1].id}) == 0            # not a message of the backfill: untouched
    assert bf.undo_same_lang(s, {msgs[3].id}, write=False) == 1
    assert bf.undo_same_lang(s, {msgs[3].id}) == 1
    s.expire_all()
    c = s.get(m.Message, msgs[3].id).answer_json["citations"][0]
    assert c["quote_translation"] is None and c["translation_checked"] is None
    assert bf.undo_same_lang(s, {msgs[3].id}) == 0

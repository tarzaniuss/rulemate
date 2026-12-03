"""Sentence-support check of content cards (content/support.py) and the extended quality gate. Fake LLM, hashed bag-of-words
embedder (cosine = word overlap), synthetic cards; no network."""
import json

import pytest

import rulesapp.jobs  # noqa: F401  (import order)

from rulesapp import schemas_api as S
from rulesapp.content import quality, service, support
from rulesapp.qa import langcheck
from test_ask_api import fake_embed, fake_rerank
from test_content import P, db, world  # noqa: F401  (fixtures)
from test_content_quality import GEM, GPT, HEADS, gen, staged

QUOTE = "Introduction text about the goal turn phases"
GOOD = "Introduction text about the goal turn phases."
OFF_TOPIC = "Zzzz 12 qqqq wwww xxxx yyyy vvvv."       # a rule-like claim (has a number) that shares no word with the game; number-free connective text is not judged (is_framing)
IN_GAME = "Components components components components end 1."    # not in QUOTE, but the chunk 'Components ...' covers it


def para(text, quote=QUOTE, heading="Goal"):
    return S.OverviewParagraph(heading=heading, text=text, sources=[S.SourceRef(document_id=P + "base", page=1)],
                               quote=quote)


def ctx(world_, router=None, **kw):
    from rulesapp.content import service as sv
    prov = sv.PROVIDERS
    return support.Ctx(db=kw.pop("db"), router=router, game_id=world_[2], scope=[P + "base"], lang="uk",
                       embed=fake_embed, rerank=fake_rerank, qdrant=prov["qdrant"], threshold=0.5, **kw)


def test_scores_supported_vs_unsupported():
    sc = dict(support.sentence_scores(f"{GOOD} {OFF_TOPIC}", [{"quote": QUOTE}], fake_embed, 0.5))
    assert sc[GOOD] > 0.9 and sc[OFF_TOPIC] < 0.1
    # short sentences and cards without citation text are not judged
    assert support.sentence_scores("Ok.", [{"quote": QUOTE}], fake_embed)[0][1] is None
    assert support.sentence_scores(GOOD, [], fake_embed)[0][1] is None


def test_supported_sentence_kept_no_llm_call(world, db):
    c = S.OverviewContent(paragraphs=[para(GOOD)])
    out, sm = support.check_card("overview", c, ctx(world, db=db))
    assert out.paragraphs[0].text == GOOD and sm.unsupported_before == 0 and sm.dropped == 0 and sm.rewrite_calls == 0
    assert out.support == sm


def test_unsupported_sentence_repaired_by_retrieved_passage(world, db):
    c = S.OverviewContent(paragraphs=[para(f"{GOOD} {IN_GAME}")])
    out, sm = support.check_card("overview", c, ctx(world, db=db))
    p = out.paragraphs[0]
    assert sm.unsupported_before == 1 and sm.repaired_retrieval == 1 and sm.dropped == 0 and sm.rewrite_calls == 0
    assert IN_GAME in p.text and len(p.extra_quotes) == 1 and p.extra_quotes[0].quote.startswith("Components")
    assert len(p.sources) == 2          # the extra citation is also an extra source link


def test_unsupported_rewritten_once_or_dropped(world, db, tmp_path):
    new = "Introduction text about the goal."
    router, calls = staged(tmp_path, {GPT: [json.dumps({"sections": [{"index": 0, "text": new}]})]})
    c = S.OverviewContent(paragraphs=[para(f"{GOOD} {OFF_TOPIC}")])
    out, sm = support.check_card("overview", c, ctx(world, router, db=db, model=GPT))
    assert len(calls) == 1 and out.paragraphs[0].text == new
    assert sm.rewrite_calls == 1 and sm.repaired_rewrite == 1 and sm.dropped == 0
    # the rewrite does not help -> the sentence is dropped, the supported one stays
    router, calls = staged(tmp_path / "b", {GPT: [json.dumps({"sections": [{"index": 0, "text": f"{GOOD} {OFF_TOPIC}"}]})]})
    c = S.OverviewContent(paragraphs=[para(f"{GOOD} {OFF_TOPIC}"), para(GOOD, heading="Other")])
    out, sm = support.check_card("overview", c, ctx(world, router, db=db, model=GPT))
    assert len(calls) == 1 and out.paragraphs[0].text == GOOD and len(out.paragraphs) == 2
    assert sm.dropped == 1 and sm.repaired_retrieval == 0 and sm.dropped_share == pytest.approx(1 / 3, abs=1e-3)


def test_failed_rewrite_drops_and_empty_section_removed(world, db, tmp_path):
    router, calls = staged(tmp_path, {GPT: ["not json"]})
    c = S.ChecklistContent(items=[S.ChecklistItem(text=OFF_TOPIC, document_id=P + "base", page=1, quote=QUOTE),
                                  S.ChecklistItem(text=GOOD, document_id=P + "base", page=1, quote=QUOTE)])
    out, sm = support.check_card("checklist", c, ctx(world, router, db=db, model=GPT))
    assert [i.text for i in out.items] == [GOOD] and sm.dropped == 1 and out.support.dropped == 1


def test_homoglyph_and_langcheck_helpers():
    assert langcheck.mixed_script_words("Меta гри та Zoo map") == ["Меta"]
    assert langcheck.mixed_script_words("Звичайний текст і plain text") == []
    uk = "Гравці по черзі виконують дії та беруть карти з колоди, поки не завершиться гра."
    assert langcheck.check(uk, "uk") == "ok" and langcheck.check(uk.replace("з колоди", "з кoлоди"), "uk") == "unsure"


UK = "Гравці по черзі виконують дії та беруть карти з колоди."


def ov_json(text, n=5, heading=None):
    return json.dumps({"paragraphs": [{"heading": heading or HEADS[i % 5], "text": text, "document_id": P + "base",
                                       "page": 2} for i in range(n)]})


@pytest.fixture()
def checks_on(monkeypatch):
    import sys
    # headings of a Ukrainian card are Ukrainian (English headings would be foreign-word leaks, qa/foreign.py)
    monkeypatch.setattr(sys.modules[__name__], "HEADS", ["Мета гри", "Кінець гри", "Хід гравця", "Що треба знати", "Інші правила"])
    monkeypatch.setattr(quality, "TEXT_CHECKS", True)
    monkeypatch.setattr(support, "ENABLED", False)


@pytest.mark.parametrize("bad", ["Players take turns and place cards from the deck onto the board in front of them.",
                                 "Гравці по черзі виконують дії та беруть карти з колоди поки не завершиться ця довга гра",
                                 "Гравці по черзі виконують дії та беруть карти з кoлоди."])
def test_language_truncation_homoglyph_trigger_retry(world, db, tmp_path, checks_on, bad):
    router, calls = staged(tmp_path, {GPT: [ov_json(bad)], GEM: [ov_json(UK)]})
    key, row = gen(db, router, world[2])
    assert [c[0] for c in calls] == [GPT, GEM] and row.model == GEM
    assert row.json["quality"]["complete"] and row.json["quality"]["retried"]


def test_heading_homoglyph_flagged(world, db, tmp_path, checks_on):
    router, calls = staged(tmp_path, {GPT: [ov_json(UK, heading="Меta гри")], GEM: [ov_json(UK)]})
    key, row = gen(db, router, world[2])
    assert [c[0] for c in calls] == [GPT, GEM] and row.model == GEM


def test_both_attempts_bad_records_problem(world, db, tmp_path, checks_on):
    router, calls = staged(tmp_path, {GPT: [ov_json("Players take turns and place cards from the deck onto the board.")]})
    key, row = gen(db, router, world[2])
    assert len(calls) == 2 and row.json["quality"]["complete"] is False and "language" in row.json["quality"]["problems"]


def test_unsupported_share_over_limit_fails_gate():
    sm = S.ContentSupport(threshold=0.6, sentences=10, dropped=3, dropped_share=0.3)
    c = S.ChecklistContent(items=[S.ChecklistItem(text=UK) for _ in range(8)], support=sm)
    assert quality.text_problems("checklist", c, None) == {"unsupported_share": 0.3}
    c.support = S.ContentSupport(threshold=0.6, sentences=10, dropped=1, dropped_share=0.1)
    assert quality.text_problems("checklist", c, None) == {}


def test_incomplete_regeneration_keeps_previous_complete_row(world, db, tmp_path, checks_on):
    gid = world[2]
    old = S.OverviewContent(paragraphs=[S.OverviewParagraph(heading=HEADS[i % 5], text=UK, sources=[
        S.SourceRef(document_id=P + "base", page=2)]) for i in range(5)])
    from rulesapp import models as m
    db.add(m.Content(game_id=gid, kind=m.ContentKind.overview, cache_key="old-key", lang="uk",
                     json={**old.model_dump(), "quality": {"complete": True, "sections": 5, "attempts": 1}},
                     model="m-old", provider="p", prompt_version="app-overview-v0"))
    db.commit()
    router, calls = staged(tmp_path, {GPT: [ov_json(UK, n=1)], GEM: [ov_json(UK, n=1)]})
    key, row = gen(db, router, gid)
    assert row.cache_key == key != "old-key" and row.prompt_version == "app-overview-v0" and row.model == "m-old"
    assert row.json["quality"]["complete"] and row.json["quality"]["kept_previous"]
    # generation errors also keep the previous row
    db.delete(row)
    db.commit()
    router, calls = staged(tmp_path / "e", {GPT: ["garbage"], GEM: ["garbage"]})
    key, row = gen(db, router, gid)
    assert row.prompt_version == "app-overview-v0"


def test_api_shape_backward_compatible():
    old = {"kind": "overview", "paragraphs": [{"heading": "h", "text": "t", "sources": [{"document_id": "d", "page": 1}]}]}
    r = S.ContentResponse(kind="overview", status="ready", lang="uk", content=S.OverviewContent.model_validate(old))
    d = r.model_dump()
    assert d["content"]["paragraphs"][0]["extra_quotes"] == [] and d["content"]["support"] is None
    assert {"heading", "text", "sources", "quote", "quote_translation", "translation_checked"} <= set(d["content"]["paragraphs"][0])


def test_framing_sentence_not_judged_but_rule_claim_is():
    emb = fake_embed
    cits = [{"quote": "Each player draws 5 cards at the start.", "quote_translation": None}]
    framing = "Ось що варто знати новачку перед початком."
    claim = "Кожен гравець бере 7 карт на початку."
    out = dict(support.sentence_scores(f"{framing} {claim}", cits, emb))
    assert out[framing] is None                     # no number, no term, no overlap: connective text is not judged
    assert out[claim] is not None                   # contains a number: judged
    assert support.is_framing(framing, set()) and not support.is_framing(claim, set())
    assert not support.is_framing("Потім гравець діє за Правилом Дверей.", set())     # game term (capitalised word)

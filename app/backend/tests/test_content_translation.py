"""Quote translations in overview / checklist (like the quiz): accepted, rejected for a changed number, skipped for the
same language, old cached rows (without the fields) still load, request cap. Fake LLM, no network."""
import json

from sqlalchemy import select

from ragrules.llm.router import estimate_tokens
from rulesapp import models as m
from rulesapp import schemas_api as S
from rulesapp.content import checklist, overview, service
from test_ask_api import fake_embed, fake_rerank
from test_content import P, _router_with, db, world  # noqa: F401  (fixtures)

QUOTE = "Objective of the game text about the goal"      # verbatim from the fragment of page 2
GOOD = "Мета гри текст про ціль"


def _ov(tr_list):
    return json.dumps({"paragraphs": [{"heading": "h", "text": "t", "document_id": P + "base", "page": 2,
                                       "quote": QUOTE, "quote_translation": tr} for tr in tr_list]})


def _ck(tr_list):
    return json.dumps({"items": [{"text": f"step {i}", "document_id": P + "base", "page": 2, "quote": QUOTE,
                                  "quote_translation": tr} for i, tr in enumerate(tr_list)]})


def _gen_ov(db, router, gid, lang="uk"):
    return overview.generate_overview(db, router, gid, [], lang, embed=fake_embed, rerank=fake_rerank,
                                      qdrant=service.PROVIDERS["qdrant"])


def _gen_ck(db, router, gid, lang="uk"):
    return checklist.generate_checklist(db, router, gid, [], lang, embed=fake_embed, rerank=fake_rerank,
                                        qdrant=service.PROVIDERS["qdrant"])


def test_versions_bumped():
    assert overview.PROMPT_VERSION == "app-overview-v9" and checklist.PROMPT_VERSION == "app-checklist-v10"


def test_overview_translation_accepted_and_rejected(world, db, tmp_path):
    bad = "Мета гри 7 текст про ціль"                       # a number was added
    router, _ = _router_with(tmp_path, [_ov([GOOD, bad, None])])
    content, _, _ = _gen_ov(db, router, world[2])
    p = content.paragraphs
    assert (p[0].quote, p[0].quote_translation, p[0].translation_checked) == (QUOTE, GOOD, True)
    assert (p[1].quote_translation, p[1].translation_checked) == (None, False) and p[1].quote == QUOTE
    assert (p[2].quote_translation, p[2].translation_checked) == (None, None)


def test_overview_same_language_skips_translation(world, db, tmp_path):
    router, _ = _router_with(tmp_path, [_ov([GOOD])])
    content, _, _ = _gen_ov(db, router, world[2], lang="en")      # the document is in English
    assert content.paragraphs[0].quote == QUOTE
    assert (content.paragraphs[0].quote_translation, content.paragraphs[0].translation_checked) == (None, None)


def test_overview_unverified_quote_has_no_translation(world, db, tmp_path):
    raw = json.dumps({"paragraphs": [{"text": "t", "document_id": P + "base", "page": 2,
                                      "quote": "invented phrase that is nowhere", "quote_translation": GOOD}]})
    router, _ = _router_with(tmp_path, [raw])
    p = _gen_ov(db, router, world[2])[0].paragraphs[0]
    assert p.quote is None and p.quote_translation is None and p.translation_checked is None


def test_checklist_translation_accepted_rejected_skipped(world, db, tmp_path):
    router, _ = _router_with(tmp_path, [_ck([GOOD, "Мета гри 7 текст про ціль", None])])
    items = _gen_ck(db, router, world[2])[0].items
    assert [(i.quote_translation, i.translation_checked) for i in items] == [(GOOD, True), (None, False), (None, None)]
    router, _ = _router_with(tmp_path / "x", [_ck([GOOD])])
    i = _gen_ck(db, router, world[2], lang="en")[0].items[0]
    assert (i.quote_translation, i.translation_checked) == (None, None)


def test_prompts_ask_for_translation_and_fit_cap(world, db):
    chunks, _ = overview.select_fragments(db, world[2], [], embed=fake_embed, rerank=fake_rerank,
                                          qdrant=service.PROVIDERS["qdrant"])
    for mod in (overview, checklist):
        msgs, _ = mod.build_messages(chunks, "uk")
        s = msgs[0]["content"]
        assert "quote_translation" in s and "EXACT in numbers" in s and "Ukrainian" in s
        assert estimate_tokens(msgs) + mod.GUARD_COMPLETION <= 6000
    big = [overview.retrieval.RetrievedChunk(f"c{i}", "d", [i + 1], None, "word " * 900, None, 900) for i in range(10)]
    for mod in (overview, checklist):
        msgs, _ = mod.build_messages(big, "uk")
        assert estimate_tokens(msgs) + mod.GUARD_COMPLETION <= 6000


def test_fake_llm_end_to_end_job(world, db):
    from test_content import run_jobs
    _, c, gid, calls, _ = world
    for kind in ("overview", "checklist"):
        assert c.get(f"/api/games/{gid}/content/{kind}?lang=uk").status_code == 202
    run_jobs()
    for kind, key in (("overview", "paragraphs"), ("checklist", "items")):
        body = c.get(f"/api/games/{gid}/content/{kind}?lang=uk").json()
        rows = body["content"][key]
        good = [r for r in rows if r.get("quote")]
        assert good and all(r["quote_translation"] and r["translation_checked"] is True for r in good)
        assert all(provider != "cerebras" for provider, *_ in calls)
        assert all(estimate_tokens(msgs) + mct <= 16000 for _, _, msgs, mct in calls)


def test_old_cached_rows_without_fields_still_load(world, db):
    old_ov = {"kind": "overview", "paragraphs": [{"heading": "h", "text": "t", "sources": [
        {"document_id": P + "base", "page": 2}], "quote": QUOTE}], "players": None, "duration": None, "age": None}
    old_ck = {"kind": "checklist", "players": None, "document_ids": [P + "base"], "items": [
        {"text": "a", "document_id": P + "base", "page": 2, "has_source": True, "quote": QUOTE}]}
    gid = world[2]
    for kind, js, ver in (("overview", old_ov, "app-overview-v4"), ("checklist", old_ck, "app-checklist-v5")):
        row = m.Content(game_id=gid, kind=m.ContentKind(kind), cache_key=f"old-{kind}", lang="uk", json=js,
                        model="x", provider="y", prompt_version=ver)
        db.add(row)
        db.commit()
        r = service.to_response(row)
        item = (r.content.paragraphs if kind == "overview" else r.content.items)[0]
        assert item.quote == QUOTE and item.quote_translation is None and item.translation_checked is None
    # the new version has another cache key -> old rows are not served, the content is regenerated
    k_new, _ = service.resolve(db, gid, "overview", [], {}, "uk")
    assert service.get_cached(db, k_new) is None
    assert S.OverviewParagraph(text="t").translation_checked is None

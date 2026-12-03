"""BGG matching: pure decisions (fixture XML), DB rules (confirmed/rejected protected), API fields. Fake HTTP only."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from rulesapp import models as m
from rulesapp.bgg import match as M
from rulesapp.bgg import service as svc
from rulesapp.bgg.client import BggFetcher, BudgetExceeded
from rulesapp.db import Base, get_engine
from rulesapp.main import create_app


def thing_xml(*items):
    """item = (id, name, year, lo, hi, time, age, usersrated[, designer, publisher])"""
    body = ""
    for it in items:
        id_, name, year, lo, hi, t, age, ur = it[:8]
        des, pub = (it[8], it[9]) if len(it) > 8 else ("Jane Doe", "Acme Games")
        body += (f'<item type="boardgame" id="{id_}"><thumbnail>http://t/{id_}.jpg</thumbnail><image>http://i/{id_}.jpg</image>'
                 f'<name type="primary" sortindex="1" value="{name}"/><name type="alternate" value="Alt {name}"/>'
                 f'<description>Desc &amp;amp; more&#10;line &lt;br/&gt;</description><yearpublished value="{year}"/>'
                 f'<minplayers value="{lo}"/><maxplayers value="{hi}"/><playingtime value="{t}"/><minage value="{age}"/>'
                 f'<link type="boardgamedesigner" id="1" value="{des}"/><link type="boardgamepublisher" id="2" value="{pub}"/>'
                 f'<statistics page="1"><ratings><usersrated value="{ur}"/><average value="7"/>'
                 f'<ranks><rank type="subtype" name="boardgame" value="12"/></ranks></ratings></statistics></item>')
    return f'<?xml version="1.0"?><items termsofuse="x">{body}</items>'


def search_xml(*items):
    return "<items total='1'>" + "".join(
        f'<item type="boardgame" id="{i}"><name type="primary" value="{n}"/><yearpublished value="{y}"/></item>'
        for i, n, y in items) + "</items>"


def ctx_for(head="", tail="", strict=None, sem=None):
    return {"head": head, "tail": tail, "strict": head if strict is None else strict, "sem": sem or {}}


CREDITS = "Designed by Jane Doe. Published by Acme Games."
FOO = M.parse_thing_xml(thing_xml((1, "Foo", 2016, 2, 4, 30, 8, 5000)))


def test_clean_title():
    assert M.clean_title("Rules UNO Colors Rule Mattel") == "uno"
    assert M.clean_title("Catan Rulebook") == "catan"
    assert M.norm_name("The Witcher: Old World") == M.norm_name("Witcher Old World")


def test_parse_thing_stats_and_credits():
    t = FOO[0]
    assert t["usersrated"] == 5000 and t["rank"] == 12 and t["designers"] == ["Jane Doe"] and t["publishers"] == ["Acme Games"]
    assert "<" not in t["description"] and "\n" not in t["description"]
    long = thing_xml((1, "Foo", 2016, 2, 4, 30, 8, 1)).replace("Desc", "x" * 5000)
    assert len(M.parse_thing_xml(long)[0]["description"]) <= 2000


def test_strict_numbers_ignore_stray_tokens():
    s = M.strict_numbers("For 2 to 5 players. Ages 10 and up. Page 5+ of 8. Costs 4+ coins. 1-4 players.")
    assert s["players"] == [[1, 4], [2, 5]] and s["ages"] == [10]
    assert M.strict_numbers("take 5+ cards, 3-4 cards")["ages"] == []


def test_copyright_year_rules():
    assert M.copyright_years("(c) 2001, 2016 Foo; © 1995 Bar") == [1995, 2001, 2016]
    assert M.year_check([2015], 2016) is None
    assert M.year_check([2010], 2016) == "contradict"
    assert M.year_check([2010, 2017], 2016) == "agree"


def test_credits_accent_insensitive_word_boundary():
    t = {"designers": ["Klaus-Jürgen Wrede", "Uncredited"], "publishers": ["Hans im Glück", "Z-Man Games", "(Self-Published)"]}
    assert M.credits_found(t, "Autor: Klaus-Juergen WREDE?") == ["designer:Klaus-Jürgen Wrede"]
    assert M.credits_found(t, "by KLAUS-JURGEN WREDE, Hans im Gluck") == ["designer:Klaus-Jürgen Wrede", "publisher:Hans im Glück"]
    assert M.credits_found(t, "Wredeman") == []
    assert M.credits_found({"publishers": ["Z-Man Games"]}, "(c) Z-Man") == ["publisher:Z-Man Games"]


def test_split_rule_text_head_tail():
    chunks = [([p], f"page{p}") for p in range(1, 11)]
    s = M.split_rule_text(chunks, 10)
    assert "page1" in s["head"] and "page6" in s["head"] and "page7" not in s["head"] and "page8" in s["head"]
    assert s["tail"].split("\n") == ["page8", "page9", "page10"] and "page4" not in s["strict"] and "page3" in s["strict"]


def test_auto_with_credits_at_end_strongest():
    d = M.decide("Foo Rulebook", FOO, ctx_for(tail=CREDITS, head=CREDITS))
    assert d["status"] == "auto" and d["best"]["corroborations"] == ["credits_end"] and d["canonical"]
    d2 = M.decide("Foo", FOO, ctx_for(head=CREDITS))              # credits only near the start: still a corroboration
    assert d2["status"] == "auto" and d2["best"]["corroborations"] == ["credits"] and d2["confidence"] < d["confidence"]


def test_semantic_and_numeric_corroborate():
    assert M.decide("Foo", FOO, ctx_for(sem={1: 0.8}))["best"]["corroborations"] == ["semantic"]
    assert M.decide("Foo", FOO, ctx_for(sem={1: 0.3}))["status"] == "review"
    d = M.decide("Foo", FOO, ctx_for(head="Players: 2-4 players. Ages 8+."))
    assert d["status"] == "auto" and d["best"]["corroborations"] == ["numeric"]


def test_review_when_nothing_corroborates():
    d = M.decide("Foo", FOO, ctx_for(head="nothing relevant here"))
    assert d["status"] == "review" and "corroboration" in d["reason"]


def test_strong_contradiction_goes_to_review():
    # credits found, but our unambiguous '1-1' style range is disjoint from BGG's 6-8 players and (c) predates the game
    t = M.parse_thing_xml(thing_xml((9, "Foo", 2022, 6, 8, 30, 8, 100)))
    d = M.decide("Foo", t, ctx_for(head=CREDITS + " For 2-4 players. (c) 2010 Acme"))
    assert d["status"] == "review" and set(d["best"]["contradicted"]) == {"players", "year"} and "contradiction" in d["reason"]


def test_wingspan_stray_tokens_do_not_contradict():
    t = M.parse_thing_xml(thing_xml((9, "Foo", 2019, 1, 5, 70, 10, 100)))
    d = M.decide("Foo", t, ctx_for(head=CREDITS + " Place 5+ eggs. Gain 4+ food."))
    assert d["status"] == "auto" and d["best"]["contradicted"] == []


def test_canonical_dominant_vs_ambiguous():
    two = M.parse_thing_xml(thing_xml((1, "Foo", 2008, 2, 4, 30, 8, 10000), (2, "Foo", 2004, 2, 2, 30, 8, 78)))
    d = M.decide("Foo", two, ctx_for(head=CREDITS))
    assert d["status"] == "auto" and d["best"]["id"] == 1
    tie = M.parse_thing_xml(thing_xml((1, "Foo", 2008, 2, 4, 30, 8, 10000), (2, "Foo", 2004, 2, 2, 30, 8, 3000)))
    d = M.decide("Foo", tie, ctx_for(head=CREDITS))
    assert d["status"] == "review" and "canonical" in d["reason"] and len(d["candidates"]) == 2


def test_no_match_weak_and_expansion():
    assert M.decide("Foo", [], ctx_for())["status"] == "no_match"
    w = M.parse_thing_xml(thing_xml((2, "Foo Deluxe Edition", 2016, 2, 4, 30, 8, 10)))
    d = M.decide("Foo Deluxe", w, ctx_for(head=CREDITS))
    assert d["status"] == "no_match" and d["candidates"][0]["name_match"] == "weak"
    x = thing_xml((5, "Foo", 2016, 2, 4, 30, 8, 10)).replace('type="boardgame"', 'type="boardgameexpansion"')
    assert M.decide("Foo", M.parse_thing_xml(x), ctx_for(head=CREDITS))["status"] == "no_match"


def test_custom_needs_two_independent_signals_or_end_credits():
    assert M.decide("Foo", FOO, ctx_for(head=CREDITS), is_custom=True)["status"] == "review"          # one weak signal
    assert M.decide("Foo", FOO, ctx_for(head=CREDITS, sem={1: 0.9}), is_custom=True)["status"] == "auto"
    assert M.decide("Foo", FOO, ctx_for(head=CREDITS, tail=CREDITS), is_custom=True)["status"] == "auto"


# ---------------- fetcher / DB ----------------

class Net:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, method, url, params, headers, body, *a, **k):
        assert headers["Authorization"] == "Bearer tok"
        kind = url.rsplit("/", 1)[1]
        self.calls.append((kind, dict(params)))
        return 200, self.routes[(kind, params.get("query") or params.get("id"), params.get("exact"))], {}


def fetcher(tmp_path, routes, **kw):
    net = Net(routes)
    return BggFetcher(token="tok", transport=net, cache_dir=tmp_path / "c", min_interval_s=0, count_file=tmp_path / "n.json",
                      sleep=lambda s: None, **kw), net


@pytest.fixture()
def db():
    eng = get_engine()
    Base.metadata.create_all(eng)
    with Session(eng, expire_on_commit=False) as s:
        def clean():
            s.execute(text("DELETE FROM games WHERE slug LIKE 'tbgg-%'"))
            s.execute(text("DELETE FROM documents WHERE id LIKE 'tbgg-%'"))
            s.commit()
        clean()
        yield s
        s.rollback()
        clean()


def mk_game(db, slug="tbgg-foo", title="Foo Rulebook", src="http://x/a.pdf", chunk="Foo. " + CREDITS):
    d = m.Document(id=slug + "-doc", title=title, pages=5, source_url=src)
    g = m.Game(slug=slug, title=title, base_document_id=d.id)
    db.add(d)
    db.flush()
    db.add(g)
    db.add(m.Chunk(id=slug + "-c1", document_id=d.id, method="structural", pages=[5], text=chunk))
    db.commit()
    return g


ROUTES = {("search", "foo", "1"): search_xml((1, "Foo", 2016)),
          ("thing", "1", None): thing_xml((1, "Foo", 2016, 2, 4, 30, 8, 5000))}


def test_match_writes_row_and_uses_stats(db, tmp_path):
    g = mk_game(db)
    routes = {("search", "foo", "1"): search_xml((1, "Foo", 2016)), ("thing", "1", None): thing_xml((1, "Foo", 2016, 2, 4, 30, 8, 5000))}
    f, net = fetcher(tmp_path, routes)
    r = svc.match_game(db, g, f, embed=False)
    assert r.status == m.ExternalStatus.auto and r.bgg_id == 1 and r.thumbnail_url == "http://t/1.jpg"
    assert net.calls[-1] == ("thing", {"id": "1", "stats": "1"}) and r.signals["candidates"][0]["credits_end"]
    n = len(net.calls)
    svc.match_game(db, g, f, embed=False)          # re-evaluated, but responses come from the disk cache
    assert len(net.calls) == n


def test_fallback_to_non_exact_and_no_match(db, tmp_path):
    g = mk_game(db)
    f, net = fetcher(tmp_path, {("search", "foo", "1"): search_xml(), ("search", "foo", None): search_xml()})
    r = svc.match_game(db, g, f, embed=False)
    assert r.status == m.ExternalStatus.review and r.bgg_id is None and r.signals["decision"] == "no_match"
    assert [c[0] for c in net.calls] == ["search", "search"]
    assert "No BGG match" in svc.review_sheet(db)


def test_custom_auto_only_with_two_signals(db, tmp_path):
    g = mk_game(db, slug="tbgg-up", src="local:upload", chunk="Foo. " + CREDITS)
    f, _ = fetcher(tmp_path, ROUTES)
    r = svc.match_game(db, g, f, embed=lambda ts: [[1.0, 0.0]] + [[1.0, 0.0]] * (len(ts) - 1))   # semantic 1.0 + credits
    assert r.status == m.ExternalStatus.auto
    g2 = mk_game(db, slug="tbgg-up2", title="Foo", src="local:upload", chunk="Foo. Designed by Jane Doe.")
    assert svc.match_game(db, g2, f, embed=False).status == m.ExternalStatus.review


def test_confirmed_never_overwritten_and_rejected_kept(db, tmp_path):
    g = mk_game(db)
    other = {**ROUTES, ("thing", "7", None): thing_xml((7, "Foo Two", 2020, 1, 2, 10, 12, 1))}
    f, net = fetcher(tmp_path, other)
    svc.match_game(db, g, f, embed=False)
    r = svc.confirm(db, g.id, 7, f)
    assert r.status == m.ExternalStatus.confirmed and r.bgg_id == 7
    r = svc.match_game(db, g, f, force=True, embed=False)        # force refreshes metadata only
    assert r.status == m.ExternalStatus.confirmed and r.bgg_id == 7 and r.bgg_name == "Foo Two"
    r = svc.match_game(db, g, f, embed=False)
    assert r.bgg_id == 7
    svc.reject(db, g.id)
    assert svc.match_game(db, g, f, force=True, embed=False).status == m.ExternalStatus.rejected


def test_auto_row_is_reevaluated(db, tmp_path):
    g = mk_game(db)
    f, _ = fetcher(tmp_path, ROUTES)
    r = svc.match_game(db, g, f, embed=False)
    assert r.status == m.ExternalStatus.auto
    db.get(m.Chunk, "tbgg-foo-c1").text = "nothing"
    db.commit()
    assert svc.match_game(db, g, f, embed=False).status == m.ExternalStatus.review


def test_budget(db, tmp_path):
    g = mk_game(db)
    f, _ = fetcher(tmp_path, ROUTES, max_requests_per_day=1)
    with pytest.raises(BudgetExceeded):
        svc.match_game(db, g, f, embed=False)


def test_review_sheet_only_real_review(db, tmp_path):
    g = mk_game(db, chunk="nothing here")
    f, _ = fetcher(tmp_path, ROUTES)
    svc.match_game(db, g, f, embed=False)
    sheet = svc.review_sheet(db)
    assert "Foo Rulebook" in sheet and "https://boardgamegeek.com/boardgame/1" in sheet and "corroboration" in sheet
    g2 = mk_game(db, slug="tbgg-ok")
    svc.match_game(db, g2, f, embed=False)
    assert "tbgg-ok" not in svc.review_sheet(db)


# ---------------- API ----------------

def test_api_fields_only_for_auto_confirmed(db, tmp_path):
    g = mk_game(db)
    f, _ = fetcher(tmp_path, ROUTES)
    client = TestClient(create_app())
    row = svc.match_game(db, g, f, embed=False)

    def card():
        return client.get(f"/api/games/{g.id}").json(), next(x for x in client.get("/api/games").json() if x["game_id"] == g.id)

    c, li = card()
    assert c["bgg_status"] == "auto" and c["cover_url"] == "http://i/1.jpg" and c["cover_thumb_url"] == "http://t/1.jpg"
    assert (c["min_players"], c["max_players"], c["playing_time"], c["min_age"]) == (2, 4, 30, 8)
    assert c["bgg_url"].endswith("/boardgame/1") and li["cover_thumb_url"] == "http://t/1.jpg"
    for st in (m.ExternalStatus.rejected, m.ExternalStatus.review):
        row.status = st
        db.commit()
        c, li = card()
        assert c["cover_url"] is None and c["bgg_status"] is None and c["bgg_url"] is None and li["cover_url"] is None
    row.status = m.ExternalStatus.confirmed
    db.commit()
    assert card()[0]["bgg_status"] == "confirmed"


# ---------------- automatic match at the end of game preparation (ingest/pipeline._bgg_stage) ----------------

@pytest.fixture()
def bgg_on(monkeypatch):
    from rulesapp.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "BGG_API_TOKEN", "tok")
    monkeypatch.setattr(s, "BGG_AUTO_MATCH", True)
    return s


def _factory():
    from sqlalchemy.orm import sessionmaker
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def _ready(db, g):
    g.status = m.GameStatus.ready
    db.commit()
    return g


def _ext(game_id):
    with _factory()() as s:
        from sqlalchemy import select
        return s.scalars(select(m.GameExternal).where(m.GameExternal.game_id == game_id)).first()


def test_stage_writes_auto_row(db, tmp_path, bgg_on):
    from rulesapp.ingest import pipeline
    g = _ready(db, mk_game(db))
    f, net = fetcher(tmp_path, ROUTES)
    pipeline._bgg_stage(_factory(), g.id, fetcher_factory=lambda: f, embed=False)
    r = _ext(g.id)
    assert r is not None and r.status == m.ExternalStatus.auto and r.bgg_id == 1 and r.thumbnail_url == "http://t/1.jpg"
    assert net.calls


@pytest.mark.parametrize("token, on", [("", True), ("tok", False)])
def test_stage_does_nothing_without_token_or_switch(db, tmp_path, monkeypatch, token, on):
    from rulesapp.config import get_settings
    from rulesapp.ingest import pipeline
    monkeypatch.setattr(get_settings(), "BGG_API_TOKEN", token)
    monkeypatch.setattr(get_settings(), "BGG_AUTO_MATCH", on)
    g = _ready(db, mk_game(db))
    made = []
    pipeline._bgg_stage(_factory(), g.id, fetcher_factory=lambda: made.append(1), embed=False)
    assert made == [] and _ext(g.id) is None


def test_stage_skips_game_not_ready(db, tmp_path, bgg_on):
    from rulesapp.ingest import pipeline
    g = mk_game(db)
    g.status = m.GameStatus.preparing
    db.commit()
    f, net = fetcher(tmp_path, ROUTES)
    pipeline._bgg_stage(_factory(), g.id, fetcher_factory=lambda: f, embed=False)
    assert net.calls == [] and _ext(g.id) is None


@pytest.mark.parametrize("budget", [True, False])
def test_stage_errors_never_fail_the_game(db, tmp_path, bgg_on, budget):
    from rulesapp.ingest import pipeline
    g = _ready(db, mk_game(db))
    if budget:
        f, _ = fetcher(tmp_path, ROUTES, max_requests_per_day=0)     # BudgetExceeded on the first request

        def make():
            return f
    else:
        def make():
            raise RuntimeError("network down")
    pipeline._bgg_stage(_factory(), g.id, fetcher_factory=make, embed=False)    # must not raise
    db.refresh(g)
    assert g.status == m.GameStatus.ready and _ext(g.id) is None


def test_stage_keeps_confirmed_and_rejected(db, tmp_path, bgg_on):
    from rulesapp.ingest import pipeline
    g = _ready(db, mk_game(db))
    other = {**ROUTES, ("thing", "7", None): thing_xml((7, "Foo Two", 2020, 1, 2, 10, 12, 1))}
    f, net = fetcher(tmp_path, other)
    svc.confirm(db, g.id, 7, f)
    n = len(net.calls)
    pipeline._bgg_stage(_factory(), g.id, fetcher_factory=lambda: f, embed=False)
    r = _ext(g.id)
    assert r.status == m.ExternalStatus.confirmed and r.bgg_id == 7 and len(net.calls) == n
    svc.reject(db, g.id)
    pipeline._bgg_stage(_factory(), g.id, fetcher_factory=lambda: f, embed=False)
    r = _ext(g.id)
    assert r.status == m.ExternalStatus.rejected and len(net.calls) == n


def test_prepare_handler_runs_bgg_stage_after_understanding():
    import inspect
    from rulesapp.ingest import pipeline
    src = inspect.getsource(pipeline.prepare_game_handler)
    assert src.index("_queue_understanding(") < src.index("_bgg_stage(") < src.index("_figdesc_stage(")

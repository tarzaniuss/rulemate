"""select_context (pure selection part of ask) with faked components: branches and bridge skipping."""
from types import SimpleNamespace as NS

from rulesapp.qa import autodocs, general, retrieval, sections, service, terms


def _chunk(i, tok=100):
    return retrieval.RetrievedChunk(i, "d", [1], "SETUP > a", "text " + i, 1.0, tok)


def _patch(monkeypatch, calls):
    monkeypatch.setattr(terms, "load_memory", lambda db, g, l: {})
    monkeypatch.setattr(general, "part_anchors", lambda db, b, budget, cost=None: ([_chunk("anchor")], {"anchor": "goal"}))
    monkeypatch.setattr(general, "merge_with_anchors", lambda a, c, *x, **k: list(a) + list(c))
    monkeypatch.setattr(sections, "expand", lambda db, ch, b, **k: list(ch) + [_chunk("neighbour")])
    monkeypatch.setattr(autodocs, "find_named", lambda *a, **k: [])
    monkeypatch.setattr(general, "sequence_seeds", lambda *a, **k: [])
    monkeypatch.setattr(retrieval, "scope_for", lambda *a, **k: ["d"])
    monkeypatch.setattr(terms, "doc_language_mismatch", lambda *a, **k: "en")
    monkeypatch.setattr(terms, "search_terms", lambda *a, **k: calls.append("bridge") or ["orig"])

    def retr(db, g, docs, q, **k):
        calls.append(("retrieve", k["budget_tokens"]))
        return retrieval.RetrievalResult([_chunk("r1")], "en", ["d"], "dense")
    monkeypatch.setattr(retrieval, "retrieve", retr)
    monkeypatch.setattr(retrieval, "retrieve_multi", lambda *a, **k: calls.append("multi") or
                        retrieval.RetrievalResult([_chunk("m1")], "en", ["d"], "dense"))


GAME = NS(id=1, base_document_id="d")


def test_plain_branch(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    s = service.select_context(None, None, GAME, "How many cards in hand?", "How many cards in hand?", [], "en")
    assert [c.id for c in s.res.chunks] == ["r1"]
    assert not (s.is_general or s.is_term or s.is_seq)
    assert calls == [("retrieve", general.CONTEXT_BUDGET)]


def test_general_branch_anchors_and_expand(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    s = service.select_context(None, None, GAME, "How to play?", "How to play?", [], "en")
    assert s.is_general and s.is_seq
    assert [c.id for c in s.res.chunks] == ["anchor", "r1", "neighbour"]
    assert len(calls) == 1 and calls[0][0] == "retrieve" and 0 < calls[0][1] < 6000 - 1600   # the room left after the anchors


def test_term_bridge_skipped(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    monkeypatch.setattr(terms, "detect_term_question", lambda q: "garden")
    s = service.select_context(None, None, GAME, "Що таке garden?", "Що таке garden?", [], "uk", bridge=False)
    assert s.is_term and s.term_bridge_skipped and "bridge" not in calls and calls == [("retrieve", general.CONTEXT_BUDGET)]
    calls.clear()
    s = service.select_context(None, None, GAME, "Що таке garden?", "Що таке garden?", [], "uk")
    assert calls == ["bridge", "multi"] and not s.term_bridge_skipped


def test_long_chatty_general_question_routed_by_meaning(monkeypatch):
    """11 words: the old word cap (9) said 'plain'; the routing embedder (stub) says 'general'."""
    from rulesapp.qa import routing
    calls = []
    _patch(monkeypatch, calls)
    q = "Ні разу не грав в цю гру. поясни зрозумілою мовою основні правила"
    s = service.select_context(None, None, GAME, q, q, [], "uk")
    assert s.is_general and s.route_detail["source"] == "rules_uncapped"   # no embedder: patterns without the word cap
    q = "Ми купили цю штуку вчора і нікому з нас не зрозуміло що тут до чого"
    s = service.select_context(None, None, GAME, q, q, [], "uk")
    assert not s.is_general and s.route == "specific"
    monkeypatch.setattr(routing, "classify_detail", lambda text, emb=None: {"class": "general" if emb else "specific"})
    s = service.select_context(None, None, GAME, q, q, [], "uk", route_embed=lambda t: None)
    assert s.is_general and s.is_seq and s.route == "general" and s.anchor_parts == {"anchor": "goal"}


def test_setup_route_sets_sequence_flag(monkeypatch):
    from rulesapp.qa import routing
    calls = []
    _patch(monkeypatch, calls)
    monkeypatch.setattr(routing, "classify_detail", lambda text, emb=None: {"class": "turn"})
    monkeypatch.setattr(service.generation, "context_budget", lambda *a, **k: 3000)
    s = service.select_context(None, None, GAME, "x y z", "x y z", [], "uk", route_embed=lambda t: None)
    assert s.is_seq_q and s.is_seq and not s.is_general and s.route == "turn"

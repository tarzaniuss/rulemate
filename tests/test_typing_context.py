import json

from ragrules.enrich import typing_context as tc
from ragrules.llm.router import LLMResponse, Router, TransportResult
from ragrules.schemas import Block, Chunk, Document


def blk(i, text, region="text", sp=None, page=1, level=None):
    return Block(id=f"d:{i}", document_id="d", page=page, bbox=(0, i * 10, 100, i * 10 + 9), text=text,
                 region=region, header_level=level, section_path=sp or [], parser="t", order=i)


def rt(text, region="text", sp=None, feats=None):
    return tc.rule_type_block(blk(1, text, region, sp), feats)


def test_rule_sidebar_region_and_fill():
    assert rt("Tip", region="sidebar") == ("sidebar", "sidebar_region")
    f = {"fill_color": (250, 208, 205), "fill_common": False}
    assert rt("This is a framed box with enough words", feats=f) == ("sidebar", "sidebar_fill")
    assert rt("Too short box", feats=f) is None                      # < 6 words
    assert rt("This is a framed box with enough words", feats={**f, "fill_common": True}) is None


def test_rule_example():
    for t in ("Example: Anna plays a card.", "For example, you draw 2.", "e.g. a road", "Eg. a city", "Examples"):
        assert rt(t) == ("example", "example_prefix"), t
    assert rt("An example is below that is long") is None


def test_rule_reference():
    assert rt("See page 12.") == ("reference", "reference_only")
    assert rt("(See Appendix B)") == ("reference", "reference_only")
    assert rt("You may trade, see page 12 for details of trading rules here") is None


def test_rule_sections():
    assert rt("Take 3 cards.", sp=["Game Setup"]) == ("setup", "section_setup")
    assert rt("x y", sp=["Preparation"]) == ("setup", "section_setup")
    assert rt("x y", sp=["Final Scoring"]) == ("end_game", "section_end_game")
    assert rt("x y", sp=["End of the Game"]) == ("end_game", "section_end_game")
    assert rt("x y", sp=["Game End"]) == ("end_game", "section_end_game")
    assert rt("x y", sp=["Scoring"]) == ("scoring", "section_scoring")
    assert rt("x y", sp=["Setup", "Scoring"]) == ("scoring", "section_scoring")     # deepest wins
    assert rt("x y", sp=["Setup", "Turn"]) == ("setup", "section_setup")            # inherited from parent
    assert rt("x y", sp=["The one long heading that talks about setup of everything"]) is None  # > 8 words
    assert rt("Place the road.", sp=["Building"]) is None


def test_exception_hint_only_hint():
    assert tc.exception_hint("However, you may not do that.")
    assert tc.exception_hint("You move. Unless the road is blocked, nothing happens.")
    assert tc.exception_hint("Note: this differs.")
    assert not tc.exception_hint("Players do not move however they like".replace("however", "how"))
    assert rt("However, you may not do that.") is None                 # never final


def test_rule_share_and_stats():
    bl = [blk(0, "Example: x"), blk(1, "Take cards.", sp=["Setup"]), blk(2, "Plain rule text here."),
          blk(3, "Title", region="title", level=1), blk(4, "pic", region="picture")]
    typed, batches = tc.plan_typing(bl, {b.id: b.section_path for b in bl})
    assert set(typed) == {"d:0", "d:1"}                                  # title/picture not typed
    assert sum(len(p) for _, p in batches) == 1
    types = dict(typed)
    types["d:2"] = ("rule", "llm", None)
    st = tc.enrich_stats(types)
    assert st["blocks_typed"] == 3 and st["rule_share"] == round(2 / 3, 4)
    assert st["by_rule_id"] == {"example_prefix": 1, "section_setup": 1}


def test_parse_json_obj():
    assert tc.parse_json_obj('```json\n{"b0": "rule"}\n```') == {"b0": "rule"}
    assert tc.parse_json_obj('Here: {"b0": "example"} done') == {"b0": "example"}
    assert tc.parse_json_obj("garbage") == {}
    assert tc.parse_json_obj("[1,2]") == {}


class FakeRouter:
    def __init__(self, answer_fn):
        self.calls = []
        self.answer_fn = answer_fn

    def model_for(self, role):
        return "fake"

    def complete(self, model, messages, max_completion_tokens, operation, **kw):
        self.calls.append((messages, max_completion_tokens, operation, kw))
        return LLMResponse(text=self.answer_fn(messages), model=model, provider="p", prompt_tokens=1,
                           completion_tokens=1, latency_s=0.0)


def typing_answer(messages):
    ids = [ln.split(":")[0].split()[0] for ln in messages[1]["content"].splitlines()[2:]]
    return "```json\n" + json.dumps({i: "exception" for i in ids}) + "\n```"


def test_type_blocks_batches_under_6k_and_resume(tmp_path):
    bl = [blk(i, " ".join(f"word{j}" for j in range(200)), sp=["Movement"]) for i in range(40)]
    paths = {b.id: ["Movement"] for b in bl}
    r = FakeRouter(typing_answer)
    store = tmp_path / "s.json"
    out = tc.type_blocks(bl, r, paths, store_path=store)
    assert len(r.calls) > 1                                              # 40 x 60 words do not fit in one request
    for msgs, mct, op, kw in r.calls:
        assert mct == tc.TYPING_MCT and op == tc.OP_TYPING and kw["reasoning_effort"] == "low"
        assert tc._est(msgs) + mct <= 6000
    assert all(v == ("exception", "llm", None) for v in out.values()) and len(out) == 40
    r2 = FakeRouter(typing_answer)
    out2 = tc.type_blocks(bl, r2, paths, store_path=store)
    assert r2.calls == [] and out2 == out                                # resume: no calls


def test_type_blocks_invalid_answer_defaults():
    bl = [blk(0, "Some rule text."), blk(1, "More rule text.")]
    r = FakeRouter(lambda m: '{"b0": "banana"}')
    out = tc.type_blocks(bl, r, {b.id: [] for b in bl})
    assert out["d:0"] == ("rule", "default", None) and out["d:1"] == ("rule", "default", None)


def test_with_real_router_guard(tmp_path):
    """Real Router with a fake transport: the 6K guard never fires for packed requests."""
    def transport(provider, model, messages, mct, temp, effort, rf):
        return TransportResult(text='{"b0": "rule"}', prompt_tokens=10, completion_tokens=5)

    router = Router(cache_dir=tmp_path / "c", ledger_path=tmp_path / "l.jsonl", transport=transport,
                    sleep=lambda s: None)
    bl = [blk(i, " ".join(f"w{i}x{j}" for j in range(300)), sp=["S"]) for i in range(100)]
    tc.type_blocks(bl, router, {b.id: ["S"] for b in bl})
    st = tc.enrich_stats({}, tmp_path / "l.jsonl")
    assert st["tokens_typing"]["requests"] > 1 and st["tokens_typing"]["total"] == 15 * st["tokens_typing"]["requests"]


def mkchunk(i, sp, text="Some chunk text"):
    return Chunk(id=f"d:s:{i}", document_id="d", method="s", block_ids=[], pages=[1], section_path=sp, text=text)


DOC = Document(id="d", game="Catan", title="Catan Rulebook", kind="standalone", language="en",
               source_url="x", sha256="0", pages=1)


def test_context_none_path_and_embed_text():
    ch = [mkchunk(0, ["Trade", "Maritime"]), mkchunk(1, [])]
    tc.contextualize(ch, "none")
    assert ch[0].context is None and tc.embed_text(ch[0]) == "Some chunk text"
    tc.contextualize(ch, "path", doc=DOC)
    assert ch[0].context == "Game: Catan. Document: Catan Rulebook. Section: Trade › Maritime"
    assert ch[1].context.endswith("Section: -")
    assert tc.embed_text(ch[0]) == ch[0].context + "\nSome chunk text"
    tc.contextualize(ch, "path", doc=DOC, lang="uk")
    assert ch[0].context.startswith("Гра: Catan. Документ:") and "Розділ: Trade › Maritime" in ch[0].context


def test_context_llm_per_section_resume(tmp_path):
    ch = [mkchunk(0, ["A"]), mkchunk(1, ["A"]), mkchunk(2, ["B"])]

    def ans(messages):
        ids = [ln.split(":")[0] for ln in messages[1]["content"].splitlines() if ln.startswith("c")]
        return json.dumps({i: f"ctx {i}" for i in ids})

    r = FakeRouter(ans)
    store = tmp_path / "c.json"
    tc.contextualize(ch, "llm", r, DOC, store_path=store)
    assert len(r.calls) == 2                                             # one request per section
    assert [c.context for c in ch] == ["ctx c0", "ctx c1", "ctx c0"]
    for msgs, mct, op, kw in r.calls:
        assert op == tc.OP_CTX and tc._est(msgs) + mct <= 6000
    r2 = FakeRouter(ans)
    tc.contextualize(ch, "llm", r2, DOC, store_path=store)
    assert r2.calls == []


def test_context_llm_big_section_splits():
    ch = [mkchunk(i, ["Big"], " ".join(["w"] * 400)) for i in range(60)]
    plans = tc.plan_context(ch, DOC)
    assert len(plans) > 1
    for h, part in plans:
        assert tc._est(tc._ctx_messages(h, part)) + tc.CTX_MCT <= 6000


def test_ledger_tokens(tmp_path):
    p = tmp_path / "l.jsonl"
    rows = [{"operation": tc.OP_TYPING, "prompt_tokens": 100, "completion_tokens": 20, "reasoning_tokens": 5,
             "latency_s": 1.5, "ts": "2026-01-02"},
            {"operation": tc.OP_TYPING, "prompt_tokens": 100, "completion_tokens": 20, "from_cache": True, "ts": "2026-01-02"},
            {"operation": tc.OP_TYPING, "error": "x", "ts": "2026-01-02"},
            {"operation": tc.OP_CTX, "prompt_tokens": 7, "completion_tokens": 3, "ts": "2026-01-02"},
            {"operation": tc.OP_TYPING, "prompt_tokens": 1, "completion_tokens": 1, "ts": "2025-01-01"}]
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    t = tc.ledger_tokens(p, tc.OP_TYPING, "2026-01-01")
    assert t["requests"] == 1 and t["total"] == 120 and t["reasoning"] == 5
    assert t["cached_requests"] == 1 and t["errors"] == 1

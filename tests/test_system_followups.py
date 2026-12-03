import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import system_followups as sf  # noqa: E402

QUOTE = "you cannot trash the remodel as it is not in your hand when you resolve it"
DLG = {"id": "x1", "game": "dominion", "followup": "And Remodel?", "standalone": "Can Remodel trash itself?",
       "first_question": "q", "first_answer_short": "a", "followup_type": "object_substitution", "scope": ["dominion"],
       "evidence": [{"document_id": "dominion", "page": 15, "quote": QUOTE}]}


def chunk(i, text, page=15, doc="dominion"):
    return NS(id=i, document_id=doc, pages=[page], text=text)


def test_evidence_found():
    ranks, ok = sf.evidence_found([chunk("a", "nothing"), chunk("b", QUOTE)], DLG_ev())
    assert ranks == [2] and ok
    ranks, ok = sf.evidence_found([chunk("b", QUOTE, page=3)], DLG_ev())
    assert ranks == [None] and not ok
    assert sf.evidence_found([], DLG_ev())[1] is False


def DLG_ev():
    from ragrules.schemas import Evidence
    return [Evidence(**e) for e in DLG["evidence"]]


def test_process_and_summarize():
    def retrieve(q, scope):
        assert scope == ["dominion"]
        return NS(chunks=[chunk("b", QUOTE)] if "Remodel trash" in q or "Remodel itself" in q else [chunk("a", "zzz")])
    row = sf.process_dialogue(DLG, retrieve, lambda q, pairs: "Can Remodel itself be trashed? Remodel itself")
    assert (row["reference_all"], row["rewritten_all"], row["control_all"]) == (True, True, False)
    bad = dict(row, rewritten_all=False, rewritten_question="And Remodel?")
    s = sf.summarize([row, bad], target=1)
    assert s["reference"] == 2 and s["rewritten"] == 1 and s["control"] == 0
    assert s["target_met"] and s["rewrite_unchanged"] == 1
    assert not sf.summarize([row, bad], target=2)["target_met"]
    assert "MET" in sf.render([row, bad], s, "run", "note")


def test_gold_loads():
    rows = sf.load_jsonl(sf.GOLD)
    assert len(rows) == 15 and all(r["evidence"] for r in rows)

"""check_citations: a quote the model attributed to document B but which sits in document A is returned with A."""
from rulesapp.qa.generation import check_citations
from types import SimpleNamespace as NS

A = {"document_id": "A", "text": "players alternate placing one worker on an empty space each turn", "pages": [3]}
B = {"document_id": "B", "text": "scoring happens at the end of the final round for all players", "pages": [7]}


def test_misattributed_quote_gets_real_document_or_unverified():
    r = check_citations([NS(doc="B", page=7, quote="players alternate placing one worker on an empty space")], [A, B])[0]
    assert r.verified is True and r.document_id == "A" and r.page_match is False
    n = check_citations([NS(doc="B", page=7, quote="a dragon flies over the mountain and burns every single village")],
                        [A, B])[0]
    assert n.verified is False


def test_chunk_id_of_verifying_chunk():
    A2, B2 = dict(A, id="A:1"), dict(B, id="B:1")
    r = check_citations([NS(doc="A", page=3, quote="players alternate placing one worker on an empty space")], [B2, A2])[0]
    assert r.verified is True and r.chunk_id == "A:1"
    r = check_citations([NS(doc="B", page=7, quote="players alternate placing one worker on an empty space")], [A2, B2])[0]
    assert r.chunk_id == "A:1"                      # found in another document's chunk
    n = check_citations([NS(doc="B", page=7, quote="a dragon flies over the mountain and burns every single village")],
                        [A2, B2])[0]
    assert n.verified is False and n.chunk_id is None

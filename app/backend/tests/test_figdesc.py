"""Figure descriptions: region detection on a synthetic PDF, number check, reply parsing (no LLM, no DB)."""
import pymupdf

from rulesapp.figdesc import describe as F
from rulesapp.figdesc import detect as D


def make_pdf():
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 60), "SETUP", fontsize=18)
    page.insert_text((50, 100), "Place 4 cubes on the board as shown in the picture.", fontsize=10)
    # a vector diagram: 15 small rectangles
    for i in range(15):
        page.draw_rect(pymupdf.Rect(60 + (i % 5) * 33, 200 + (i // 5) * 33, 90 + (i % 5) * 33, 230 + (i // 5) * 33),
                       color=(0, 0, 0), fill=(0.8, 0.8, 1))
    page.insert_text((70, 215), "Rome 2", fontsize=9)
    # decorative drawing far from any text
    for i in range(15):
        page.draw_rect(pymupdf.Rect(300 + (i % 5) * 22, 600 + (i // 5) * 22, 320 + (i % 5) * 22, 620 + (i // 5) * 22),
                       color=(1, 0, 0), fill=(1, 0.8, 0.8))
    return doc


def test_merge_boxes_cap_and_gap():
    r = [(pymupdf.Rect(0, 0, 50, 50), {"a"}), (pymupdf.Rect(52, 0, 100, 50), {"b"}), (pymupdf.Rect(400, 400, 450, 450), {"c"})]
    out = D.merge_boxes(r)
    assert len(out) == 2 and any(s == {"a", "b"} for _, s in out)
    out = D.merge_boxes(r, max_area=2000)          # merged box would be 100x50 = 5000: refused
    assert len(out) == 3


def test_detect_page_diagram_kept_decoration_skipped():
    doc = make_pdf()
    regs, cnt = D.detect_page(doc[0], 1)
    assert cnt["drawing"] == 2
    assert len(regs) == 1                           # the decorative cluster has no text around it
    r = regs[0]
    assert r.bbox[1] >= 195 and "Rome 2" in r.text_inside and r.n_digits == 1
    png = D.render_crop(doc[0], r.bbox)
    assert png[:4] == b"\x89PNG"


def test_context_title_and_words():
    doc = make_pdf()
    regs, _ = D.detect_page(doc[0], 1)
    r = D.attach_context(doc[0], regs[0], [(70.0, "SETUP")])
    assert r.title == "SETUP" and len(r.context.split()) <= D.CONTEXT_WORDS and "Rome" in r.context


def test_check_numbers():
    page = "Build exactly 1 building. Pay 2 money per space. Large Bird Aviary (size 5)."
    ok = F.check_numbers("You may build one building and pay 2 money per space; size 5 is allowed.", page)
    assert ok == []
    bad = F.check_numbers("Side I allows 3 buildings; side II allows up to 7.", page)
    assert "3" in bad and "7" in bad and "RI" in bad and "RII" in bad


def test_check_numbers_roman_in_text_ok():
    assert F.check_numbers("Side II lets you build many buildings.", "Side II: Build as many as you like.") == []


def test_parse_reply_and_check_description():
    d = F.parse_reply('```json\n{"relevant": true, "description": "Action card side I allows exactly 1 building of size 2 and '
                      'side II allows several different buildings with total size 5 for the whole action.", "uncertain": []}\n```')
    assert d and d["relevant"]
    c = F.check_description(d, "Build exactly 1 building size 2 total size 5 side I side II")
    assert c["keep"] and c["number_check"]
    assert F.parse_reply("not json") is None
    drop = F.check_description({"relevant": False, "description": "x " * 20, "uncertain": []}, "")
    assert not drop["keep"]
    short = F.check_description({"relevant": True, "description": "too short", "uncertain": []}, "")
    assert not short["keep"]
    cyr = F.check_description({"relevant": True, "description": "Це опис рисунка який показує як будувати споруди в зоопарку на карті гравця", "uncertain": []}, "")
    assert not cyr["language_ok"] and not cyr["keep"]


def test_build_messages_has_image_part_and_chunk_label():
    class R:
        title, context = "BUILD", "Build exactly 1 building"
    m = F.build_messages(b"\x89PNGxx", R())
    assert m[1]["content"][1]["type"] == "image_url" and m[1]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
    t = F.chunk_text(9, "Side I allows one building.")
    assert t.startswith("[Description of the figure on page 9") and "not a verbatim quote" in t

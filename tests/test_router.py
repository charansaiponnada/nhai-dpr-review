import pymupdf

from nhai_review.extract.router import PageProbe, garbage_ratio, probe_page, route


def test_garbage_ratio():
    assert garbage_ratio("normal readable text 123") == 0.0
    assert garbage_ratio("(cid:12)(cid:45)(cid:7)") == 1.0
    assert garbage_ratio("ab\ufffd\ufffd") == 0.5
    assert garbage_ratio("   ") == 0.0


def test_route_decisions():
    assert route(PageProbe(text_chars=500)) == "text"
    assert route(PageProbe(text_chars=500, table_candidates=1, vector_paths=900)) == "table"
    assert route(PageProbe(text_chars=3000, vector_paths=8000)) == "cad"
    assert route(PageProbe(text_chars=0, vector_paths=9000)) == "vision"
    assert route(PageProbe(text_chars=0, images=3)) == "ocr"
    assert route(PageProbe(text_chars=0)) == "blank"
    assert route(PageProbe(text_chars=400, garbage_ratio=0.6)) == "ocr"


def test_probe_real_pages():
    doc = pymupdf.open()
    doc.new_page()  # stays empty
    text = doc.new_page()
    text.insert_text((72, 100), "A page with enough readable text to count as a text page.")
    scan = doc.new_page()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
    pix.clear_with(200)
    scan.insert_image(pymupdf.Rect(50, 50, 300, 300), pixmap=pix)
    outlined = doc.new_page()
    for i in range(600):
        outlined.draw_line((10 + i % 500, 10 + i // 2), (20 + i % 500, 40 + i // 2))
    # PyMuPDF invalidates Page objects when pages are added later: reload by index.
    assert route(probe_page(doc[0])) == "blank"
    assert route(probe_page(doc[1])) == "text"
    assert route(probe_page(doc[2])) == "ocr"
    assert route(probe_page(doc[3])) == "vision"

"""End to end on a generated PDF: lines + text -> find_tables -> collapse -> gate."""

from nhai_review.extract.pdf import extract_raw_tables
from nhai_review.extract.tables import collapse_document_tables, gate

from .helpers import make_schedule_pdf, schedule_rows

EXPECTED = ["Sr.", "Chainage (km) / From", "Chainage (km) / To", "Length", "TCS No.", "Description"]


def test_merged_header_and_continuation_page(tmp_path):
    pdf = tmp_path / "sched.pdf"
    make_schedule_pdf(
        pdf, [(schedule_rows(1, 4), True), (schedule_rows(5, 3, start_m=12_000), False)]
    )
    raws = extract_raw_tables(pdf)
    assert len(raws) == 2
    assert raws[0].bboxes is not None

    tables = collapse_document_tables(raws)
    assert len(tables) == 1
    t = tables[0]
    assert t.labels == EXPECTED
    assert t.continued is False and t.page_last == 2
    assert [r.cells[0] for r in t.rows] == [str(i) for i in range(1, 8)]
    assert t.rows[0].cells[1:4] == ["10+000", "10+500", "500"]
    assert t.rows[4].page == 2
    assert t.rows[0].bboxes[1] is not None
    assert gate(t).passed


def test_pages_filter(tmp_path):
    pdf = tmp_path / "sched.pdf"
    make_schedule_pdf(pdf, [(schedule_rows(1, 2), True), (schedule_rows(3, 2), False)])
    assert [r.page for r in extract_raw_tables(pdf, pages=[2])] == [2]

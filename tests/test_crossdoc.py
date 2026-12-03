"""X-05 end to end, and the design-over-existing chainage column choice it relies on."""

from nhai_review.extract.tables import CollapsedTable, TableRow
from nhai_review.models import Verdict
from nhai_review.normalize.schedule import range_columns
from nhai_review.normalize.schedule_b import schedule_b_ranges_from_table
from nhai_review.pipeline import run_package
from nhai_review.store import MemoryStore

from .helpers import make_schedule_pdf, schedule_rows


def _table(labels, cells):
    n = len(labels)
    row = TableRow(cells=cells, bboxes=[(0, 0, 1, 1)] * n, page=1)
    return CollapsedTable("t.pdf", 1, 1, labels, [row], list(range(n)), n, 2)


def test_design_chainage_columns_win_over_existing():
    labels = [
        "Sr. No.",
        "Existing Chainage (Km) / From",
        "Existing Chainage (Km) / To",
        "Design Chainage (Km) / From",
        "Design Chainage (Km) / To",
        "Length (Km)",
    ]
    assert range_columns(_table(labels, [None] * 6)) == (3, 4, "design")

    store = MemoryStore()
    cells = ["1", "5+000", "6+000", "10+000", "11+000", "1"]
    (e,) = schedule_b_ranges_from_table(_table(labels, cells), store).entities
    assert (e.chainage_from_m, e.chainage_to_m, e.chainage_system) == (10_000, 11_000, "design")


def test_existing_only_table_is_labelled_existing():
    labels = ["Sr.", "Existing Chainage / From", "Existing Chainage / To", "Length (m)"]
    assert range_columns(_table(labels, [None] * 4)) == (1, 2, "existing")


def test_tcs_type_mismatch_across_documents_is_a_grounded_fail(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    rows = schedule_rows(1, 3)
    make_schedule_pdf(pkg / "TCS Schedule demo.pdf", [(rows, True)])
    b_rows = [list(r) for r in rows]
    b_rows[1][4] = "TCS-2"  # Sr. 2 differs in Schedule B
    make_schedule_pdf(pkg / "Schedule B demo.pdf", [(b_rows, True)])

    run = run_package(pkg, only=["X-05"])
    (summary,) = run.result.summaries
    assert (summary.passed, summary.failed, summary.manual_checks) == (2, 1, 0)

    (f,) = run.store.findings()
    assert f.verdict == Verdict.FAIL and "10+500" in f.title
    docs = {run.store.evidence(r.evidence_id).locator.document for r in f.evidence}
    assert docs == {"TCS Schedule demo.pdf", "Schedule B demo.pdf"}
    texts = {r.role: run.store.evidence(r.evidence_id).text for r in f.evidence}
    assert texts["tcs_a"] == "TCS-1" and texts["tcs_b"] == "TCS-2"

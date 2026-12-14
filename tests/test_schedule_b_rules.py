"""Schedule B chainage-range tables: normalize -> SCH-01/SCH-02 with evidence."""

from nhai_review.extract.pdf import extract_raw_tables
from nhai_review.extract.tables import collapse_document_tables, gate
from nhai_review.models import Severity, Verdict
from nhai_review.normalize.schedule_b import schedule_b_ranges_from_table
from nhai_review.pipeline import run_package
from nhai_review.rules.base import load_packs
from nhai_review.rules.engine import run_rules
from nhai_review.store import MemoryStore

from .helpers import make_schedule_b_pdf


def test_schedule_b_ranges_detect_length_error_and_skip_noncontiguous_gaps(tmp_path):
    rows = [
        ["1", "10+000", "10+500", "500"],
        ["2", "10+500", "11+000", "490"],  # 10m short
        ["3", "11+100", "11+300", "200"],  # gap, but Schedule B ranges are not contiguous
    ]
    pdf = tmp_path / "Schedule B test.pdf"
    make_schedule_b_pdf(pdf, rows)

    store = MemoryStore()
    tables = collapse_document_tables(extract_raw_tables(pdf))
    assert len(tables) == 1 and gate(tables[0]).passed
    res = schedule_b_ranges_from_table(tables[0], store)
    assert len(res.entities) == 3
    assert all(e.props.get("contiguous") is False for e in res.entities)

    result = run_rules(store, load_packs(), only=["SCH-01", "SCH-02"])
    by_rule = {}
    for f in result.findings:
        by_rule.setdefault(f.rule_id, []).append(f)
    assert {f.verdict for f in by_rule["SCH-02"]} == {Verdict.FAIL}
    assert any("Sr. 2" in f.title for f in by_rule["SCH-02"])
    assert any(f.severity == Severity.MINOR for f in by_rule["SCH-02"])
    assert "SCH-01" not in by_rule  # gaps/overlaps not meaningful for non-contiguous tables

    for f in result.findings:
        assert f.evidence
        for ref in f.evidence:
            ev = store.evidence(ref.evidence_id)
            assert ev.locator.document == pdf.name
            assert ev.locator.page == 1


def test_schedule_b_ambiguous_length_passes_on_any_matching_column(tmp_path):
    rows = [
        ["1", "10+000", "10+500", "500", "1000"],  # per-side matches span: PASS
        ["2", "10+500", "11+000", "490", "980"],  # neither matches: ALERT, never FAIL
    ]
    pdf = tmp_path / "Schedule B amb.pdf"
    make_schedule_b_pdf(pdf, rows, col4_label="Total Length (m)")
    store = MemoryStore()
    tables = collapse_document_tables(extract_raw_tables(pdf))
    res = schedule_b_ranges_from_table(tables[0], store)
    assert all(e.props["length_ambiguous"] for e in res.entities)

    result = run_rules(store, load_packs(), only=["SCH-02"])
    assert [s.passed for s in result.summaries] == [1]
    (f,) = result.findings
    assert f.verdict == Verdict.ALERT and "Sr. 2" in f.title
    assert "980" in f.detail and "490" in f.detail
    assert {store.evidence(r.evidence_id).text for r in f.evidence} >= {"10+500", "11+000"}


def test_package_runs_schedule_b(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    rows = [["1", "10+000", "10+500", "500"], ["2", "10+600", "11+000", "400"]]
    make_schedule_b_pdf(pkg / "Schedule B demo.pdf", rows)
    run = run_package(pkg, tmp_path / "out", only=["SCH-01", "SCH-02"])
    stats = run.notes["extraction"]["Schedule B demo.pdf"]
    assert stats["ranges"] == 2
    assert stats["range_tables"] == 1
    assert not run.store.findings()  # rows are consistent; gaps not checked for Schedule B

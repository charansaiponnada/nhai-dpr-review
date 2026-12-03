"""End to end: synthetic PDF -> tables -> entities -> rules -> grounded findings."""

import pytest

from nhai_review.extract.pdf import extract_raw_tables
from nhai_review.extract.tables import collapse_document_tables, gate
from nhai_review.models import FindingDraft, Severity, Verdict
from nhai_review.normalize.schedule import tcs_ranges_from_table
from nhai_review.rules.base import load_packs
from nhai_review.rules.engine import run_rules
from nhai_review.store import GroundingError, MemoryStore

from .helpers import make_schedule_pdf, schedule_rows


def build_store(tmp_path, rows_p1, rows_p2):
    pdf = tmp_path / "TCS Schedule test.pdf"
    make_schedule_pdf(pdf, [(rows_p1, True), (rows_p2, False)])
    tables = collapse_document_tables(extract_raw_tables(pdf))
    assert len(tables) == 1 and gate(tables[0]).passed
    store = MemoryStore()
    res = tcs_ranges_from_table(tables[0], store)
    assert not res.problems
    return store, res.entities


def test_clean_schedule_passes_every_rule(tmp_path):
    store, entities = build_store(
        tmp_path, schedule_rows(1, 4), schedule_rows(5, 3, start_m=12_000)
    )
    assert len(entities) == 7
    result = run_rules(store, load_packs(), only=["SCH-01", "SCH-02"])
    assert result.findings == []
    by_id = {s.rule_id: s for s in result.summaries}
    assert by_id["SCH-02"].passed == 7 and by_id["SCH-01"].passed == 6


def test_injected_errors_are_found_with_evidence(tmp_path):
    p1 = schedule_rows(1, 4)
    p1[1][3] = "495"  # 5 m short on Sr. 2 (minor)
    p2 = schedule_rows(5, 3, start_m=12_100)  # gap of 100 m between Sr. 4 and Sr. 5
    store, _ = build_store(tmp_path, p1, p2)
    result = run_rules(store, load_packs(), only=["SCH-01", "SCH-02"])
    by_rule = {f.rule_id: f for f in result.findings}
    assert set(by_rule) == {"SCH-01", "SCH-02"}

    length = by_rule["SCH-02"]
    assert length.verdict == Verdict.FAIL and length.severity == Severity.MINOR
    assert "Sr. 2" in length.title and "+5" in length.detail
    ev = store.evidence(length.evidence[2].evidence_id)  # the Length cell
    assert ev.text == "495" and ev.locator.page == 1 and ev.locator.bbox is not None

    gap = by_rule["SCH-01"]
    assert gap.severity == Severity.MAJOR and "Gap of 100 m" in gap.title
    pages = {store.evidence(r.evidence_id).locator.page for r in gap.evidence}
    assert pages == {1, 2}  # evidence points at both pages
    assert all(f.machine_generated and f.status == "draft" for f in result.findings)


def test_large_length_error_is_escalated(tmp_path):
    p1 = schedule_rows(1, 3)
    p1[0][3] = "300"  # 200 m off
    store, _ = build_store(tmp_path, p1, schedule_rows(4, 1, start_m=11_500))
    f = next(f for f in run_rules(store, load_packs(), only=["SCH-02"]).findings)
    assert f.severity == Severity.MAJOR


def test_grounding_gate_rejects_unknown_or_missing_evidence():
    store = MemoryStore()
    bad_ref = FindingDraft(
        rule_id="X",
        verdict=Verdict.FAIL,
        severity=Severity.MINOR,
        title="t",
        evidence=[{"evidence_id": "ev-999999", "role": "sample"}],
    )
    with pytest.raises(GroundingError):
        store.add_finding(bad_ref)
    with pytest.raises(GroundingError):
        store.add_finding(
            FindingDraft(rule_id="X", verdict=Verdict.FAIL, severity=Severity.MINOR, title="t")
        )


def test_severity_only_allowed_on_fail():
    with pytest.raises(ValueError):
        FindingDraft(rule_id="X", verdict=Verdict.ALERT, severity=Severity.MAJOR, title="t")
    with pytest.raises(ValueError):
        FindingDraft(rule_id="X", verdict=Verdict.FAIL, title="t")

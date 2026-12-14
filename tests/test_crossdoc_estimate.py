"""End to end on a synthetic package: X-01, X-02, X-03, BOQ-01, BOQ-02, PKG-01, PKG-03."""

from nhai_review.models import Severity, Verdict
from nhai_review.normalize.schedule_b import caption_type
from nhai_review.pipeline import run_package

from .helpers import make_estimate_workbook, make_structure_pdf


def _run(tmp_path, only):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    make_structure_pdf(pkg / "Schedule B (test).pdf")
    make_estimate_workbook(pkg / "Cost Estimate test.xlsx")
    run = run_package(pkg, tmp_path / "out", only=only)
    by_rule = {}
    for f in run.store.findings():
        by_rule.setdefault(f.rule_id, []).append(f)
    return run, by_rule


def _locs(run, finding):
    return [run.store.evidence(r.evidence_id).locator for r in finding.evidence]


def test_caption_type_prefers_the_structure_named_last():
    assert caption_type("2.9.3 Light Vehicle Underpasses (LVUP)") == "LVUP"
    assert caption_type("Vehicle Underpasses (VUP)") == "VUP"
    assert caption_type("Following existing culverts shall be reconstructed:") == "Culvert"
    assert caption_type("Nil (iii) Existing canal syphon proposed: Canal Syphon") == "Canal Syphon"
    assert caption_type("National Highways Authority of India") is None


def test_structure_numbers_and_locations(tmp_path):
    run, by_rule = _run(tmp_path, ["X-02", "X-03"])

    (count,) = by_rule["X-02"]
    assert count.verdict == Verdict.FAIL and count.severity == Severity.MAJOR
    assert "says 1, the estimate lists 2" in count.title
    kinds = {loc.kind for loc in _locs(run, count)}
    assert kinds == {"pdf", "xlsx"}  # the summary cell and the estimate rows

    x03 = {f.title: f for f in by_rule["X-03"]}
    missing = next(f for t, f in x03.items() if "11000" in t)
    assert missing.verdict == Verdict.FAIL and missing.severity == Severity.MAJOR
    assert any(loc.sheet == "Culvert" and loc.cell == "B6" for loc in _locs(run, missing))
    shifted = next(f for t, f in x03.items() if "differs by 5 m" in t)
    assert shifted.severity == Severity.MINOR and "Pipe Culvert" in shifted.title
    assert any(loc.kind == "pdf" and loc.page == 1 for loc in _locs(run, shifted))
    assert len(by_rule["X-03"]) == 2  # the box culvert at 10+000 matches and is a PASS


def test_estimate_arithmetic(tmp_path):
    run, by_rule = _run(tmp_path, ["BOQ-01", "BOQ-02"])

    (item,) = by_rule["BOQ-01"]  # the numbering row under the header is not an item
    assert item.verdict == Verdict.FAIL and "row 8" in item.title
    assert {loc.cell for loc in _locs(run, item)} == {"B8", "E8", "G8"}

    boq2 = {(f.verdict, f.severity): f for f in by_rule["BOQ-02"]}
    lump = boq2[(Verdict.MANUAL_CHECK, None)]
    assert "typed in" in lump.title and _locs(run, lump)[0].cell == "C6"
    total = boq2[(Verdict.FAIL, Severity.CRITICAL)]
    assert "Total Civil Cost" in total.title and "Rs 574.00" in total.detail
    assert len(by_rule["BOQ-02"]) == 2  # abstract total, linked lines and crore column pass
    # Abs-Drain's total (49) equals its items (25 + 24): the planted item error is BOQ-01's.


def test_project_length_and_package(tmp_path):
    run, by_rule = _run(tmp_path, ["X-01", "PKG-01", "PKG-03"])

    (length,) = by_rule["X-01"]
    assert length.verdict == Verdict.FAIL and "10.05 km" in length.title
    assert "+50 m" in length.detail
    assert all(loc.page == 1 for loc in _locs(run, length))

    missing = {f.title for f in by_rule["PKG-01"]}
    assert "DPR main report not found in the package" in missing
    assert not any("Schedule B" in t or "Cost estimate" in t for t in missing)
    assert _locs(run, by_rule["PKG-01"][0])[0].kind == "package"
    assert "PKG-03" not in by_rule

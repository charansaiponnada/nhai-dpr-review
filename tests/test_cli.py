"""The whole pipeline on a synthetic package folder."""

import json

from nhai_review.cli import main
from nhai_review.models import Severity

from .helpers import make_cost_workbook, make_schedule_pdf, schedule_rows


def make_package(root):
    pkg = root / "pkg"
    pkg.mkdir()
    p1 = schedule_rows(1, 4)
    p1[1][3] = "495"  # Sr. 2: length 5 m short
    p2 = schedule_rows(5, 3, start_m=12_100)  # gap of 100 m before Sr. 5
    make_schedule_pdf(pkg / "TCS Schedule demo.pdf", [(p1, True), (p2, False)])
    make_cost_workbook(pkg / "Cost Estimate demo.xlsx")
    (pkg / "notes.txt").write_text("not handled")
    return pkg


def test_run_writes_grounded_outputs(tmp_path, capsys):
    pkg, out = make_package(tmp_path), tmp_path / "out"
    assert main(["run", str(pkg), "--out", str(out)]) == 0
    text = capsys.readouterr().out
    assert "findings" in text and "skipped 1 file type" in text

    data = json.loads((out / "findings.json").read_text())
    ids = {e["id"] for e in data["evidence"]}
    assert data["findings"] and all(
        r["evidence_id"] in ids for f in data["findings"] for r in f["evidence"]
    )
    rules = {f["rule_id"] for f in data["findings"]}
    assert {"SCH-01", "SCH-02", "XLS-01", "XLS-02", "XLS-03"} <= rules
    assert all(f["machine_generated"] for f in data["findings"])
    assert any(f["severity"] == Severity.CRITICAL.value for f in data["findings"])

    report = (out / "report.md").read_text()
    assert "pending officer review" in report and "Rule results" in report
    assert "Gap of 100 m" in report and "| SCH-02 |" in report

    manifest = json.loads((out / "run_manifest.json").read_text())
    assert {f["name"] for f in manifest["files"]} == {
        "TCS Schedule demo.pdf",
        "Cost Estimate demo.xlsx",
    }
    assert all(len(f["sha256"]) == 64 for f in manifest["files"])
    assert manifest["extraction"]["TCS Schedule demo.pdf"]["ranges"] == 7


def test_only_filter_and_bad_folder(tmp_path, capsys):
    pkg = make_package(tmp_path)
    assert main(["run", str(pkg), "--out", str(tmp_path / "o"), "--only", "SCH-02"]) == 0
    data = json.loads((tmp_path / "o" / "findings.json").read_text())
    assert {f["rule_id"] for f in data["findings"]} == {"SCH-02"}
    assert main(["run", str(tmp_path / "missing")]) == 2


def test_rules_command_runs_pack_tests(capsys):
    assert main(["rules", "--test"]) == 0
    out = capsys.readouterr().out
    assert "SCH-01" in out and "tests 5/5" in out

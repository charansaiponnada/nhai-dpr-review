"""Workbook model, lineage graph and XLS rules on a synthetic workbook."""

import pytest

from nhai_review.extract.workbook import (
    Edge,
    Ref,
    classify_sheet,
    edges_from_formula,
    load_workbook_model,
    looks_like_work_name,
    parse_ref,
)
from nhai_review.lineage.graph import LineageGraph
from nhai_review.models import Severity, Verdict
from nhai_review.rules.base import load_packs
from nhai_review.rules.engine import run_rules
from nhai_review.store import MemoryStore

from .helpers import make_cost_workbook


@pytest.mark.parametrize(
    "name,kind",
    [
        ("Abs-Road(Wid)", "ABS"),
        ("ABS Kerb Wall", "ABS"),
        ("ABS. OF SIGNS", "ABS"),
        ("Mes-Pipe", "MES"),
        ("MEAS. OF SIGNS", "MES"),
        ("RECAP (EPC)", "RECAP"),
        ("Summ-Bay", "SUMMARY"),
        ("Culvert", "WORKING"),
        ("Absolute", "WORKING"),
    ],
)
def test_classify_sheet(name, kind):
    assert classify_sheet(name) == kind


def test_parse_ref_forms():
    assert parse_ref("'Abs-Road(Wid)'!H15", "X") == Ref("Abs-Road(Wid)", 15, 8, 15, 8)
    assert parse_ref("Abs!$A$1:B2", "X") == Ref("Abs", 1, 1, 2, 2)
    assert parse_ref("C3", "Here") == Ref("Here", 3, 3, 3, 3)
    assert parse_ref("'It''s'!A1", "X").sheet == "It's"
    assert parse_ref("TaxRate", "X") is None
    col = parse_ref("S!A:A", "X")
    assert col.r1 == 1 and col.r2 > 1_000_000


def test_formula_edges_cover_ranges_and_cross_sheet_refs():
    edges = edges_from_formula("RECAP", 2, 2, "=SUM('Abs-Road'!C1:C9)+Hidden!A1+B2")
    assert {(e.target.sheet, e.target.r1, e.target.r2) for e in edges} == {
        ("Abs-Road", 1, 9),
        ("Hidden", 1, 1),
        ("RECAP", 2, 2),
    }


def test_lineage_reach_follows_chains_and_ranges():
    def e(src, tgt):
        return Edge(src[0], src[1], src[2], Ref(*tgt), "=x")

    edges = [
        e(("B", 1, 1), ("A", 1, 1, 1, 1)),  # B1 reads A1
        e(("C", 1, 1), ("B", 1, 1, 1, 1)),  # C1 reads B1
        e(("D", 1, 1), ("C", 1, 1, 9, 1)),  # D1 sums C1:C9
        e(("E", 1, 1), ("A", 5, 5, 5, 5)),  # E1 reads A5 (unrelated)
    ]
    reach = LineageGraph(edges).reach([("A", 1, 1)])
    assert reach == {("B", 1, 1), ("C", 1, 1), ("D", 1, 1)}


def test_looks_like_work_name():
    assert looks_like_work_name("Name of Work: Four laning of X")
    assert looks_like_work_name(
        "Construction of a new road from A to B in the State of Exampleland under NH"
    )
    assert not looks_like_work_name("A B S T R A C T SHEET")


@pytest.fixture()
def model(tmp_path):
    path = tmp_path / "Cost Estimate test.xlsx"
    make_cost_workbook(path)
    return load_workbook_model(path)


def test_model_reads_states_errors_and_titles(model):
    assert {n: s.state for n, s in model.sheets.items()}["Hidden Calc"] == "hidden"
    assert sum(s.state == "hidden" for s in model.sheets.values()) == 4
    assert {n: len(v) for n, v in model.errors.items()} == {
        "RECAP (HAM)": 1,
        "Abs-Bridge": 1,
        "Hidden Calc": 2,
        "Calc2": 1,
        "Old Notes": 1,
    }
    assert model.sheets["RECAP (HAM)"].header.startswith("Name of Work")
    assert model.sheets["Mes-Toll"].header.startswith("Construction of new Six-lane")
    assert model.sheets["RECAP (HAM)"].kind == "RECAP" and model.sheets["Abs-Road"].kind == "ABS"


def run(model, rule):
    store = MemoryStore()
    store.add_workbook(model)
    return store, run_rules(store, load_packs(), only=[rule])


def test_xls01_severity_follows_lineage(model):
    store, result = run(model, "XLS-01")
    sev = {f.title.split("]")[0].lstrip("["): f.severity for f in result.findings}
    assert sev == {
        "RECAP (HAM)": Severity.CRITICAL,  # error inside the RECAP itself
        "Abs-Bridge": Severity.CRITICAL,  # error propagates to a RECAP error cell
        "Hidden Calc": Severity.CRITICAL,  # reaches RECAP through Abs-Bridge
        "Calc2": Severity.MAJOR,  # masked by IFERROR on its way to the RECAP
        "Old Notes": Severity.ADVISORY,  # hidden orphan
    }
    summary = result.summaries[0]
    assert summary.failed == 5 and summary.passed == 2  # Abs-Road, Mes-Toll are clean
    f = next(f for f in result.findings if "Hidden Calc" in f.title)
    assert "#DIV/0!" in f.detail and "#REF!" in f.detail
    refs = {store.evidence(r.evidence_id).locator.cell for r in f.evidence}
    assert refs == {"A1", "A2"} and f.evidence[0].role == "sample"


def test_xls02_hidden_dependencies(model):
    _, result = run(model, "XLS-02")
    got = {(f.title.split("]")[0].lstrip("["), f.severity) for f in result.findings}
    assert ("RECAP (HAM)", Severity.MAJOR) in got  # reads hidden sheets with errors
    assert ("Abs-Bridge", Severity.MINOR) in got
    assert ("Abs-Road", Severity.MINOR) in got  # reads a hidden sheet with a foreign title
    assert all(f.verdict == Verdict.FAIL for f in result.findings)


def test_xls03_foreign_title(model):
    _, result = run(model, "XLS-03")
    assert len(result.findings) == 1
    f = result.findings[0]
    assert "Mes-Toll" in f.title and f.severity == Severity.MINOR  # read by visible Abs-Road
    assert "Abs-Road" in f.detail
    assert result.summaries[0].passed == 3


def test_grounding_holds_for_all_workbook_findings(model):
    store = MemoryStore()
    store.add_workbook(model)
    result = run_rules(store, load_packs(), only=["XLS-01", "XLS-02", "XLS-03"])
    assert result.findings
    for f in result.findings:
        assert f.evidence and all(store.evidence(r.evidence_id) for r in f.evidence)

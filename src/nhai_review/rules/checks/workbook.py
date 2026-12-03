"""Workbook hygiene checks: error cells, hidden dependencies, foreign project names.

Severity comes from lineage, not from the sheet alone: an error that reaches a RECAP total is
worse than the same error in an orphan hidden sheet.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterator, List, Set, Tuple

from ...extract.workbook import WorkbookModel, cell_address, normalize_work_name
from ...lineage.graph import LineageGraph
from ...models import EvidenceRef, Locator, Severity, Verdict
from ...store import MemoryStore
from ..base import CheckOutcome

SAMPLE_CELLS = 5


def _tokens(text: str) -> Set[str]:
    import re

    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _jaccard(a: Set[str], b: Set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 1.0


def foreign_sheets(model: WorkbookModel, threshold: float = 0.6) -> Dict[str, str]:
    """Sheets whose project title differs from the majority title -> that title."""
    named = {n: s.header for n, s in model.sheets.items() if s.header}
    if len(named) < 3:
        return {}
    master = Counter(normalize_work_name(h) for h in named.values()).most_common(1)[0][0]
    master_tokens = _tokens(master)
    return {
        n: h
        for n, h in named.items()
        if _jaccard(_tokens(normalize_work_name(h)), master_tokens) < threshold
    }


def _readers(model: WorkbookModel, sheet: str) -> Set[str]:
    return {e.src_sheet for e in model.edges if e.target.sheet == sheet and e.src_sheet != sheet}


def error_cells(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """XLS-01: cached error values, ranked by where they flow."""
    for model in store.workbooks:
        graph = LineageGraph(model.edges)
        all_errors = model.error_cells()
        for name, info in model.sheets.items():
            errs = model.errors.get(name, [])
            if not errs:
                yield CheckOutcome.passed(f"[{name}] no error values")
                continue
            reach = graph.reach((name, r, c) for r, c, _ in errs)
            recap = {
                c for c in reach if model.sheets.get(c[0]) and model.sheets[c[0]].kind == "RECAP"
            }
            visible_elsewhere = any(
                c[0] != name and model.sheets.get(c[0]) and model.sheets[c[0]].state == "visible"
                for c in reach
            )
            if info.kind == "RECAP" or (recap & all_errors):
                severity, flow = Severity.CRITICAL, "error values reach a RECAP total"
            elif recap:
                severity = Severity.MAJOR
                flow = "feeds a RECAP total, where the error is masked (for example by IFERROR)"
            elif info.state == "visible" or visible_elsewhere:
                severity, flow = Severity.MINOR, "feeds other visible sheets, not the RECAP"
            else:
                severity, flow = Severity.ADVISORY, "hidden sheet with no dependents"
            kinds = ", ".join(f"{k} x{n}" for k, n in Counter(v for _, _, v in errs).most_common())
            refs: List[EvidenceRef] = []
            for r, c, v in errs[:SAMPLE_CELLS]:
                loc = Locator(
                    kind="xlsx", document=model.document, sheet=name, cell=cell_address(r, c)
                )
                ev = store.add_evidence(loc, v, "xlsx-cached-value")
                refs.append(EvidenceRef(evidence_id=ev.id, role="sample"))
            yield CheckOutcome(
                Verdict.FAIL,
                f"[{name}] {len(errs)} error cell(s) ({info.state}): {flow}",
                detail=f"{kinds}. Showing {len(refs)} sample cell(s).",
                evidence=refs,
                severity=severity,
            )


def hidden_dependencies(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """XLS-02: visible sheets that read hidden sheets."""
    for model in store.workbooks:
        foreign = foreign_sheets(model, float(params.get("name_similarity", 0.6)))
        pairs: Dict[Tuple[str, str], list] = {}
        for e in model.edges:
            src, dst = model.sheets.get(e.src_sheet), model.sheets.get(e.target.sheet)
            if src is None or dst is None or src.name == dst.name:
                continue
            if src.state == "visible" and dst.state != "visible":
                item = pairs.setdefault((src.name, dst.name), [0, e])
                item[0] += 1
        clean = [s.name for s in model.sheets.values() if s.state == "visible"]
        clean = [n for n in clean if not any(p[0] == n for p in pairs)]
        for n in clean:
            yield CheckOutcome.passed(f"[{n}] reads no hidden sheet")
        for (src_name, dst_name), (count, edge) in pairs.items():
            flagged = dst_name in model.errors or dst_name in foreign
            if model.sheets[src_name].kind == "RECAP":
                severity = Severity.MAJOR if flagged else Severity.ADVISORY
            else:
                severity = Severity.MINOR if flagged else Severity.ADVISORY
            why: List[str] = []
            if dst_name in model.errors:
                why.append(f"{len(model.errors[dst_name])} error cell(s)")
            if dst_name in foreign:
                why.append("another project's title")
            loc = Locator(
                kind="xlsx",
                document=model.document,
                sheet=src_name,
                cell=cell_address(edge.src_row, edge.src_col),
            )
            ev = store.add_evidence(loc, edge.formula[:200], "xlsx-formula")
            yield CheckOutcome(
                Verdict.FAIL,
                f"[{src_name}] reads hidden sheet [{dst_name}] ({count} reference(s))",
                detail=(
                    "Hidden sheet has " + " and ".join(why) + "."
                    if why
                    else "Hidden sheet looks clean; confirm it is meant to feed this sheet."
                ),
                evidence=[EvidenceRef(evidence_id=ev.id, role="sample")],
                severity=severity,
            )


def foreign_project_names(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """XLS-03: every sheet should carry the same project title."""
    for model in store.workbooks:
        named = {n: s for n, s in model.sheets.items() if s.header}
        foreign = foreign_sheets(model, float(params.get("name_similarity", 0.6)))
        if len(named) < 3:
            yield CheckOutcome(Verdict.NA, f"{model.document}: too few titled sheets to compare")
            continue
        for name, info in named.items():
            if name not in foreign:
                yield CheckOutcome.passed(f"[{name}] project title matches")
                continue
            readers = _readers(model, name)
            visible_readers = {r for r in readers if model.sheets[r].state == "visible"}
            if any(model.sheets[r].kind == "RECAP" for r in visible_readers):
                severity: Severity = Severity.MAJOR
            elif visible_readers or info.state == "visible":
                severity = Severity.MINOR
            else:
                severity = Severity.ADVISORY
            loc = Locator(kind="xlsx", document=model.document, sheet=name, cell=info.header_cell)
            ev = store.add_evidence(loc, info.header or "", "xlsx-cached-value")
            used = ""
            if visible_readers:
                used = f" It is read by: {', '.join(sorted(visible_readers))}."
            yield CheckOutcome(
                Verdict.FAIL,
                f"[{name}] carries a different project title ({info.state})",
                detail=f"Title: {(info.header or '')[:140]}.{used}",
                evidence=[EvidenceRef(evidence_id=ev.id, role="sample")],
                severity=severity,
            )

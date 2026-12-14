"""Package pipeline: classify files, extract, normalize, run rules, write outputs.

Sequential for now. The scheduler described in the design (cost-based page-range tasks on a
process pool, resumable) wraps ``extract_*`` below; see docs/design.md, section 6.1.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .extract.pdf import extract_raw_tables
from .extract.tables import collapse_document_tables, gate
from .extract.workbook import load_workbook_model
from .models import FindingDraft, Locator, Verdict
from .normalize.estimate import boq_from_workbook, recap_from_workbook, structures_from_workbook
from .normalize.schedule import tcs_ranges_from_table
from .normalize.schedule_b import (
    schedule_b_ranges_from_table,
    schedule_b_structure_counts,
    schedule_b_structures_from_table,
)
from .normalize.text import package_files, page_hash_entities, read_pages, text_facts
from .report import build_manifest, write_outputs
from .rules.base import load_packs
from .rules.engine import RunResult, run_rules
from .store import MemoryStore


def classify_file(path: Path) -> str:
    name, suffix = path.name.lower(), path.suffix.lower()
    if suffix == ".pdf" and "tcs schedule" in name:
        return "tcs_schedule"
    if suffix == ".pdf" and "schedule b" in name:
        return "schedule_b"
    if suffix in (".xlsx", ".xlsm"):
        return "cost_estimate" if "cost estimate" in name else "workbook"
    if suffix == ".pdf" and not DRAWING.search(name):
        return "pdf_text"
    return "other"


# Drawing sets: their text is CAD labels, slow to read and not prose. Not read for text facts.
DRAWING = re.compile(r"plan\s*(&|and)\s*profile|drawing", re.I)


def ingest_text(store: MemoryStore, path: Path) -> Dict[str, Any]:
    pages = read_pages(path)
    stats = text_facts(store, path.name, pages)
    stats["hashed_pages"] = page_hash_entities(store, path.name, pages)
    return stats


@dataclass
class PackageRun:
    store: MemoryStore
    result: RunResult
    notes: Dict[str, Any] = field(default_factory=dict)
    skipped: List[str] = field(default_factory=list)


def _alert(store: MemoryStore, rule_id: str, title: str, detail: str, doc: str, page: int) -> None:
    ev = store.add_evidence(Locator(kind="pdf", document=doc, page=page), detail, "extraction-gate")
    store.add_finding(
        FindingDraft(
            rule_id=rule_id,
            verdict=Verdict.ALERT,
            title=title,
            detail=detail,
            suggested_action=(
                "Check the extraction against the source page before relying on rules that "
                "use this table."
            ),
            evidence=[{"evidence_id": ev.id, "role": "sample"}],
        )
    )


def ingest_tcs_schedule(store: MemoryStore, path: Path) -> Dict[str, Any]:
    stats: Dict[str, Any] = {"tables": 0, "gate_failed": 0, "ranges": 0}
    for table in collapse_document_tables(extract_raw_tables(path)):
        stats["tables"] += 1
        g = gate(table)
        res = tcs_ranges_from_table(table, store, confidence=1.0 if g.passed else 0.5)
        stats["ranges"] += len(res.entities)
        pages = f"{table.page_first}-{table.page_last}"
        if not g.passed:
            stats["gate_failed"] += 1
            _alert(
                store,
                "EXT-01",
                f"{path.name}: table on pages {pages} failed verification",
                "; ".join(g.reasons),
                path.name,
                table.page_first,
            )
        for problem in res.problems:
            _alert(
                store,
                "EXT-02",
                f"{path.name}: schedule columns not recognised",
                problem,
                path.name,
                table.page_first,
            )
    return stats


def ingest_schedule_b(store: MemoryStore, path: Path) -> Dict[str, Any]:
    stats: Dict[str, Any] = {
        "tables": 0,
        "gate_failed": 0,
        "ranges": 0,
        "range_tables": 0,
        "structures": 0,
        "structure_counts": 0,
    }
    for table in collapse_document_tables(extract_raw_tables(path)):
        stats["tables"] += 1
        g = gate(table)
        conf = 1.0 if g.passed else 0.5
        res = schedule_b_ranges_from_table(table, store, confidence=conf)
        stats["structures"] += len(
            schedule_b_structures_from_table(table, store, confidence=conf).entities
        )
        stats["structure_counts"] += len(
            schedule_b_structure_counts(table, store, confidence=conf).entities
        )
        pages = f"{table.page_first}-{table.page_last}"
        if not g.passed:
            stats["gate_failed"] += 1
            _alert(
                store,
                "EXT-01",
                f"{path.name}: table on pages {pages} failed verification",
                "; ".join(g.reasons),
                path.name,
                table.page_first,
            )
        if res.entities:
            stats["range_tables"] += 1
            stats["ranges"] += len(res.entities)
        for problem in res.problems:
            _alert(
                store,
                "EXT-02",
                f"{path.name}: schedule columns not recognised",
                problem,
                path.name,
                table.page_first,
            )
    return stats


def run_package(
    package_dir: Path, out_dir: Optional[Path] = None, only: Optional[List[str]] = None
) -> PackageRun:
    package_dir = Path(package_dir)
    store = MemoryStore()
    notes: Dict[str, Any] = {"extraction": {}}
    used: List[Path] = []
    skipped: List[str] = []
    files = sorted(p for p in package_dir.rglob("*") if p.is_file())
    package_files(store, [p.relative_to(package_dir).as_posix() for p in files])
    for path in files:
        kind = classify_file(path)
        if kind == "tcs_schedule":
            notes["extraction"][path.name] = ingest_tcs_schedule(store, path)
            notes["extraction"][path.name].update(ingest_text(store, path))
        elif kind == "schedule_b":
            notes["extraction"][path.name] = ingest_schedule_b(store, path)
            notes["extraction"][path.name].update(ingest_text(store, path))
        elif kind == "pdf_text":
            notes["extraction"][path.name] = ingest_text(store, path)
        elif kind in ("cost_estimate", "workbook"):
            model = load_workbook_model(path)
            store.add_workbook(model)
            notes["extraction"][path.name] = {
                "sheets": len(model.sheets),
                "hidden": sum(s.state != "visible" for s in model.sheets.values()),
                "error_cells": sum(len(v) for v in model.errors.values()),
                "reference_edges": len(model.edges),
            }
            if kind == "cost_estimate":
                notes["extraction"][path.name].update(
                    structures=structures_from_workbook(model, store),
                    boq_entities=boq_from_workbook(model, store),
                    recap_entities=recap_from_workbook(model, store),
                )
        else:
            skipped.append(path.name)
            continue
        used.append(path)
    packs = load_packs()
    result = run_rules(store, packs, only=only)
    run = PackageRun(store, result, notes, skipped)
    if out_dir is not None:
        manifest = build_manifest(package_dir, used, packs, {**notes, "skipped_files": skipped})
        write_outputs(Path(out_dir), store, store.findings(), result.summaries, manifest)
    return run

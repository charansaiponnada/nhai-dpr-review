"""Cost-estimate arithmetic: BOQ item amounts, abstract totals, RECAP tie-outs."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterator, List

from ...models import Entity, EntityType, EvidenceRef, Severity, Verdict
from ...store import MemoryStore
from ..base import CheckOutcome

RS_PER_CRORE = 10**7  # definition of a crore, not a threshold
TOTAL_WORDS = re.compile(r"total|say|cost|amount|grand", re.I)


def _refs(e: Entity, *roles: str, suffix: str = "") -> List[EvidenceRef]:
    return [
        EvidenceRef(evidence_id=e.evidence[r], role=f"{r}{suffix}")
        for r in roles
        if r in e.evidence
    ]


def _rs(v: float) -> str:
    return f"Rs {v:,.2f}"


def item_amounts(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """BOQ-01: amount equals quantity times rate for every priced item."""
    tol = float(params.get("tolerance_rs", 1.0))
    material = float(params.get("material_rs", 1000.0))
    for e in sorted(store.entities(EntityType.BOQ_ITEM), key=lambda e: e.id):
        p = e.props
        expected = p["qty"] * p["rate"]
        diff = p["amount"] - expected
        if abs(diff) <= tol:
            yield CheckOutcome.passed(f"{p['where']}: amount = quantity x rate")
            continue
        yield CheckOutcome(
            Verdict.FAIL,
            f"{p['where']}: amount is not quantity x rate",
            detail=(
                f"{p['qty']:g} x {p['rate']:g} = {_rs(expected)}, but the amount is "
                f"{_rs(p['amount'])} (difference {diff:+,.2f}). Item: {p['description']!r}."
            ),
            evidence=_refs(e, "qty", "rate", "amount"),
            severity=Severity.MAJOR if abs(diff) > material else Severity.MINOR,
        )


def totals_tie(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """BOQ-02: abstract totals add up, RECAP lines link to abstract totals, RECAP total adds up."""
    tol = float(params.get("tolerance_rs", 1.0))
    material = float(params.get("material_rs", 1000.0))
    subs = sorted(store.entities(EntityType.SUBESTIMATE), key=lambda e: e.id)
    by_id = {e.id: e for e in store.entities()}

    for t in (e for e in subs if e.props["kind"] == "abstract_total"):
        items = [by_id[i] for i in t.props["items"]]
        total = sum(i.props["amount"] for i in items)
        running = sum(by_id[i].props["amount"] for i in t.props.get("all_items", []))
        diff = t.props["amount"] - total
        if abs(diff) <= tol or abs(t.props["amount"] - running) <= tol:
            yield CheckOutcome.passed(f"{t.props['where']}: total equals the sum of its items")
            continue
        yield CheckOutcome(
            Verdict.FAIL,
            f"{t.props['where']}: '{t.props['label']}' is not the sum of the items above it",
            detail=(
                f"{len(items)} item amounts add up to {_rs(total)}; the total says "
                f"{_rs(t.props['amount'])} (difference {diff:+,.2f})."
            ),
            evidence=_refs(t, "amount")
            + [r for i in items[:5] for r in _refs(i, "amount", suffix="_item")],
            severity=Severity.MAJOR if abs(diff) > material else Severity.MINOR,
        )

    for line in (e for e in subs if e.props["kind"] == "recap_line"):
        p = line.props
        name = f"{p['where']} ({p['label']})"
        if p["amount_cr"] is not None:
            if abs(p["amount_cr"] * RS_PER_CRORE - p["amount"]) <= tol:
                yield CheckOutcome.passed(f"{name}: crore column matches rupees")
            else:
                yield CheckOutcome(
                    Verdict.FAIL,
                    f"{name}: crore figure does not match the rupee amount",
                    detail=f"{_rs(p['amount'])} is {p['amount'] / RS_PER_CRORE:.4f} Cr; "
                    f"the sheet says {p['amount_cr']:.4f} Cr.",
                    evidence=_refs(line, "amount", "amount_cr"),
                    severity=Severity.MINOR,
                )
        target = p["target"]
        if not p["formula"]:
            yield CheckOutcome(
                Verdict.MANUAL_CHECK,
                f"{name}: amount is typed in, not linked to an abstract",
                detail=f"{_rs(p['amount'])} has no formula; confirm it is a lump provision.",
                evidence=_refs(line, "amount"),
            )
        elif target is None:
            yield CheckOutcome(Verdict.NA, f"{name}: amount is computed from several cells")
        elif not target["known"]:
            yield CheckOutcome(
                Verdict.MANUAL_CHECK,
                f"{name}: links to {target['ref']}, a sheet too large for the tool to read",
                evidence=_refs(line, "amount"),
            )
        elif (
            not isinstance(target["value"], (int, float))
            or abs(target["value"] - p["amount"]) > tol
        ):
            yield CheckOutcome(
                Verdict.FAIL,
                f"{name}: amount differs from the cell it links to",
                detail=f"RECAP shows {_rs(p['amount'])}; {target['ref']} holds "
                f"{target['value']!r}. The workbook may not have been recalculated.",
                evidence=_refs(line, "amount"),
                severity=Severity.MAJOR,
            )
        elif not target.get("is_sum") and not any(
            TOTAL_WORDS.search(x) for x in target["row_labels"]
        ):
            labels = ", ".join(repr(x) for x in target["row_labels"]) or "no text"
            yield CheckOutcome(
                Verdict.FAIL,
                f"{name}: links to {target['ref']}, which is not on a total row",
                detail=f"That row has {labels}; a RECAP line should take a sub-estimate total.",
                evidence=_refs(line, "amount"),
                severity=Severity.MAJOR,
            )
        else:
            yield CheckOutcome.passed(f"{name}: links to the total at {target['ref']}")

    for t in (e for e in subs if e.props["kind"] == "recap_total"):
        lines = [by_id[i] for i in t.props["lines"]]
        total = sum(x.props["amount"] for x in lines)
        diff = t.props["amount"] - total
        if abs(diff) <= tol:
            yield CheckOutcome.passed(f"{t.props['where']}: RECAP total equals its lines")
            continue
        yield CheckOutcome(
            Verdict.FAIL,
            f"{t.props['where']}: '{t.props['label']}' is not the sum of the RECAP lines",
            detail=f"{len(lines)} lines add up to {_rs(total)}; the total says "
            f"{_rs(t.props['amount'])} (difference {diff:+,.2f}).",
            evidence=_refs(t, "amount"),
            severity=Severity.CRITICAL,
        )

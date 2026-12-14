"""Checks over chainage-range schedules (TCS Schedule, Schedule B tables)."""

from __future__ import annotations

from typing import Any, Dict, Iterator, List

from ...models import Entity, EntityType, EvidenceRef, Severity, Verdict
from ...store import MemoryStore
from ..base import CheckOutcome


def _label(e: Entity) -> str:
    sr = e.props.get("sr")
    prefix = e.props.get("table_label") or e.props.get("group") or e.type.value
    who = f"Sr. {sr}" if sr else e.key
    return f"{prefix} {who}" if prefix and prefix != e.type.value else who


def _refs(e: Entity, *roles: str) -> List[EvidenceRef]:
    return [EvidenceRef(evidence_id=e.evidence[r], role=r) for r in roles if r in e.evidence]


def _entity_types(params: Dict[str, Any]) -> List[EntityType]:
    names = params.get("entity_types", ["TCS_RANGE"])
    return [EntityType(n) if not isinstance(n, EntityType) else n for n in names]


def length_equals_span(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """SCH-02: Length (m) must equal To minus From."""
    tol = float(params.get("tolerance_m", 0.5))
    major = float(params.get("major_diff_m", 10.0))
    for et in _entity_types(params):
        for e in store.entities(et):
            a, b, length = e.chainage_from_m, e.chainage_to_m, e.props.get("length_m")
            candidates = e.props.get("length_candidates") or []
            if a is not None and b is not None and length is None and candidates:
                # Several length columns (per side, total): never FAIL on a guessed column.
                hit = next(
                    (lbl for lbl, v in candidates if v is not None and abs((b - a) - v) <= tol),
                    None,
                )
                if hit:
                    yield CheckOutcome.passed(f"{_label(e)}: {hit!r} matches chainage span")
                    continue
                yield CheckOutcome(
                    Verdict.ALERT,
                    f"{_label(e)}: no length column matches the chainage span",
                    detail=(
                        f"To minus From is {b - a:g} m; length columns read "
                        + ", ".join(f"{lbl}={v!r}" for lbl, v in candidates)
                        + ". Several length columns, so this is not raised as a FAIL."
                    ),
                    evidence=_refs(e, "from", "to", "length"),
                )
                continue
            if a is None or b is None or length is None:
                yield CheckOutcome(
                    Verdict.ALERT,
                    f"{_label(e)}: chainage or length could not be read",
                    detail=(
                        f"From={e.props.get('from_text')!r}, To={e.props.get('to_text')!r}, "
                        f"Length={e.props.get('length_text')!r}"
                    ),
                    evidence=_refs(e, "from", "to", "length"),
                )
                continue
            diff = (b - a) - length
            if abs(diff) <= tol:
                yield CheckOutcome.passed(f"{_label(e)}: length matches chainage span")
                continue
            yield CheckOutcome(
                Verdict.FAIL,
                f"{_label(e)}: length does not match chainage span",
                detail=(
                    f"To minus From is {b - a:g} m but the Length column says {length:g} m "
                    f"(difference {diff:+g} m)."
                ),
                evidence=_refs(e, "from", "to", "length"),
                severity=Severity.MAJOR if abs(diff) > major else None,
            )


def contiguous_ranges(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """SCH-01: each row starts where the previous one ends; no reversed ranges."""
    tol = float(params.get("tolerance_m", 0.5))
    groups: Dict[str, List[Entity]] = {}
    for et in _entity_types(params):
        for e in store.entities(et):
            groups.setdefault(e.props.get("group", ""), []).append(e)
    for rows in groups.values():
        contiguous = bool(rows and rows[0].props.get("contiguous", True))
        for e in rows:
            a, b = e.chainage_from_m, e.chainage_to_m
            if a is not None and b is not None and b < a - tol:
                yield CheckOutcome(
                    Verdict.FAIL,
                    f"{_label(e)}: range runs backwards",
                    detail=f"To ({b:g} m) is before From ({a:g} m).",
                    evidence=_refs(e, "from", "to"),
                )
        if not contiguous:
            continue
        for prev, nxt in zip(rows, rows[1:], strict=False):
            if prev.chainage_to_m is None or nxt.chainage_from_m is None:
                yield CheckOutcome(
                    Verdict.ALERT,
                    f"{_label(prev)} to {_label(nxt)}: chainage could not be read",
                    evidence=_refs(prev, "to") + _refs(nxt, "from"),
                )
                continue
            delta = nxt.chainage_from_m - prev.chainage_to_m
            if abs(delta) <= tol:
                yield CheckOutcome.passed(f"{_label(prev)} to {_label(nxt)}: contiguous")
                continue
            kind = "gap" if delta > 0 else "overlap"
            yield CheckOutcome(
                Verdict.FAIL,
                f"{kind.capitalize()} of {abs(delta):g} m between {_label(prev)} and {_label(nxt)}",
                detail=(
                    f"{_label(prev)} ends at {prev.props.get('to_text')} and "
                    f"{_label(nxt)} starts at {nxt.props.get('from_text')}."
                ),
                evidence=_refs(prev, "to") + _refs(nxt, "from"),
            )

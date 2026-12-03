"""Checks that compare the same fact across two documents."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterator, List, Optional

from ...models import Entity, EntityType, EvidenceRef, Verdict
from ...store import MemoryStore
from ..base import CheckOutcome


def _tcs(e: Entity) -> Optional[str]:
    """Normalise a TCS label for comparison: 'TCS - 1a' and 'tcs-1A' are the same type."""
    label = re.sub(r"[\s\-_.]", "", str(e.props.get("tcs_no") or "")).upper()
    return label or None


def _refs(e: Entity, suffix: str, *roles: str) -> List[EvidenceRef]:
    return [
        EvidenceRef(evidence_id=e.evidence[r], role=f"{r}_{suffix}")
        for r in roles
        if r in e.evidence
    ]


def _where(e: Entity) -> str:
    return f"{e.props.get('from_text')} to {e.props.get('to_text')}"


def _match(e: Entity, pool: List[Entity], tol: float) -> Optional[Entity]:
    # ponytail: O(n*m) scan, fine for a few hundred rows; sort + bisect if packages grow
    for o in pool:
        if (
            o.chainage_system == e.chainage_system
            and abs(o.chainage_from_m - e.chainage_from_m) <= tol
            and abs(o.chainage_to_m - e.chainage_to_m) <= tol
        ):
            return o
    return None


def tcs_type_agrees(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """X-05: the TCS type for a chainage range is the same in the TCS Schedule and Schedule B."""
    tol = float(params.get("tolerance_m", 0.5))

    def readable(et: EntityType) -> List[Entity]:
        return [
            e
            for e in store.entities(et)
            if e.chainage_from_m is not None and e.chainage_to_m is not None
        ]

    tcs = readable(EntityType.TCS_RANGE)
    sched_b = [e for e in readable(EntityType.SCHEDULE_RANGE) if e.props.get("tcs_no")]
    if not tcs and not sched_b:
        return
    if not tcs or not sched_b:
        have, missing = (tcs, "Schedule B TCS listing") if tcs else (sched_b, "TCS Schedule")
        yield CheckOutcome(
            Verdict.ALERT,
            f"TCS types could not be cross-checked: no {missing} ranges were read",
            detail=f"{len(have)} ranges were read from the other document.",
            evidence=_refs(have[0], "a", "from", "to", "tcs"),
        )
        return

    for e in tcs:
        o = _match(e, sched_b, tol)
        if o is None:
            yield CheckOutcome(
                Verdict.MANUAL_CHECK,
                f"TCS Schedule range {_where(e)} has no matching range in Schedule B",
                detail="The range may be split or merged differently, or missing from Schedule B.",
                evidence=_refs(e, "a", "from", "to", "tcs"),
            )
            continue
        a, b = _tcs(e), _tcs(o)
        if a is None or b is None:
            yield CheckOutcome(
                Verdict.ALERT,
                f"TCS type could not be read for {_where(e)}",
                detail=(
                    f"TCS Schedule: {e.props.get('tcs_no')!r}; "
                    f"Schedule B: {o.props.get('tcs_no')!r}."
                ),
                evidence=_refs(e, "a", "from", "to", "tcs") + _refs(o, "b", "from", "to", "tcs"),
            )
        elif a == b:
            yield CheckOutcome.passed(f"TCS type agrees for {_where(e)}")
        else:
            yield CheckOutcome(
                Verdict.FAIL,
                f"TCS type differs for {_where(e)}",
                detail=(
                    f"TCS Schedule says {e.props.get('tcs_no')!r}; "
                    f"Schedule B says {o.props.get('tcs_no')!r}."
                ),
                evidence=_refs(e, "a", "from", "to", "tcs") + _refs(o, "b", "from", "to", "tcs"),
            )

    for o in sched_b:
        if _match(o, tcs, tol) is None:
            yield CheckOutcome(
                Verdict.MANUAL_CHECK,
                f"Schedule B TCS range {_where(o)} has no matching range in the TCS Schedule",
                detail="The range may be split or merged differently, or missing there.",
                evidence=_refs(o, "b", "from", "to", "tcs"),
            )

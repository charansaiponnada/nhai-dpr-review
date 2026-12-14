"""Checks that compare the same fact across two documents."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, Iterator, List, Optional, Tuple

from ...models import Entity, EntityType, EvidenceRef, Severity, Verdict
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


# X-01 project length ----------------------------------------------------------------------


def _params(store: MemoryStore, name: str) -> List[Entity]:
    found = [e for e in store.entities(EntityType.PARAM) if e.props.get("name") == name]
    return sorted(found, key=lambda e: (e.props.get("source_document", ""), e.props.get("page", 0)))


def _all_refs(e: Entity, suffix: str) -> List[EvidenceRef]:
    return [EvidenceRef(evidence_id=v, role=f"{k}_{suffix}") for k, v in sorted(e.evidence.items())]


def _span(e: Entity) -> float:
    return e.chainage_to_m - e.chainage_from_m


def _km(m: float) -> str:
    return f"{m / 1000:.3f} km"


def project_length_agrees(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """X-01: declared design extent, length claims and TCS Schedule coverage agree.

    Lengths are compared at the precision they are stated in: '12.34 km' agrees with any length
    that rounds to it. Design lengths are compared with the design extent, existing lengths only
    with each other, and a length whose sentence names no system is a manual check unless it
    matches one of them.
    """
    tol = float(params.get("tolerance_m", 0.5))
    major = float(params.get("major_diff_m", 100.0))
    # Each document's widest stated design range is its project extent; narrower ranges in the
    # same document describe stretches. The extent most documents state is the reference.
    widest: Dict[str, Entity] = {}
    for e in _params(store, "project_extent"):
        doc = e.props["source_document"]
        if doc not in widest or _span(e) > _span(widest[doc]):
            widest[doc] = e
    extents = [widest[d] for d in sorted(widest)]
    lengths = _params(store, "project_length")
    tcs = [
        e
        for e in store.entities(EntityType.TCS_RANGE)
        if e.chainage_from_m is not None
        and e.chainage_to_m is not None
        and e.chainage_system == "design"
    ]
    if not extents:
        if lengths or tcs:
            have = (lengths or tcs)[0]
            yield CheckOutcome(
                Verdict.ALERT,
                "Project length could not be cross-checked: no declared design extent found",
                detail="No sentence of the form 'Design Ch. a to Design Ch. b' was read.",
                evidence=_all_refs(have, "a"),
            )
        return
    votes = Counter((e.chainage_from_m, e.chainage_to_m) for e in extents)
    (a0, b0), _ = max(votes.items(), key=lambda kv: (kv[1], kv[0][1] - kv[0][0], -kv[0][0]))
    ref = next(e for e in extents if (e.chainage_from_m, e.chainage_to_m) == (a0, b0))
    span = b0 - a0
    ref_where = f"{ref.props['where']} ({ref.props['text']})"
    for e in extents:
        if e is ref:
            continue
        if abs(e.chainage_from_m - a0) <= tol and abs(e.chainage_to_m - b0) <= tol:
            yield CheckOutcome.passed(f"{e.props['where']}: design extent agrees")
            continue
        if a0 - tol <= e.chainage_from_m and e.chainage_to_m <= b0 + tol:
            yield CheckOutcome(
                Verdict.NA, f"{e.props['where']}: states a stretch inside the project extent"
            )
            continue
        yield CheckOutcome(
            Verdict.FAIL,
            f"{e.props['where']}: declared design extent differs from {ref.props['where']}",
            detail=f"{e.props['text']!r} vs {ref.props['text']!r}.",
            evidence=_all_refs(e, "a") + _all_refs(ref, "b"),
            severity=Severity.MAJOR,
        )

    existing = [e for e in lengths if e.chainage_system == "existing"]

    def agrees(e: Entity, metres: float, other_decimals: int = 3) -> bool:
        half = 0.5 * 10 ** -min(e.props["decimals"], other_decimals) * 1000
        return abs(e.props["value_km"] * 1000 - metres) <= half + tol

    for e in lengths:
        stated = f"{e.props['value_km']} km"
        if e.chainage_system == "design" or (e.chainage_system == "unlabelled" and agrees(e, span)):
            if agrees(e, span):
                yield CheckOutcome.passed(f"{e.props['where']}: design length {stated} agrees")
                continue
            diff = e.props["value_km"] * 1000 - span
            yield CheckOutcome(
                Verdict.FAIL,
                f"{e.props['where']}: design length {stated} differs from the declared extent",
                detail=(
                    f"{ref_where} gives {_km(span)}; the document states {stated} "
                    f"(difference {diff:+.0f} m). Statement: {e.props['text']!r}."
                ),
                evidence=_all_refs(e, "a") + _all_refs(ref, "b"),
                severity=Severity.MAJOR if abs(diff) > major else Severity.MINOR,
            )
            continue
        if e.chainage_system == "existing":
            base = existing[0]
            if e is base or agrees(e, base.props["value_km"] * 1000, base.props["decimals"]):
                yield CheckOutcome.passed(f"{e.props['where']}: existing length {stated} agrees")
                continue
            yield CheckOutcome(
                Verdict.FAIL,
                f"{e.props['where']}: existing length {stated} differs from "
                f"{base.props['value_km']} km in {base.props['where']}",
                detail="Existing lengths are compared only with other existing lengths.",
                evidence=_all_refs(e, "a") + _all_refs(base, "b"),
                severity=Severity.MINOR,
            )
            continue
        match = next(
            (x for x in existing if agrees(e, x.props["value_km"] * 1000, x.props["decimals"])),
            None,
        )
        if match is not None:
            yield CheckOutcome.passed(
                f"{e.props['where']}: length {stated} matches the existing length"
            )
            continue
        yield CheckOutcome(
            Verdict.MANUAL_CHECK,
            f"{e.props['where']}: length {stated} does not say design or existing",
            detail=(
                f"It does not match the design extent ({_km(span)}) or any existing length "
                f"stated elsewhere. Statement: {e.props['text']!r}."
            ),
            evidence=_all_refs(e, "a") + _all_refs(ref, "b"),
        )

    if tcs:
        first = min(tcs, key=lambda e: (e.chainage_from_m, e.id))
        last = max(tcs, key=lambda e: (e.chainage_to_m, e.id))
        for label, e, got, want, role in (
            ("starts", first, first.chainage_from_m, a0, "from"),
            ("ends", last, last.chainage_to_m, b0, "to"),
        ):
            if abs(got - want) <= tol:
                yield CheckOutcome.passed(f"TCS Schedule {label} at the declared extent")
                continue
            yield CheckOutcome(
                Verdict.FAIL,
                f"TCS Schedule {label} at {e.props.get(role + '_text')}, not at the declared "
                f"design extent",
                detail=f"{ref_where}; difference {got - want:+.0f} m.",
                evidence=_refs(e, "a", role) + _all_refs(ref, "b"),
                severity=Severity.MAJOR,
            )


# X-02 / X-03 structures -------------------------------------------------------------------


def _from_kind(store: MemoryStore, e: Entity, kind: str) -> bool:
    ev = e.evidence.get("chainage")
    return ev is not None and store.evidence(ev).locator.kind == kind


def _type_refs(items: List[Entity], suffix: str, n: int = 5) -> List[EvidenceRef]:
    return [
        EvidenceRef(evidence_id=e.evidence["type"], role=f"type_{suffix}")
        for e in items[:n]
        if "type" in e.evidence
    ]


def structure_counts_agree(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """X-02: structure numbers in the Schedule B summary equal the rows in the estimate."""
    counts = sorted(_params(store, "structure_count"), key=lambda e: e.props["type_key"])
    est = [e for e in store.entities(EntityType.STRUCTURE) if _from_kind(store, e, "xlsx")]
    if not counts and not est:
        return
    if not counts or not est:
        have = (counts or est)[0]
        missing = "Schedule B structure summary" if not counts else "estimate structure sheets"
        yield CheckOutcome(
            Verdict.ALERT,
            f"Structure numbers could not be cross-checked: no {missing} read",
            evidence=_all_refs(have, "a"),
        )
        return
    by_type: Dict[str, List[Entity]] = {}
    for e in sorted(est, key=lambda e: e.id):
        by_type.setdefault(e.props["type_key"], []).append(e)
    for c in counts:
        key, name, n = c.props["type_key"], c.props["type"], c.props["count"]
        rows = by_type.get(key, [])
        if n is None:
            yield CheckOutcome(
                Verdict.ALERT,
                f"Schedule B summary: number of {name} could not be read",
                detail=f"Cell reads {c.props['count_text']!r}.",
                evidence=_all_refs(c, "a"),
            )
        elif len(rows) == n:
            yield CheckOutcome.passed(f"{name}: {n} in Schedule B and in the estimate")
        elif not rows:
            yield CheckOutcome(
                Verdict.MANUAL_CHECK,
                f"{name}: Schedule B summary says {n}, none found in the estimate structure sheets",
                detail="They may be costed under another sub-estimate the tool does not read.",
                evidence=_all_refs(c, "a"),
            )
        else:
            sheets = sorted({r.props["where"].split("]")[0] + "]" for r in rows})
            yield CheckOutcome(
                Verdict.FAIL,
                f"{name}: Schedule B summary says {n}, the estimate lists {len(rows)}",
                detail=(
                    f"Counted {len(rows)} rows of type {rows[0].props['type']!r} in "
                    f"{', '.join(sheets)}. See X-03 for the locations that do not match."
                ),
                evidence=_all_refs(c, "a") + _type_refs(rows, "b"),
                severity=Severity.MAJOR,
            )
    summary_keys = {c.props["type_key"] for c in counts}
    for key in sorted(set(by_type) - summary_keys):
        rows = by_type[key]
        yield CheckOutcome(
            Verdict.MANUAL_CHECK,
            f"{rows[0].props['type']}: estimate lists {len(rows)}, Schedule B summary has no line",
            evidence=_type_refs(rows, "a"),
        )


def _greedy(sb: List[Entity], est: List[Entity], window: float, ok) -> List[Tuple[Entity, Entity]]:
    """Nearest-first one-to-one pairing within a window; ties broken by entity id."""
    pairs = sorted(
        (abs(s.chainage_from_m - x.chainage_from_m), s.id, x.id, s, x)
        for s in sb
        for x in est
        if abs(s.chainage_from_m - x.chainage_from_m) <= window and ok(s, x)
    )
    used_s, used_x, out = set(), set(), []
    for _, sid, xid, s, x in pairs:
        if sid not in used_s and xid not in used_x:
            used_s.add(sid)
            used_x.add(xid)
            out.append((s, x))
    return out


def structure_locations_agree(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """X-03: every structure in the estimate is in Schedule B at the same chainage, and back.

    Pairs are made nearest-first within a matching window. A bare 'Chainage' column is used
    only when the pack says which system it is (``unlabelled_chainage_as``); unmatched rows
    from such columns are manual checks, never FAILs.
    """
    tol = float(params.get("tolerance_m", 0.5))
    window = float(params.get("match_window_m", 50.0))
    assume = params.get("unlabelled_chainage_as")

    def usable(e: Entity) -> bool:
        if e.chainage_from_m is None:
            return False
        return e.chainage_system == "design" or (
            e.chainage_system == "unlabelled" and assume == "design"
        )

    structs = sorted(store.entities(EntityType.STRUCTURE), key=lambda e: e.id)
    est = [e for e in structs if _from_kind(store, e, "xlsx") and usable(e)]
    sb_all = [e for e in structs if _from_kind(store, e, "pdf") and usable(e)]
    if not est and not sb_all:
        return
    if not est or not sb_all:
        have = (est or sb_all)[0]
        missing = "estimate structure sheets" if not est else "Schedule B structure tables"
        yield CheckOutcome(
            Verdict.ALERT,
            f"Structure locations could not be cross-checked: no {missing} read",
            evidence=_all_refs(have, "a"),
        )
        return
    # One Schedule B structure per chainage; a design-labelled table wins over an unlabelled one.
    sb: List[Entity] = []
    for e in sorted(sb_all, key=lambda e: (e.chainage_system != "design", e.id)):
        if all(abs(e.chainage_from_m - o.chainage_from_m) > tol for o in sb):
            sb.append(e)
    share = float(params.get("table_type_share", 0.67))
    # Pass 1, types ignored: which estimate type does each Schedule B table mostly match?
    votes: Dict[str, Counter] = {}
    for s, x in _greedy(sb, est, window, lambda s, x: True):
        votes.setdefault(s.props.get("table") or "", Counter())[x.props["type_key"]] += 1
    table_type: Dict[str, Tuple[str, int, int]] = {}
    for table, c in votes.items():
        key, n = c.most_common(1)[0]
        if table and n >= 3 and n >= share * sum(c.values()):
            table_type[table] = (key, n, sum(c.values()))

    def stype(s: Entity) -> Optional[str]:
        return s.props.get("type_key") or table_type.get(s.props.get("table") or "", (None,))[0]

    def type_note(s: Entity) -> str:
        if s.props.get("type_key") or not stype(s):
            return ""
        key, n, total = table_type[s.props["table"]]
        return f" (Schedule B table {s.props['table']} lists {key}: {n} of {total} rows match)"

    # Pass 2: pair only compatible types. Pass 3: leftovers at the same chainage, type differs.
    def compatible(s: Entity, x: Entity) -> bool:
        # A generic heading ('culvert') covers its kinds ('boxculvert', 'pipeculvert').
        t = stype(s)
        return t is None or x.props["type_key"].endswith(t)

    typed = _greedy(sb, est, window, compatible)
    used_s = {s.id for s, _ in typed}
    used_x = {x.id for _, x in typed}
    clash = _greedy(
        [s for s in sb if s.id not in used_s],
        [x for x in est if x.id not in used_x],
        tol,
        lambda s, x: True,
    )
    used_s |= {s.id for s, _ in clash}
    used_x |= {x.id for _, x in clash}
    for s, x in clash:
        yield CheckOutcome(
            Verdict.FAIL,
            f"{x.props['type']} at {s.props['chainage_text']}: structure type differs",
            detail=f"Estimate {x.props['where']} says {x.props['type']!r}; Schedule B "
            f"{s.props['where']} says {s.props.get('type') or stype(s)!r}{type_note(s)}.",
            evidence=_all_refs(x, "estimate") + _all_refs(s, "schedule_b"),
            severity=Severity.MAJOR,
        )
    for s, x in typed:
        d = abs(s.chainage_from_m - x.chainage_from_m)
        name = f"{x.props['type']} at {s.props['chainage_text']}"
        if d <= tol:
            yield CheckOutcome.passed(f"{name}: in Schedule B and the estimate")
            continue
        yield CheckOutcome(
            Verdict.FAIL,
            f"{name}: chainage differs by {d:.0f} m",
            detail=f"Estimate {x.props['where']} has {x.props['chainage_text']}; "
            f"Schedule B {s.props['where']} has {s.props['chainage_text']}.",
            evidence=_all_refs(x, "estimate") + _all_refs(s, "schedule_b"),
            severity=Severity.MINOR,
        )

    def unmatched(e: Entity, here: str, there: str, suffix: str) -> CheckOutcome:
        kind = e.props.get("type") or (stype(e) if suffix == "schedule_b" else None)
        title = (
            f"{kind or 'Structure'} at {e.props['chainage_text']} "
            f"({e.props['where']}) is in the {here} but not in the {there}"
        )
        note = type_note(e) if suffix == "schedule_b" else ""
        if e.chainage_system == "design":
            return CheckOutcome(
                Verdict.FAIL,
                title,
                detail=f"No {there} structure of this type within {window:g} m{note}.",
                evidence=_all_refs(e, suffix),
                severity=Severity.MAJOR,
            )
        return CheckOutcome(
            Verdict.MANUAL_CHECK,
            title,
            detail=f"No {there} structure of this type within {window:g} m{note}. The chainage "
            "column does not say "
            "design or existing, so this is not raised as a FAIL.",
            evidence=_all_refs(e, suffix),
        )

    for x in est:
        if x.id not in used_x:
            yield unmatched(x, "estimate", "Schedule B structure tables", "estimate")
    for s in sb:
        if s.id not in used_s:
            yield unmatched(s, "Schedule B", "estimate structure sheets", "schedule_b")

"""Run the test cases embedded in rule packs against synthetic entities."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import List

from ..chainage import parse_chainage
from ..models import EntityType, Locator
from ..store import MemoryStore
from ..values import parse_number
from .base import RulePack, resolve_check


@dataclass
class PackTestResult:
    rule_id: str
    name: str
    passed: bool
    detail: str = ""


def _build_entities(store: MemoryStore, specs: List[dict]) -> None:
    for i, spec in enumerate(specs, start=1):
        evidence = {}
        kind = spec.get("kind", "pdf")  # locator kind of the evidence: pdf | xlsx
        for role in ("from", "to", "length", "tcs", "at"):
            if spec.get(role) is not None:
                loc = Locator(kind=kind, document="pack-test", page=1)
                key = "chainage" if role == "at" else role
                evidence[key] = store.add_evidence(loc, str(spec[role]), "pack-test").id
        at = parse_chainage(spec.get("at"))
        store.add_entity(
            EntityType(spec.get("type", "TCS_RANGE")),
            f"test-{i}",
            chainage_from_m=at if at is not None else parse_chainage(spec.get("from")),
            chainage_to_m=at if at is not None else parse_chainage(spec.get("to")),
            chainage_system=spec.get("system", "design"),
            props={
                "sr": str(spec.get("sr", i)),
                "tcs_no": spec.get("tcs"),
                "group": spec.get("group", "g"),
                "length_m": parse_number(spec.get("length")),
                "length_text": None if spec.get("length") is None else str(spec["length"]),
                "from_text": None if spec.get("from") is None else str(spec["from"]),
                "to_text": None if spec.get("to") is None else str(spec["to"]),
                "chainage_text": spec.get("at"),
                "where": f"test-{i}",
                **spec.get("props", {}),
            },
            evidence=evidence,
        )


def run_pack_tests(pack: RulePack) -> List[PackTestResult]:
    fn = resolve_check(pack.check)
    results: List[PackTestResult] = []
    for case in pack.tests:
        store = MemoryStore()
        _build_entities(store, case.entities)
        counts = Counter(o.verdict.value for o in fn(store, {**pack.params, **case.params}))
        wrong = {k: (counts.get(k, 0), v) for k, v in case.expect.items() if counts.get(k, 0) != v}
        detail = "" if not wrong else f"got/expected per verdict: {wrong}"
        results.append(PackTestResult(pack.id, case.name, not wrong, detail))
    return results

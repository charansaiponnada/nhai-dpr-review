"""In-memory store used by the CLI and the tests.

The production store is Postgres + PostGIS (see ``db/schema.sql``); both sit behind the same
small interface so rules never depend on the backend.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..models import (
    Entity,
    EntityType,
    Evidence,
    Finding,
    FindingDraft,
    Locator,
    Verdict,
)


class GroundingError(ValueError):
    """A finding referenced evidence that does not exist, or had none."""


class MemoryStore:
    def __init__(self) -> None:
        self._evidence: Dict[str, Evidence] = {}
        self._entities: Dict[str, Entity] = {}
        self._findings: List[Finding] = []
        self.workbooks: List[Any] = []  # WorkbookModel instances (extract.workbook)
        self._n = {"ev": 0, "en": 0, "fi": 0}

    def _next(self, prefix: str) -> str:
        self._n[prefix] += 1
        return f"{prefix}-{self._n[prefix]:06d}"

    # evidence -------------------------------------------------------------------------
    def add_evidence(
        self, locator: Locator, text: str, method: str, confidence: float = 1.0
    ) -> Evidence:
        ev = Evidence(
            id=self._next("ev"), locator=locator, text=text, method=method, confidence=confidence
        )
        self._evidence[ev.id] = ev
        return ev

    def evidence(self, evidence_id: str) -> Evidence:
        return self._evidence[evidence_id]

    def all_evidence(self) -> List[Evidence]:
        return list(self._evidence.values())

    # entities -------------------------------------------------------------------------
    def add_entity(
        self,
        type: EntityType,
        key: str,
        *,
        chainage_from_m: Optional[float] = None,
        chainage_to_m: Optional[float] = None,
        chainage_system: str = "design",
        props: Optional[Dict[str, Any]] = None,
        evidence: Optional[Dict[str, str]] = None,
    ) -> Entity:
        for ev_id in (evidence or {}).values():
            if ev_id not in self._evidence:
                raise GroundingError(f"entity {key!r} references unknown evidence {ev_id}")
        ent = Entity(
            id=self._next("en"),
            type=type,
            key=key,
            chainage_from_m=chainage_from_m,
            chainage_to_m=chainage_to_m,
            chainage_system=chainage_system,
            props=props or {},
            evidence=evidence or {},
        )
        self._entities[ent.id] = ent
        return ent

    def entities(self, type: Optional[EntityType] = None) -> List[Entity]:
        return [e for e in self._entities.values() if type is None or e.type == type]

    # workbooks ------------------------------------------------------------------------
    def add_workbook(self, model: Any) -> None:
        self.workbooks.append(model)

    # findings -------------------------------------------------------------------------
    def add_finding(self, draft: FindingDraft, explained_by: str = "rule") -> Finding:
        """Grounding gate: refuse findings whose evidence is missing or unknown."""
        if draft.verdict == Verdict.FAIL and not draft.evidence:
            raise GroundingError(f"{draft.rule_id}: a FAIL finding needs evidence")
        for ref in draft.evidence:
            if ref.evidence_id not in self._evidence:
                raise GroundingError(
                    f"{draft.rule_id}: unknown evidence {ref.evidence_id} (role {ref.role})"
                )
        finding = Finding(id=self._next("fi"), explained_by=explained_by, **draft.model_dump())
        self._findings.append(finding)
        return finding

    def findings(self) -> List[Finding]:
        return list(self._findings)

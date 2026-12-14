"""Core data model: evidence, entities, findings.

Every finding must point at evidence that exists in the store (the grounding gate lives in
``store.memory.MemoryStore.add_finding``). Verdicts say what the check concluded; severity
applies only to FAIL.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field, model_validator


class Verdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    ALERT = "ALERT"  # inputs missing or unreadable: the check could not run
    MANUAL_CHECK = "MANUAL_CHECK"  # needs an officer's judgement
    NA = "NA"


class Severity(str, Enum):
    CRITICAL = "critical"  # affects approval or safety
    MAJOR = "major"  # changes quantities or cost
    MINOR = "minor"  # no downstream effect
    ADVISORY = "advisory"  # needs judgement


class EntityType(str, Enum):
    TCS_RANGE = "TCS_RANGE"
    SCHEDULE_RANGE = "SCHEDULE_RANGE"
    STRUCTURE = "STRUCTURE"
    HCURVE = "HCURVE"
    VCURVE = "VCURVE"
    BOQ_ITEM = "BOQ_ITEM"
    SUBESTIMATE = "SUBESTIMATE"
    PARAM = "PARAM"
    CITATION = "CITATION"
    CLAIM = "CLAIM"
    SECTION = "SECTION"


BBox = Tuple[float, float, float, float]


class Locator(BaseModel):
    """Where a value lives. Boxes are in unrotated page coordinates."""

    kind: Literal["pdf", "xlsx", "pptx", "kmz", "package"]  # package: the file list itself
    document: str
    page: Optional[int] = None
    bbox: Optional[BBox] = None
    sheet: Optional[str] = None
    cell: Optional[str] = None
    slide: Optional[int] = None
    section_path: Optional[str] = None

    def short(self) -> str:
        if self.kind == "pdf":
            return f"{self.document} p.{self.page}"
        if self.kind == "xlsx":
            return f"{self.document} [{self.sheet}]!{self.cell or ''}".rstrip("!")
        if self.kind == "pptx":
            return f"{self.document} slide {self.slide}"
        if self.kind == "package":
            return f"package file list ({self.document})"
        return self.document


class Evidence(BaseModel):
    id: str
    locator: Locator
    text: str
    method: str  # e.g. pdf-native-table, xlsx-cached-value
    confidence: float = 1.0


class Entity(BaseModel):
    id: str
    type: EntityType
    key: str
    chainage_from_m: Optional[float] = None
    chainage_to_m: Optional[float] = None
    chainage_system: str = "design"  # design | existing
    props: Dict[str, Any] = Field(default_factory=dict)
    evidence: Dict[str, str] = Field(default_factory=dict)  # role -> evidence id


class EvidenceRef(BaseModel):
    evidence_id: str
    role: str  # observed_a, observed_b, criterion, sample ...


class FindingDraft(BaseModel):
    rule_id: str
    verdict: Verdict
    severity: Optional[Severity] = None
    title: str
    detail: str = ""
    suggested_action: str = ""
    evidence: List[EvidenceRef] = Field(default_factory=list)

    @model_validator(mode="after")
    def _severity_only_for_fail(self) -> FindingDraft:
        if self.verdict == Verdict.FAIL and self.severity is None:
            raise ValueError("a FAIL finding needs a severity")
        if self.verdict != Verdict.FAIL and self.severity is not None:
            raise ValueError("severity applies only to FAIL findings")
        return self


class Finding(FindingDraft):
    id: str
    status: Literal["draft", "in_review", "accepted", "rejected", "edited"] = "draft"
    explained_by: Literal["rule", "template", "llm"] = "rule"
    machine_generated: bool = True  # always labelled for officer review


class RuleSummary(BaseModel):
    rule_id: str
    title: str = ""
    checked: int = 0
    passed: int = 0
    failed: int = 0
    alerts: int = 0
    manual_checks: int = 0
    not_applicable: int = 0

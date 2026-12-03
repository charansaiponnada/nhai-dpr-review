"""Rule contract and pack loader.

A rule pack is a YAML file: plain-language interpretation, inputs, parameters, a source label
for any threshold (project | manual | expert), default severity, suggested action and test
cases. The check itself is a Python function under ``nhai_review.rules.checks``; it returns
``CheckOutcome`` objects for every item it examined, passes included, so the report can say
what is consistent as well as what is not.
"""

from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

import yaml
from pydantic import BaseModel, Field

from ..models import EvidenceRef, Severity, Verdict
from ..store import MemoryStore

CHECK_PREFIX = "nhai_review.rules.checks."


@dataclass
class CheckOutcome:
    verdict: Verdict
    title: str
    detail: str = ""
    evidence: List[EvidenceRef] = field(default_factory=list)
    severity: Optional[Severity] = None  # FAIL only; falls back to the pack default

    @classmethod
    def passed(cls, title: str) -> CheckOutcome:
        return cls(Verdict.PASS, title)


CheckFn = Callable[[MemoryStore, Dict[str, Any]], Iterable[CheckOutcome]]


class PackTest(BaseModel):
    name: str
    entities: List[Dict[str, Any]] = Field(default_factory=list)
    params: Dict[str, Any] = Field(default_factory=dict)
    expect: Dict[str, int]  # verdict name -> expected count


class RulePack(BaseModel):
    id: str
    family: str
    stage: int
    title: str
    interpretation: str
    inputs: List[str] = Field(default_factory=list)
    check: str
    params: Dict[str, Any] = Field(default_factory=dict)
    source: str = "project"  # project | manual@<edition> | expert
    severity: Severity = Severity.MINOR
    suggested_action: str = ""
    tests: List[PackTest] = Field(default_factory=list)


def resolve_check(dotted: str) -> CheckFn:
    """Resolve ``module.function`` to a function under nhai_review.rules.checks."""
    module_name, _, func = dotted.rpartition(".")
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", module_name or ""):
        raise ValueError(f"check {dotted!r} must look like 'module.function' under {CHECK_PREFIX}")
    if func.startswith("_"):
        raise ValueError(f"check {dotted!r} must not name a private function")
    try:
        fn = getattr(importlib.import_module(f"{CHECK_PREFIX}{module_name}"), func)
    except (ModuleNotFoundError, AttributeError) as exc:
        raise ValueError(f"unknown check {dotted!r}") from exc
    if not callable(fn):
        raise ValueError(f"check {dotted!r} is not callable")
    return fn


def load_pack(path: Path) -> RulePack:
    return RulePack.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def default_pack_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "rulepacks"


def load_packs(directory: Optional[Path] = None) -> List[RulePack]:
    directory = Path(directory) if directory else default_pack_dir()
    packs = [load_pack(p) for p in sorted(directory.glob("*.yaml"))]
    ids = [p.id for p in packs]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate rule ids in {directory}")
    return sorted(packs, key=lambda p: (p.stage, p.id))

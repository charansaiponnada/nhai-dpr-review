"""Run rule packs over a store: findings for non-PASS outcomes, counts for everything."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Optional

from ..models import Finding, FindingDraft, RuleSummary, Severity, Verdict
from ..store import MemoryStore
from .base import RulePack, resolve_check


@dataclass
class RunResult:
    findings: List[Finding] = field(default_factory=list)
    summaries: List[RuleSummary] = field(default_factory=list)


def run_rules(
    store: MemoryStore, packs: Iterable[RulePack], only: Optional[Iterable[str]] = None
) -> RunResult:
    wanted = set(only) if only else None
    result = RunResult()
    for pack in sorted(packs, key=lambda p: (p.stage, p.id)):
        if wanted and pack.id not in wanted:
            continue
        summary = RuleSummary(rule_id=pack.id, title=pack.title)
        for outcome in resolve_check(pack.check)(store, pack.params):
            summary.checked += 1
            verdict = outcome.verdict
            if verdict == Verdict.PASS:
                summary.passed += 1
                continue
            if verdict == Verdict.NA:
                summary.not_applicable += 1
                continue
            severity: Optional[Severity] = None
            if verdict == Verdict.FAIL:
                summary.failed += 1
                severity = outcome.severity or pack.severity
            elif verdict == Verdict.ALERT:
                summary.alerts += 1
            else:
                summary.manual_checks += 1
            draft = FindingDraft(
                rule_id=pack.id,
                verdict=verdict,
                severity=severity,
                title=outcome.title,
                detail=outcome.detail,
                suggested_action=pack.suggested_action,
                evidence=outcome.evidence,
            )
            result.findings.append(store.add_finding(draft))
        result.summaries.append(summary)
    return result

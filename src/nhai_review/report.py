"""Run outputs: findings.json, report.md and run_manifest.json."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List

from . import __version__
from .models import Finding, RuleSummary, Severity, Verdict
from .rules.base import RulePack
from .store import MemoryStore

SEVERITY_ORDER = [Severity.CRITICAL, Severity.MAJOR, Severity.MINOR, Severity.ADVISORY]
NOTICE = (
    "Machine-generated observations, pending officer review. Nothing in this report is an "
    "approval decision; every finding points at the source value it was read from."
)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(
    package: Path, files: Iterable[Path], packs: Iterable[RulePack], notes: Dict[str, Any]
) -> Dict[str, Any]:
    return {
        "tool": "nhai-review",
        "version": __version__,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "package": package.name,
        "files": [{"name": f.name, "sha256": sha256(f), "bytes": f.stat().st_size} for f in files],
        "rules": [
            {
                "id": p.id,
                "title": p.title,
                "family": p.family,
                "stage": p.stage,
                "source": p.source,
                "severity": p.severity.value,
                "interpretation": " ".join(p.interpretation.split()),
            }
            for p in packs
        ],
        **notes,
    }


def _evidence_line(store: MemoryStore, f: Finding) -> List[str]:
    lines = []
    for ref in f.evidence[:6]:
        ev = store.evidence(ref.evidence_id)
        text = ev.text if len(ev.text) <= 80 else ev.text[:77] + "..."
        lines.append(f"  - {ref.role}: {ev.locator.short()} = `{text}`")
    if len(f.evidence) > 6:
        lines.append(f"  - ... {len(f.evidence) - 6} more")
    return lines


def render_markdown(
    store: MemoryStore,
    findings: List[Finding],
    summaries: List[RuleSummary],
    manifest: Dict[str, Any],
) -> str:
    out = [f"# DPR review: {manifest['package']}", "", f"_{NOTICE}_", ""]
    sev = Counter(f.severity for f in findings if f.verdict == Verdict.FAIL)
    other = Counter(f.verdict for f in findings if f.verdict != Verdict.FAIL)
    out += ["## Summary", "", "| Severity | Findings |", "|---|---|"]
    out += [f"| {s.value} | {sev.get(s, 0)} |" for s in SEVERITY_ORDER]
    out += [
        "",
        f"Alerts (could not check): {other.get(Verdict.ALERT, 0)}. "
        f"Manual checks: {other.get(Verdict.MANUAL_CHECK, 0)}.",
        "",
    ]
    out += [
        "## Rule results",
        "",
        "| Rule | Check | Checked | Passed | Failed | Alerts |",
        "|---|---|---|---|---|---|",
    ]
    out += [
        f"| {s.rule_id} | {s.title} | {s.checked} | {s.passed} | {s.failed} | {s.alerts} |"
        for s in summaries
    ]
    out += [
        "",
        "A pass is a result too: it means the rule ran on that item and found it consistent.",
        "",
    ]
    out += ["## Findings", ""]
    ranked = sorted(
        findings,
        key=lambda f: (
            0 if f.verdict == Verdict.FAIL else 1,
            SEVERITY_ORDER.index(f.severity) if f.severity else 9,
            f.rule_id,
        ),
    )
    if not ranked:
        out.append("No findings.")
    for f in ranked:
        tag = f.severity.value if f.severity else f.verdict.value.lower()
        out.append(f"- **[{f.rule_id}] {f.title}** ({tag})")
        if f.detail:
            out.append(f"  - {f.detail}")
        if f.suggested_action:
            out.append(f"  - Suggested action: {' '.join(f.suggested_action.split())}")
        out += _evidence_line(store, f)
    return "\n".join(out) + "\n"


def write_outputs(
    out_dir: Path,
    store: MemoryStore,
    findings: List[Finding],
    summaries: List[RuleSummary],
    manifest: Dict[str, Any],
) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    used = {r.evidence_id for f in findings for r in f.evidence}
    payload = {
        "notice": NOTICE,
        "findings": [f.model_dump(mode="json") for f in findings],
        "evidence": [store.evidence(i).model_dump(mode="json") for i in sorted(used)],
        "rule_summaries": [s.model_dump(mode="json") for s in summaries],
    }
    paths = {
        "findings": out_dir / "findings.json",
        "report": out_dir / "report.md",
        "manifest": out_dir / "run_manifest.json",
    }
    paths["findings"].write_text(json.dumps(payload, indent=2), encoding="utf-8")
    paths["report"].write_text(
        render_markdown(store, findings, summaries, manifest), encoding="utf-8"
    )
    paths["manifest"].write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return paths

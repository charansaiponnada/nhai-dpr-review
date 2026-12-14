"""Package-level checks: expected documents present, duplicate pages."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterator, List

from ...models import Entity, EntityType, EvidenceRef, Verdict
from ...store import MemoryStore
from ..base import CheckOutcome


def _named(store: MemoryStore, name: str) -> List[Entity]:
    found = [e for e in store.entities(EntityType.PARAM) if e.props.get("name") == name]
    return sorted(found, key=lambda e: e.id)


def expected_documents(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """PKG-01: each document type the pack lists is matched by at least one file name."""
    files = _named(store, "package_file")
    if not files:
        return
    listing = [EvidenceRef(evidence_id=v, role="listing") for v in files[0].evidence.values()]
    for spec in params.get("documents", []):
        rx = re.compile(spec["pattern"], re.I)
        hits = [f.props["file"] for f in files if rx.search(f.props["file"])]
        if hits:
            yield CheckOutcome.passed(f"{spec['name']}: {hits[0]}")
            continue
        yield CheckOutcome(
            Verdict.FAIL,
            f"{spec['name']} not found in the package",
            detail=f"No file name matches {spec['pattern']!r} among {len(files)} files.",
            evidence=listing,
        )


def duplicate_pages(store: MemoryStore, params: Dict[str, Any]) -> Iterator[CheckOutcome]:
    """PKG-03: pages whose full text is identical, within or across documents.

    Consecutive duplicated pages (p95-100 of one document repeating p137-142 of another) are
    reported once, as one run.
    """
    groups: Dict[str, List[Entity]] = {}
    for e in _named(store, "page_hash"):
        groups.setdefault(e.props["hash"], []).append(e)
    runs: List[List[List[Entity]]] = []  # each run: list of duplicate groups, page by page
    for h in sorted(groups, key=lambda h: groups[h][0].id):
        pages = groups[h]
        if len(pages) == 1:
            yield CheckOutcome.passed(f"{pages[0].props['where']}: unique")
            continue
        prev = runs[-1][-1] if runs else None
        if (
            prev is not None
            and len(prev) == len(pages)
            and all(
                a.props.get("source_document") == b.props.get("source_document")
                and b.props.get("page", 0) == a.props.get("page", 0) + 1
                for a, b in zip(prev, pages, strict=True)
            )
        ):
            runs[-1].append(pages)
        else:
            runs.append([pages])
    for run in runs:
        first, last = run[0], run[-1]
        spans = []
        for a, b in zip(first, last, strict=True):
            doc, p1, p2 = a.props.get("source_document"), a.props.get("page"), b.props.get("page")
            spans.append(f"{doc} p{p1}" + (f"-{p2}" if p2 != p1 else ""))
        what = "Same page" if len(run) == 1 else f"{len(run)} consecutive pages"
        yield CheckOutcome(
            Verdict.FAIL,
            f"{what} repeated: {'; '.join(spans[:6])}",
            detail="Identical text may be a repeated annexure, a copy-paste or a stale page.",
            evidence=[
                EvidenceRef(evidence_id=ev, role=f"copy_{i}")
                for i, p in enumerate(first[:6], start=1)
                for ev in p.evidence.values()
            ],
        )

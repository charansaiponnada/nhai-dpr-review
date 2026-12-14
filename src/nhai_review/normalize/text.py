"""Facts read from PDF running text: declared project extent, project-length claims, page hashes.

Each fact keeps the page it came from and the sentence fragment that states it. Length claims
are tagged with the chainage system the sentence names (design, existing or unlabelled) so a
rule never compares a design length with an existing one (AGENTS.md rule 7).
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Dict, Iterable, List

import pymupdf

from ..chainage import parse_chainage
from ..models import EntityType, Locator
from ..store import MemoryStore

_CH = r"(\d{1,3}\s*[+/]\s*\d{3}(?:\.\d+)?)"
EXTENT = re.compile(
    rf"design\s*ch(?:ainage)?\.?\s*(?:km\.?\s*)?{_CH}\s*(?:km)?\s*to\s*"
    rf"(?:design\s*ch(?:ainage)?\.?\s*)?(?:km\.?\s*)?{_CH}",
    re.I,
)
LENGTH = re.compile(
    r"(?:road|project|corridor|highway|alignment)?\s*length\b[^.\d]{0,45}?(\d{1,3}\.\d{1,3})\s*km\b",
    re.I,
)
# A length that is only part of the project, not the whole of it.
PARTIAL = re.compile(
    r"lies|passes|district|forest|sanctuary|zone|realign|bypass|right of way|row\b|of which", re.I
)
MIN_PAGE_CHARS = 300  # pages shorter than this (covers, dividers) are not compared for PKG-03


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _system(before: str) -> str:
    """Nearest of 'design'/'proposed' or 'existing' in the words before a length."""
    last = {
        "design": max((m.end() for m in re.finditer(r"design|proposed", before, re.I)), default=-1),
        "existing": max((m.end() for m in re.finditer(r"existing", before, re.I)), default=-1),
    }
    best = max(last, key=lambda k: last[k])
    return best if last[best] >= 0 else "unlabelled"


def _decimals(text: str) -> int:
    return len(text.split(".", 1)[1]) if "." in text else 0


def read_pages(path: Path) -> List[str]:
    with pymupdf.open(path) as doc:
        return [page.get_text() for page in doc]


def text_facts(store: MemoryStore, document: str, pages: Iterable[str]) -> Dict[str, int]:
    """PARAM entities for the declared design extent and length claims, one per distinct fact.

    The first statement of each distinct fact in a document is kept; repeats in running
    headers would add nothing.
    """
    seen = set()
    stats = {"extents": 0, "lengths": 0, "pages": 0}
    for pno, raw in enumerate(pages, start=1):
        text = _clean(raw)
        stats["pages"] += 1
        for m in EXTENT.finditer(text):
            a = parse_chainage(m.group(1).replace("/", "+"))
            b = parse_chainage(m.group(2).replace("/", "+"))
            if a is None or b is None or ("extent", a, b) in seen:
                continue
            seen.add(("extent", a, b))
            ev = _ev(store, document, pno, m.group(0))
            store.add_entity(
                EntityType.PARAM,
                f"{document}#extent#{pno}",
                chainage_from_m=a,
                chainage_to_m=b,
                chainage_system="design",
                props={
                    "name": "project_extent",
                    "source_document": document,
                    "page": pno,
                    "where": f"{document} p{pno}",
                    "text": m.group(0),
                },
                evidence={"statement": ev},
            )
            stats["extents"] += 1
        for m in LENGTH.finditer(text):
            after = text[m.end() : m.end() + 25]
            before = text[max(0, m.start() - 60) : m.start(1)]
            if PARTIAL.search(after) or PARTIAL.search(before):
                continue
            value_km = float(m.group(1))
            system = _system(before)
            if ("length", value_km, system) in seen:
                continue
            seen.add(("length", value_km, system))
            fragment = text[max(0, m.start() - 40) : m.end()]
            ev = _ev(store, document, pno, fragment)
            store.add_entity(
                EntityType.PARAM,
                f"{document}#length#{pno}#{m.start()}",
                chainage_system=system,
                props={
                    "name": "project_length",
                    "value_km": value_km,
                    "decimals": _decimals(m.group(1)),
                    "source_document": document,
                    "page": pno,
                    "where": f"{document} p{pno}",
                    "text": fragment,
                },
                evidence={"statement": ev},
            )
            stats["lengths"] += 1
    return stats


def _ev(store: MemoryStore, document: str, page: int, text: str) -> str:
    loc = Locator(kind="pdf", document=document, page=page)
    return store.add_evidence(loc, text, "pdf-text").id


def page_hash_entities(store: MemoryStore, document: str, pages: Iterable[str]) -> int:
    """PARAM 'page_hash' for every page with enough text to be worth comparing (PKG-03)."""
    n = 0
    for pno, raw in enumerate(pages, start=1):
        text = _clean(raw)
        if len(text) < MIN_PAGE_CHARS:
            continue
        ev = _ev(store, document, pno, text[:160])
        store.add_entity(
            EntityType.PARAM,
            f"{document}#page#{pno}",
            props={
                "name": "page_hash",
                "hash": hashlib.sha1(text.encode("utf-8")).hexdigest(),
                "source_document": document,
                "page": pno,
                "where": f"{document} p{pno}",
            },
            evidence={"page": ev},
        )
        n += 1
    return n


def package_files(store: MemoryStore, names: List[str]) -> None:
    """PARAM 'package_file' per file, with the file list as evidence."""
    listing = "\n".join(names)
    for name in names:
        ev = store.add_evidence(Locator(kind="package", document=name), listing, "package-listing")
        store.add_entity(
            EntityType.PARAM,
            f"package#{name}",
            props={"name": "package_file", "file": name},
            evidence={"listing": ev.id},
        )

"""Page probes, quality score and routing (design doc, section 6.2).

Thresholds are defaults chosen from a page inventory of a real DPR package: table pages carry
up to about 1,200 vector paths, CAD drawing pages 1,500 and up. They are heuristics; change them
through ``Thresholds`` and keep the page quality record so decisions stay visible.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

_CID = re.compile(r"\(cid:\d+\)")


@dataclass
class Thresholds:
    min_text_chars: int = 20
    garbage_ocr: float = 0.2
    cad_paths: int = 1500
    vision_paths: int = 500


@dataclass
class PageProbe:
    text_chars: int
    garbage_ratio: float = 0.0
    vector_paths: int = 0
    images: int = 0
    table_candidates: int = 0


def garbage_ratio(text: str) -> float:
    """Share of characters that are replacement, private-use, control or (cid:n) debris.

    A page can have many characters and still be unreadable; this catches broken font maps.
    """
    visible = sum(1 for c in text if not c.isspace())
    if not visible:
        return 0.0
    bad = sum(len(m.group(0)) for m in _CID.finditer(text))
    stripped = _CID.sub("", text)
    bad += sum(
        1
        for c in stripped
        if not c.isspace() and (c == "\ufffd" or 0xE000 <= ord(c) <= 0xF8FF or ord(c) < 32)
    )
    return min(1.0, bad / visible)


def probe_page(page, *, count_paths: bool = True, detect_tables: bool = False) -> PageProbe:
    text = page.get_text("text")
    return PageProbe(
        text_chars=len(text.strip()),
        garbage_ratio=garbage_ratio(text),
        vector_paths=len(page.get_drawings()) if count_paths else 0,
        images=len(page.get_images()),
        table_candidates=len(page.find_tables().tables) if detect_tables else 0,
    )


def route(probe: PageProbe, th: Optional[Thresholds] = None) -> str:
    """Return one of: blank, ocr, vision, cad, table, text."""
    th = th or Thresholds()
    if probe.text_chars >= th.min_text_chars and probe.garbage_ratio > th.garbage_ocr:
        return "ocr"  # a text layer exists but is unreadable
    if probe.text_chars < th.min_text_chars:
        if probe.images > 0:
            return "ocr"
        if probe.vector_paths >= th.vision_paths:
            return "vision"  # outlined text: many paths, no text
        return "blank"
    if probe.vector_paths >= th.cad_paths and probe.table_candidates == 0:
        return "cad"
    if probe.table_candidates:
        return "table"
    return "text"

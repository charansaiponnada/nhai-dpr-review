"""PyMuPDF adapters. Thin on purpose: everything testable lives in ``tables``."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Optional

import pymupdf

from .tables import RawTable

CAPTION_BAND = 70.0  # points above a table searched for its heading


def extract_raw_tables(path, pages: Optional[Iterable[int]] = None) -> List[RawTable]:
    """Run ``find_tables`` on the given 1-based pages (all pages by default).

    Note: boxes are in the page's coordinate system as PyMuPDF reports them. Rotated pages
    need the page rotation matrix applied at render time (see docs/design.md, section 6.6).
    """
    path = Path(path)
    out: List[RawTable] = []
    with pymupdf.open(path) as doc:
        page_numbers = list(pages) if pages is not None else range(1, len(doc) + 1)
        for pno in page_numbers:
            page = doc[pno - 1]
            for table in page.find_tables().tables:
                rows = table.extract()
                bboxes = [list(r.cells) for r in table.rows]
                if len(bboxes) != len(rows):
                    bboxes = None  # shapes disagree: fall back to positional labels
                top = table.bbox[1]
                band = pymupdf.Rect(0, max(0, top - CAPTION_BAND), page.rect.width, top)
                caption = " ".join(page.get_text("text", clip=band).split())
                out.append(
                    RawTable(page=pno, rows=rows, bboxes=bboxes, source=path.name, caption=caption)
                )
    return out

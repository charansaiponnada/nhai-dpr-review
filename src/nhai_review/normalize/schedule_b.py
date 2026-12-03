"""Turn collapsed Schedule B chainage-range tables into SCHEDULE_RANGE entities.

Schedule B contains many table shapes; we only emit entities for tables that clearly expose
From/To/Length chainage-range columns. Other tables remain visible via extraction stats and
future normalizers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from ..chainage import parse_chainage
from ..extract.tables import CollapsedTable
from ..models import Entity, EntityType, Locator
from ..store import MemoryStore
from ..values import parse_number
from .schedule import range_columns


@dataclass
class NormalizeResult:
    entities: List[Entity] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    table_label: str = ""


def _clean_label(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def _table_label(table: CollapsedTable) -> str:
    for row in table.rows[:3]:
        for cell in row.cells[:2]:
            if not cell:
                continue
            text = _clean_label(cell)
            if re.search(r"\b(table|schedule)\b", text, re.I) and len(text) <= 80:
                return text
    return f"{table.document} p{table.page_first}"


def _cell_evidence(store, table: CollapsedTable, row, col: Optional[int], confidence: float):
    if col is None or row.cells[col] is None:
        return None
    loc = Locator(kind="pdf", document=table.document, page=row.page, bbox=row.bboxes[col])
    return store.add_evidence(loc, row.cells[col], "pdf-native-table", confidence)


def _candidate_columns(table: CollapsedTable, pattern: str) -> List[int]:
    rx = re.compile(pattern, re.I)
    return [i for i, label in enumerate(table.labels) if rx.search(label)]


def _pick_length_column(table: CollapsedTable) -> Tuple[Optional[int], Optional[str], bool]:
    candidates = _candidate_columns(table, r"length")
    if not candidates:
        return None, "no length column", False
    total = [c for c in candidates if re.search(r"total\s*length", table.labels[c], re.I)]
    if total:
        return total[0], None, len(candidates) > 1
    non_side = [
        c
        for c in candidates
        if not re.search(r"\b(lhs|rhs|left|right|side)\b", table.labels[c], re.I)
    ]
    if len(non_side) == 1:
        return non_side[0], None, len(candidates) > 1
    if len(candidates) == 1:
        return candidates[0], None, False
    label = table.labels[candidates[0]]
    return (
        candidates[0],
        (
            f"multiple length columns present ({', '.join(table.labels[c] for c in candidates)}); "
            f"used {label!r} but marked ambiguous"
        ),
        True,
    )


def schedule_b_ranges_from_table(
    table: CollapsedTable, store: MemoryStore, *, confidence: float = 1.0
) -> NormalizeResult:
    res = NormalizeResult(table_label=_table_label(table))
    c_from, c_to, system = range_columns(table)
    c_len, length_note, length_ambiguous = _pick_length_column(table)
    c_sr = table.find_col(r"^sr")
    c_tcs = table.find_col(r"\btcs\b")
    if c_from is None or c_to is None or c_len is None:
        return res
    if length_note and "multiple length columns present" in length_note:
        pages = f"{table.page_first}-{table.page_last}"
        res.problems.append(f"{table.document} p{pages}: {length_note}")

    group = f"{table.document}#{res.table_label}#p{table.page_first}-{table.page_last}"
    for idx, row in enumerate(table.rows, start=1):
        cells = row.cells
        sr = cells[c_sr] if c_sr is not None else str(idx)
        ev = {
            role: _cell_evidence(store, table, row, col, confidence)
            for role, col in (("from", c_from), ("to", c_to), ("length", c_len), ("tcs", c_tcs))
        }
        a = parse_chainage(cells[c_from])
        b = parse_chainage(cells[c_to])
        length = parse_number(cells[c_len])
        length_label = table.labels[c_len]
        if length is not None and re.search(r"\bkm\b|\(km\)", length_label, re.I):
            length = length * 1000.0
        if a is None and b is None and length is None:
            continue
        entity = store.add_entity(
            EntityType.SCHEDULE_RANGE,
            f"{res.table_label}:{sr}@{cells[c_from] or '?'}-{cells[c_to] or '?'}",
            chainage_from_m=a,
            chainage_to_m=b,
            chainage_system=system,
            props={
                "sr": sr,
                "tcs_no": cells[c_tcs] if c_tcs is not None else None,
                "length_m": None if length_ambiguous else length,
                "length_m_raw": length,
                "from_text": cells[c_from],
                "to_text": cells[c_to],
                "length_text": cells[c_len],
                "group": group,
                "table_label": res.table_label,
                "page": row.page,
                "source_document": table.document,
                "contiguous": False,
                "length_column": table.labels[c_len],
                "length_ambiguous": length_ambiguous,
            },
            evidence={k: v.id for k, v in ev.items() if v is not None},
        )
        res.entities.append(entity)
    return res

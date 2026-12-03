"""Turn a collapsed TCS-schedule-like table into TCS_RANGE entities with evidence."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from ..chainage import parse_chainage
from ..extract.tables import CollapsedTable
from ..models import Entity, EntityType, Locator
from ..store import MemoryStore
from ..values import parse_number


@dataclass
class NormalizeResult:
    entities: List[Entity] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)


def _cell_evidence(store, table: CollapsedTable, row, col: Optional[int], confidence: float):
    if col is None or row.cells[col] is None:
        return None
    loc = Locator(kind="pdf", document=table.document, page=row.page, bbox=row.bboxes[col])
    return store.add_evidence(loc, row.cells[col], "pdf-native-table", confidence)


def range_columns(table: CollapsedTable) -> Tuple[Optional[int], Optional[int], str]:
    """From/To columns and their chainage system, preferring design over existing chainage.

    Tables that list both systems side by side must not mix them (AGENTS.md rule 7).
    Unlabelled From/To columns are taken as design chainage.
    """
    for system in ("design", "existing"):
        c_from = table.find_col(rf"{system}.*\bfrom\b")
        c_to = table.find_col(rf"{system}.*\bto\b")
        if c_from is not None and c_to is not None:
            return c_from, c_to, system
    return table.find_col(r"\bfrom\b"), table.find_col(r"\bto\b"), "design"


def tcs_ranges_from_table(
    table: CollapsedTable, store: MemoryStore, *, confidence: float = 1.0
) -> NormalizeResult:
    """Read From / To / Length (and TCS No., Sr. No.) columns into TCS_RANGE entities.

    Cells that cannot be read still produce an entity (chainage None) so that rules can raise
    an ALERT instead of the row silently disappearing.
    """
    res = NormalizeResult()
    c_from, c_to, system = range_columns(table)
    c_len = table.find_col(r"length")
    c_tcs = table.find_col(r"tcs")
    c_sr = table.find_col(r"^sr")
    c_desc = table.find_col(r"descr")
    missing = [n for n, c in (("From", c_from), ("To", c_to), ("Length", c_len)) if c is None]
    if missing:
        res.problems.append(f"{table.document}: columns not found: {', '.join(missing)}")
        return res

    group = f"{table.document}#p{table.page_first}"
    for row in table.rows:
        cells = row.cells

        ev = {
            role: _cell_evidence(store, table, row, col, confidence)
            for role, col in (("from", c_from), ("to", c_to), ("length", c_len), ("tcs", c_tcs))
        }
        a = parse_chainage(cells[c_from])
        b = parse_chainage(cells[c_to])
        length = parse_number(cells[c_len])
        sr = cells[c_sr] if c_sr is not None else None
        tcs = cells[c_tcs] if c_tcs is not None else None
        entity = store.add_entity(
            EntityType.TCS_RANGE,
            f"{tcs or 'range'}@{cells[c_from] or '?'}",
            chainage_from_m=a,
            chainage_to_m=b,
            chainage_system=system,
            props={
                "sr": sr,
                "tcs_no": tcs,
                "length_m": length,
                "from_text": cells[c_from],
                "to_text": cells[c_to],
                "length_text": cells[c_len],
                "description": cells[c_desc] if c_desc is not None else None,
                "group": group,
                "page": row.page,
                "contiguous": True,
            },
            evidence={k: v.id for k, v in ev.items() if v is not None},
        )
        res.entities.append(entity)
    return res

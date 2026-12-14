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
from .estimate import type_key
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


def _length_m(table: CollapsedTable, cells, col: int) -> Optional[float]:
    value = parse_number(cells[col])
    if value is not None and re.search(r"\bkm\b|\(km\)", table.labels[col], re.I):
        value *= 1000.0
    return value


def schedule_b_ranges_from_table(
    table: CollapsedTable, store: MemoryStore, *, confidence: float = 1.0
) -> NormalizeResult:
    res = NormalizeResult(table_label=_table_label(table))
    c_from, c_to, system = range_columns(table)
    c_len, length_note, length_ambiguous = _pick_length_column(table)
    len_cols = _candidate_columns(table, r"length")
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
        length = _length_m(table, cells, c_len)
        # Every length column with its value, so SCH-02 can tell which one (if any) is the span.
        candidates = (
            [[table.labels[c], _length_m(table, cells, c)] for c in len_cols]
            if length_ambiguous
            else []
        )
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
                "length_candidates": candidates,
            },
            evidence={k: v.id for k, v in ev.items() if v is not None},
        )
        res.entities.append(entity)
    return res


# Structure names as Schedule B headings write them; more specific names first.
STRUCTURE_WORDS = [
    (r"canal\s*syphon", "Canal Syphon"),
    (r"light vehicle underpass|\blvup\b", "LVUP"),
    (r"small vehicle underpass|\bsvup\b", "SVUP"),
    (r"pedestrian underpass|\bpup\b", "PUP"),
    (r"vehicle overpass|\bvop\b", "VOP"),
    (r"vehicle underpass|\bvup\b", "VUP"),
    (r"\bfob\b|foot over bridge", "FOB"),
    (r"flyover", "Flyover"),
    (r"box culvert", "Box Culvert"),
    (r"pipe culvert", "Pipe Culvert"),
    (r"minor bridge", "Minor Bridge"),
    (r"major bridge", "Major Bridge"),
    (r"\brob\b|road over bridge", "ROB"),
    (r"\brub\b|road under bridge", "RUB"),
    (r"culvert", "Culvert"),
]


def caption_type(caption: str) -> Optional[str]:
    """The structure named closest to the end of a table's heading, or None."""
    best = None  # (end position, -rank, name)
    for rank, (pattern, name) in enumerate(STRUCTURE_WORDS):
        for m in re.finditer(pattern, caption or "", re.I):
            cand = (m.end(), -rank, name)
            best = cand if best is None or cand > best else best
    return best[2] if best else None


def schedule_b_structures_from_table(
    table: CollapsedTable, store: MemoryStore, *, confidence: float = 1.0
) -> NormalizeResult:
    """STRUCTURE per row of a table listing structures at a single chainage.

    A structure table has one chainage column (no From/To) and a span, opening or structure
    column; junction lists are excluded. The structure type comes from a type column when the
    table has one, else from the structure named in the table's heading, else None.
    """
    res = NormalizeResult(table_label=_table_label(table))
    c_from, c_to, _ = range_columns(table)
    if c_from is not None and c_to is not None:
        return res
    if table.find_col(r"junction|crossroad|leads to") is not None:
        return res
    c_ch = table.find_col(r"chainage|location")
    c_kind = table.find_col(r"span|opening|vent|culvert|structure|fob")
    if c_ch is None or c_kind is None:
        return res
    ch_label = table.labels[c_ch]
    system = "design" if re.search(r"design", ch_label, re.I) else "unlabelled"
    if re.search(r"existing", ch_label, re.I):
        system = "existing"
    c_type = table.find_col(r"culvert\s*/?\s*type|^structure$|structure\s*$")
    c_sr = table.find_col(r"^s[rl]")
    heading_type = caption_type(table.caption) if c_type is None else None
    first = next((r.cells[c_ch] for r in table.rows if parse_chainage(r.cells[c_ch])), "?")
    table_key = f"{table.document} p{table.page_first}-{table.page_last} from {first}"
    for idx, row in enumerate(table.rows, start=1):
        cells = row.cells
        chainage = parse_chainage(cells[c_ch])
        if chainage is None:
            continue
        ev = {
            role: _cell_evidence(store, table, row, col, confidence)
            for role, col in (("chainage", c_ch), ("type", c_type))
        }
        raw_type = cells[c_type] if c_type is not None else heading_type
        if heading_type:
            loc = Locator(kind="pdf", document=table.document, page=table.page_first)
            ev["type"] = store.add_evidence(loc, table.caption[-160:], "pdf-table-heading")
        res.entities.append(
            store.add_entity(
                EntityType.STRUCTURE,
                f"{table.document}#p{row.page}#{cells[c_sr] if c_sr is not None else idx}",
                chainage_from_m=chainage,
                chainage_to_m=chainage,
                chainage_system=system,
                props={
                    "type": raw_type,
                    "type_key": type_key(raw_type) if raw_type else None,
                    "chainage_text": cells[c_ch],
                    "source_document": table.document,
                    "where": f"{res.table_label} p{row.page}",
                    "table": table_key,
                },
                evidence={k: v.id for k, v in ev.items() if v is not None},
            )
        )
    return res


def schedule_b_structure_counts(
    table: CollapsedTable, store: MemoryStore, *, confidence: float = 1.0
) -> NormalizeResult:
    """PARAM 'structure_count' per row of the summary table (structure name, total numbers).

    A dash means none (0). A count that is neither a number nor a dash stays None.
    """
    res = NormalizeResult(table_label=_table_label(table))
    c_name = table.find_col(r"name of.*structure|^structure")
    c_num = table.find_col(r"total\s*numbers|\bnos\b|number")
    if c_name is None or c_num is None or table.find_col(r"chainage") is not None:
        return res
    for row in table.rows:
        name, raw = row.cells[c_name], row.cells[c_num]
        if not name:
            continue
        count = 0.0 if raw and raw.strip() in ("-", "–", "Nil", "nil") else parse_number(raw)
        ev = {
            role: _cell_evidence(store, table, row, col, confidence)
            for role, col in (("name", c_name), ("count", c_num))
        }
        res.entities.append(
            store.add_entity(
                EntityType.PARAM,
                f"{table.document}#structure_count#{type_key(name)}",
                props={
                    "name": "structure_count",
                    "type": _clean_label(name),
                    "type_key": type_key(name),
                    "count": None if count is None else int(count),
                    "count_text": raw,
                    "source_document": table.document,
                    "where": f"{res.table_label} p{row.page}",
                },
                evidence={k: v.id for k, v in ev.items() if v is not None},
            )
        )
    return res

"""Table collapse: turn raw ``find_tables`` output into clean, labelled rows.

Raw PDF tables from the sample package show four problems this module fixes:

1. merged cells come back as ``None`` and leave empty grid columns;
2. headers span 2 to 4 rows, with spanning labels ('Chainage (km)') above leaf labels
   ('From', 'To') that are not aligned with the data columns;
3. a table can continue on the next page with no header at all;
4. composite cells such as ``10.00 (LHS)/ 7.50 (RHS)``.

When cell boxes are available, header labels are assigned to data columns by horizontal
overlap, which is robust to merged cells. Without boxes (for example tables read from
a deck) a positional fallback is used. A verification gate then decides whether the table can
be trusted; a failing table is escalated, never silently used.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from ..chainage import parse_chainage
from ..values import parse_lhs_rhs, parse_number

BBox = Tuple[float, float, float, float]
_WS = re.compile(r"\s+")
_SERIAL = re.compile(r"^\d{1,4}$")


def clean(value) -> Optional[str]:
    if value is None:
        return None
    s = _WS.sub(" ", str(value)).strip()
    return s or None


@dataclass
class RawTable:
    page: int  # 1-based
    rows: List[List[Optional[str]]]
    bboxes: Optional[List[List[Optional[BBox]]]] = None  # same shape as rows
    source: str = ""
    caption: str = ""  # text just above the table on its page (the table's heading)

    @property
    def ncols(self) -> int:
        return max((len(r) for r in self.rows), default=0)


@dataclass
class TableRow:
    cells: List[Optional[str]]
    bboxes: List[Optional[BBox]]
    page: int


@dataclass
class CollapsedTable:
    document: str
    page_first: int
    page_last: int
    labels: List[str]
    rows: List[TableRow]
    kept_columns: List[int]
    grid_cols: int
    header_rows: int
    continued: bool = False
    caption: str = ""

    def find_col(self, pattern: str) -> Optional[int]:
        rx = re.compile(pattern, re.I)
        for i, label in enumerate(self.labels):
            if rx.search(label):
                return i
        return None

    def records(self) -> List[Dict[str, Optional[str]]]:
        return [dict(zip(self.labels, r.cells, strict=False)) for r in self.rows]


# ---- header detection -------------------------------------------------------------------


def _is_numbering_row(row: Sequence[Optional[str]]) -> bool:
    """A row like 1 | 2 | 3 | 4 that numbers the columns (not a data row)."""
    vals = [v for v in row if v]
    if len(vals) < 3 or not all(re.fullmatch(r"\d{1,2}", v) for v in vals):
        return False
    nums = [int(v) for v in vals]
    return all(b > a for a, b in zip(nums, nums[1:], strict=False))


def _is_data_row(row: Sequence[Optional[str]]) -> bool:
    first = row[0] if row else None
    return (
        bool(first and _SERIAL.match(first))
        and sum(1 for v in row if v) >= 2
        and not (_is_numbering_row(row))
    )


def _first_data_row(rows: Sequence[Sequence[Optional[str]]]) -> Optional[int]:
    for i, row in enumerate(rows):
        if _is_data_row(row):
            return i
    return None


# ---- label assignment ---------------------------------------------------------------------


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _column_intervals(
    data_bboxes: Sequence[Sequence[Optional[BBox]]], kept: Sequence[int]
) -> Optional[Dict[int, Tuple[float, float]]]:
    out: Dict[int, Tuple[float, float]] = {}
    for k in kept:
        bbs = [row[k] for row in data_bboxes if k < len(row) and row[k] is not None]
        if not bbs:
            return None
        out[k] = (statistics.median(b[0] for b in bbs), statistics.median(b[2] for b in bbs))
    return out


def _labels_by_overlap(
    header: Sequence[Sequence[Optional[str]]],
    header_bboxes: Sequence[Sequence[Optional[BBox]]],
    kept: Sequence[int],
    intervals: Dict[int, Tuple[float, float]],
) -> Dict[int, List[str]]:
    parts: Dict[int, List[str]] = {k: [] for k in kept}
    for r, row in enumerate(header):
        cells = [
            (c, text, header_bboxes[r][c])
            for c, text in enumerate(row)
            if text and c < len(header_bboxes[r]) and header_bboxes[r][c] is not None
        ]
        for k in kept:
            x0, x1 = intervals[k]
            best, best_ov = None, 0.0
            for _c, text, bb in cells:
                ov = _overlap(x0, x1, bb[0], bb[2])
                if ov >= 0.6 * min(x1 - x0, bb[2] - bb[0]) and ov > best_ov:
                    best, best_ov = text, ov
            if best:
                parts[k].append(best)
    return parts


def _labels_positional(
    header: Sequence[Sequence[Optional[str]]], kept: Sequence[int], ncols: int
) -> Dict[int, List[str]]:
    """Fallback without boxes: spans fill to the right; the leaf row is matched one-to-one."""
    kept_set = set(kept)
    parts: Dict[int, List[str]] = {k: [] for k in kept}
    leaf = None
    for r, row in enumerate(header):
        if sum(1 for v in row if v) >= 2:
            leaf = r
    for r, row in enumerate(header):
        labelled = [(c, row[c]) for c in range(min(ncols, len(row))) if row[c]]
        if r == leaf:
            assigned: Dict[int, str] = {}
            pending: List[Tuple[int, str]] = []
            for c, text in labelled:
                if c in kept_set:
                    assigned.setdefault(c, text)  # exact column first
                else:
                    pending.append((c, text))
            for c, text in pending:  # then the nearest free data column, left first
                cand = [k for k in (c - 1, c + 1) if k in kept_set and k not in assigned]
                if cand:
                    assigned[cand[0]] = text
            for k, text in assigned.items():
                parts[k].append(text)
        else:
            for k in kept:
                starts = [c for c, _ in labelled if c <= k]
                if starts:
                    parts[k].append(dict(labelled)[max(starts)])
    return parts


def _join_labels(parts: Dict[int, List[str]], kept: Sequence[int]) -> List[str]:
    labels: List[str] = []
    seen: Dict[str, int] = {}
    for k in kept:
        deduped: List[str] = []
        for p in parts[k]:
            if not deduped or deduped[-1] != p:
                deduped.append(p)
        label = " / ".join(deduped) or f"col{k}"
        seen[label] = seen.get(label, 0) + 1
        if seen[label] > 1:
            label = f"{label} [{seen[label]}]"
        labels.append(label)
    return labels


# ---- collapse ----------------------------------------------------------------------------


def collapse_table(
    raw: RawTable,
    *,
    template: Optional[CollapsedTable] = None,
    header_rows: Optional[int] = None,
) -> CollapsedTable:
    ncols = raw.ncols
    rows = [[clean(c) for c in r] + [None] * (ncols - len(r)) for r in raw.rows]
    bbs: Optional[List[List[Optional[BBox]]]] = None
    if raw.bboxes is not None:
        bbs = [list(r) + [None] * (ncols - len(r)) for r in raw.bboxes]

    if header_rows is None:
        first = _first_data_row(rows)
        header_rows = first if first is not None else (1 if len(rows) > 1 else 0)
    data = rows[header_rows:]
    data_bb = bbs[header_rows:] if bbs is not None else None

    continued = False
    if template is not None and header_rows == 0 and template.grid_cols == ncols:
        kept, labels = list(template.kept_columns), list(template.labels)
        continued = raw.page == template.page_last + 1 and _serial_continues(template, data)
    else:
        kept = [c for c in range(ncols) if any(r[c] for r in data)]
        parts: Optional[Dict[int, List[str]]] = None
        if bbs is not None and data_bb is not None and header_rows:
            intervals = _column_intervals(data_bb, kept)
            if intervals is not None:
                parts = _labels_by_overlap(rows[:header_rows], bbs[:header_rows], kept, intervals)
        if parts is None:
            parts = _labels_positional(rows[:header_rows], kept, ncols)
        labels = _join_labels(parts, kept)
        if (
            template is not None
            and labels == template.labels
            and raw.page == (template.page_last + 1)
        ):
            continued = True  # repeated header on the next page

    out_rows: List[TableRow] = []
    for i, r in enumerate(data):
        if not any(r):
            continue
        cell_bb = [(data_bb[i][c] if data_bb is not None else None) for c in kept]
        out_rows.append(TableRow([r[c] for c in kept], cell_bb, raw.page))
    return CollapsedTable(
        document=raw.source,
        page_first=raw.page,
        page_last=raw.page,
        labels=labels,
        rows=out_rows,
        kept_columns=kept,
        grid_cols=ncols,
        header_rows=header_rows,
        continued=continued,
        caption=raw.caption,
    )


def _serial_continues(template: CollapsedTable, data: Sequence[Sequence[Optional[str]]]) -> bool:
    """A continuation page must carry on the serial numbers (a restart at 1 is a new table)."""
    if not template.rows or not data:
        return True
    prev, nxt = template.rows[-1].cells[0], next((r[0] for r in data if any(r)), None)
    if prev and nxt and _SERIAL.match(prev) and _SERIAL.match(nxt):
        return int(nxt) == int(prev) + 1
    return True


def collapse_document_tables(raws: Sequence[RawTable]) -> List[CollapsedTable]:
    """Collapse tables in page order and stitch continuations across pages."""
    out: List[CollapsedTable] = []
    for raw in raws:
        prev = out[-1] if out else None
        table = collapse_table(raw, template=prev)
        if prev is not None and table.continued:
            prev.rows.extend(table.rows)
            prev.page_last = raw.page
        else:
            out.append(table)
    return out


# ---- verification gate -------------------------------------------------------------------


@dataclass
class GateResult:
    passed: bool
    reasons: List[str] = field(default_factory=list)
    stats: Dict[str, float] = field(default_factory=dict)


def _cell_kind(text: str) -> str:
    if parse_chainage(text) is not None:
        return "number"
    if parse_number(text) is not None or parse_lhs_rhs(text) is not None:
        return "number"
    return "text"


def gate(
    table: CollapsedTable, *, numeric_share: float = 0.6, max_bad_share: float = 0.1
) -> GateResult:
    """Cheap, deterministic checks that catch dropped rows and misaligned columns."""
    reasons: List[str] = []
    if not table.rows:
        return GateResult(False, ["no data rows"], {"rows": 0})
    if table.header_rows == 0 and not table.continued:
        reasons.append("no header row detected")

    serials: List[Tuple[int, int]] = []  # (serial, page)
    missing = 0
    for r in table.rows:
        c0 = r.cells[0]
        if c0 and _SERIAL.match(c0):
            serials.append((int(c0), r.page))
        else:
            missing += 1
    if missing:
        reasons.append(f"{missing} row(s) without a serial number")
    jumps = [
        f"Sr. No. goes from {a} to {b} (page {pg})"
        for (a, _), (b, pg) in zip(serials, serials[1:], strict=False)
        if b != a + 1
    ]
    reasons.extend(jumps[:3])

    numeric_cols = 0
    for idx in range(1, len(table.labels)):
        cells = [r.cells[idx] for r in table.rows if r.cells[idx]]
        if len(cells) < 3:
            continue
        kinds = [_cell_kind(c) for c in cells]
        share = kinds.count("number") / len(kinds)
        if share >= numeric_share:
            numeric_cols += 1
            bad = kinds.count("text")
            if bad / len(kinds) > max_bad_share:
                reasons.append(
                    f"column '{table.labels[idx]}': {bad} of {len(kinds)} cells are not numeric"
                )
    stats = {
        "rows": float(len(table.rows)),
        "columns": float(len(table.labels)),
        "numeric_columns": float(numeric_cols),
    }
    return GateResult(not reasons, reasons, stats)

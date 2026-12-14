"""Workbook model: sheets, visibility, cached error cells and cell-level formula references.

Spreadsheets in a DPR package are calculation engines, not tables: measurement sheets feed
abstract sheets which feed the RECAP sheets, and many sheets are hidden. This module reads a
workbook twice (formulas, cached values) in read-only mode and keeps only what the rules need.
The workbook is never written back.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import openpyxl
from openpyxl.formula import Tokenizer
from openpyxl.formula.tokenizer import Token
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import range_boundaries

ERROR_VALUES = frozenset({"#REF!", "#N/A", "#VALUE!", "#DIV/0!", "#NAME?", "#NUM!", "#NULL!"})
MAX_ROWS = 60_000  # sheets can report a million formatted rows; stop at real data
MAX_COLS = 300
SMALL_SHEET_CELLS = 50_000  # keep cached values only for sheets up to this many cells
_ROW_MAX, _COL_MAX = 1_048_576, 16_384

_NAME_PREFIX = re.compile(r"^\s*name of work\s*[:\-]\s*", re.I)


@dataclass(frozen=True)
class Ref:
    sheet: str
    r1: int
    c1: int
    r2: int
    c2: int

    def contains(self, sheet: str, row: int, col: int) -> bool:
        return sheet == self.sheet and self.r1 <= row <= self.r2 and self.c1 <= col <= self.c2


@dataclass
class Edge:
    src_sheet: str
    src_row: int
    src_col: int
    target: Ref
    formula: str


@dataclass
class SheetInfo:
    name: str
    state: str  # visible | hidden | veryHidden
    kind: str  # ABS | MES | RECAP | SUMMARY | WORKING
    n_formulas: int = 0
    header: Optional[str] = None
    header_cell: Optional[str] = None


@dataclass
class WorkbookModel:
    document: str
    sheets: Dict[str, SheetInfo] = field(default_factory=dict)
    errors: Dict[str, List[Tuple[int, int, str]]] = field(default_factory=dict)
    edges: List[Edge] = field(default_factory=list)
    # Cached values of small sheets (abstracts, RECAP, structure lists): sheet -> (row, col) -> v
    values: Dict[str, Dict[Tuple[int, int], object]] = field(default_factory=dict)

    def error_cells(self) -> set:
        return {(s, r, c) for s, items in self.errors.items() for r, c, _ in items}


def cell_address(row: int, col: int) -> str:
    return f"{get_column_letter(col)}{row}"


def classify_sheet(name: str) -> str:
    n = name.strip().lower()
    if re.match(r"^(abs)\b", n):
        return "ABS"
    if re.match(r"^(mes|meas)\b", n):
        return "MES"
    if "recap" in n:
        return "RECAP"
    if re.match(r"^summ", n):
        return "SUMMARY"
    return "WORKING"


def looks_like_work_name(text: str) -> bool:
    """A project title: 'Name of Work: ...' or a long sentence ending in 'in the State of ...'."""
    if _NAME_PREFIX.match(text):
        return True
    return len(text) >= 60 and "in the state of" in text.lower()


def normalize_work_name(text: str) -> str:
    return re.sub(r"\s+", " ", _NAME_PREFIX.sub("", text)).strip().lower()


def parse_ref(operand: str, current_sheet: str) -> Optional[Ref]:
    """Parse ``'Sheet name'!A1:B2`` (or a local ``A1``). Named ranges return None."""
    if "!" in operand:
        sheet_part, _, rng = operand.rpartition("!")
        if sheet_part.startswith("'") and sheet_part.endswith("'") and len(sheet_part) >= 2:
            sheet = sheet_part[1:-1].replace("''", "'")
        else:
            sheet = sheet_part
    else:
        sheet, rng = current_sheet, operand
    try:
        c1, r1, c2, r2 = range_boundaries(rng.replace("$", ""))
    except (ValueError, TypeError):
        return None
    return Ref(sheet, r1 or 1, c1 or 1, r2 or _ROW_MAX, c2 or _COL_MAX)


def edges_from_formula(sheet: str, row: int, col: int, formula: str) -> List[Edge]:
    try:
        tokens = Tokenizer(formula).items
    except Exception:  # malformed formula text: skip rather than fail the run
        return []
    out: List[Edge] = []
    for tok in tokens:
        if tok.type == Token.OPERAND and tok.subtype == Token.RANGE:
            ref = parse_ref(tok.value, sheet)
            if ref is not None:
                out.append(Edge(sheet, row, col, ref, formula))
    return out


def load_workbook_model(
    path, *, max_rows: int = MAX_ROWS, max_cols: int = MAX_COLS
) -> WorkbookModel:
    path = Path(path)
    model = WorkbookModel(document=path.name)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # 'Data Validation extension is not supported'
        wb_f = openpyxl.load_workbook(path, read_only=True, data_only=False)
        wb_v = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws_f in wb_f.worksheets:
            info = SheetInfo(ws_f.title, ws_f.sheet_state, classify_sheet(ws_f.title))
            for row in ws_f.iter_rows(max_row=max_rows, max_col=max_cols):
                for cell in row:
                    v = cell.value
                    if isinstance(v, str) and len(v) > 1 and v.startswith("="):
                        info.n_formulas += 1
                        model.edges.extend(edges_from_formula(info.name, cell.row, cell.column, v))
            errors: List[Tuple[int, int, str]] = []
            ws_v = wb_v[ws_f.title]
            small = ws_v.max_row and ws_v.max_column  # unknown size counts as large
            keep = {} if small and ws_v.max_row * ws_v.max_column <= SMALL_SHEET_CELLS else None
            for row in ws_v.iter_rows(max_row=max_rows, max_col=max_cols):
                for cell in row:
                    v = cell.value
                    if keep is not None and v is not None and v != "":
                        keep[(cell.row, cell.column)] = v
                    if not isinstance(v, str):
                        continue
                    if v in ERROR_VALUES:
                        errors.append((cell.row, cell.column, v))
                    elif info.header is None and cell.row <= 3 and looks_like_work_name(v):
                        info.header, info.header_cell = v, cell_address(cell.row, cell.column)
            if errors:
                model.errors[info.name] = errors
            if keep:
                model.values[info.name] = keep
            model.sheets[info.name] = info
    finally:
        wb_f.close()
        wb_v.close()
    return model

"""Turn cost-estimate workbook sheets into entities: structures, BOQ items, abstract totals,
RECAP lines.

Sheets are recognised by their header labels, not their names, so a renamed sheet still works.
Every entity points at the cells it came from. Values are Excel's cached values; the workbook
is never recalculated or written.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from ..chainage import parse_chainage
from ..extract.workbook import WorkbookModel, cell_address
from ..models import EntityType, Locator
from ..store import MemoryStore

Cells = Dict[Tuple[int, int], object]
HEADER_SCAN_ROWS = 15


def type_key(text: object) -> str:
    """'Box Culverts', 'box culvert ' and 'BOX-CULVERT' compare equal."""
    key = re.sub(r"[^a-z0-9]", "", str(text or "").lower())
    return key[:-1] if key.endswith("s") and len(key) > 3 else key


def _label(v: object) -> str:
    return re.sub(r"\s+", " ", str(v)).strip().lower()


def _row_labels(cells: Cells, row: int) -> Dict[int, str]:
    return {c: _label(v) for (r, c), v in cells.items() if r == row and isinstance(v, str)}


def _find(labels: Dict[int, str], *patterns: str) -> Optional[int]:
    for pattern in patterns:
        for col in sorted(labels):
            if re.search(pattern, labels[col]):
                return col
    return None


def _ev(store: MemoryStore, model: WorkbookModel, sheet: str, row: int, col: int, v: object):
    loc = Locator(kind="xlsx", document=model.document, sheet=sheet, cell=cell_address(row, col))
    return store.add_evidence(loc, str(v), "xlsx-cached-value").id


def _visible_sheets(model: WorkbookModel) -> List[str]:
    """Sheets an officer sees. Hidden working sheets repeat the visible lists (XLS-02 covers
    what they feed), so reading them would count the same structure or item twice."""
    return sorted(s for s in model.values if model.sheets[s].state == "visible")


def _is_numbering_row(cells: Cells, row: int) -> bool:
    """The '1 2 3 4 ...' row under a header that numbers the columns."""
    vals = [v for (r, c), v in sorted(cells.items()) if r == row]
    if len(vals) < 3 or not all(_num(v) and float(v).is_integer() for v in vals):
        return False
    return all(a < b for a, b in zip(vals, vals[1:], strict=False)) and vals[-1] <= 2 * len(vals)


def _max_row(cells: Cells) -> int:
    return max((r for r, _ in cells), default=0)


# structures -------------------------------------------------------------------------------


def structures_from_workbook(model: WorkbookModel, store: MemoryStore) -> int:
    """One STRUCTURE per row of a sheet whose header has a chainage and a structure-type column.

    A column labelled 'Design Chainage' is design chainage. A bare 'Chainage' column is marked
    'unlabelled': rules must not treat it as design chainage without saying so.
    """
    n = 0
    for sheet in _visible_sheets(model):
        cells = model.values[sheet]
        headers = []
        for r in range(1, _max_row(cells) + 1):
            labels = _row_labels(cells, r)
            ch = _find(labels, r"^design chainage", r"^chainage( \(.*\))?$")
            types = [
                c
                for c in (
                    _find(labels, r"^proposed type"),
                    _find(labels, r"^type of structure"),
                    _find(labels, r"^structure$"),
                )
                if c is not None
            ]
            if ch is not None and types:
                headers.append((r, ch, types, labels[ch]))
        for i, (hr, ch, types, ch_label) in enumerate(headers):
            end = headers[i + 1][0] if i + 1 < len(headers) else _max_row(cells) + 1
            system = "design" if "design" in ch_label else "unlabelled"
            plain = "km" if "km" in ch_label else "metres"
            for r in range(hr + 1, end):
                raw_ch = cells.get((r, ch))
                type_col = next((c for c in types if isinstance(cells.get((r, c)), str)), None)
                raw_type = cells.get((r, type_col)) if type_col else None
                if raw_ch is None or not raw_type or "total" in _label(raw_type):
                    continue
                chainage = parse_chainage(raw_ch, plain=plain)
                store.add_entity(
                    EntityType.STRUCTURE,
                    f"{model.document}#{sheet}!{r}",
                    chainage_from_m=chainage,
                    chainage_to_m=chainage,
                    chainage_system=system,
                    props={
                        "type": str(raw_type).strip(),
                        "type_key": type_key(raw_type),
                        "chainage_text": str(raw_ch),
                        "source_document": model.document,
                        "where": f"[{sheet}] row {r}",
                    },
                    evidence={
                        "chainage": _ev(store, model, sheet, r, ch, raw_ch),
                        "type": _ev(store, model, sheet, r, type_col, raw_type),
                    },
                )
                n += 1
    return n


# BOQ abstracts ----------------------------------------------------------------------------


def boq_from_workbook(model: WorkbookModel, store: MemoryStore) -> int:
    """BOQ_ITEM per priced row (quantity, rate, amount) and SUBESTIMATE per 'Total' row.

    An abstract total is the numeric cell right of a 'Total' label nearest the Amount column;
    it groups the items since the header (or the previous total). Visible sheets only.
    """
    n = 0
    for sheet in _visible_sheets(model):
        cells = model.values[sheet]
        header = None
        for r in range(1, min(_max_row(cells), HEADER_SCAN_ROWS) + 1):
            labels = _row_labels(cells, r)
            q = _find(labels, r"^quantity", r"^qty")
            rate = _find(labels, r"^rate")
            amt = _find(labels, r"^amount")
            if None not in (q, rate, amt):
                header = (r, q, rate, amt, _find(labels, r"^description"))
                break
        if header is None:
            continue
        hr, q, rate, amt, desc = header
        items: List[str] = []
        all_items: List[str] = []  # since the header: a total may be a running total
        for r in range(hr + 1, _max_row(cells) + 1):
            labels = _row_labels(cells, r)
            total_col = _find(labels, r"^total\b")
            if total_col is not None and not items:
                continue
            if total_col is not None:
                nums = sorted(
                    (abs(c - amt), -c)
                    for (rr, c), v in cells.items()
                    if rr == r and c > total_col and _num(v)
                )
                if not nums:
                    continue
                col = -nums[0][1]
                v = cells[(r, col)]
                store.add_entity(
                    EntityType.SUBESTIMATE,
                    f"{model.document}#{sheet}!total{r}",
                    props={
                        "kind": "abstract_total",
                        "sheet": sheet,
                        "where": f"[{sheet}] row {r}",
                        "label": str(cells[(r, total_col)]).strip(),
                        "amount": float(v),
                        "items": list(items),
                        "all_items": list(all_items),
                    },
                    evidence={"amount": _ev(store, model, sheet, r, col, v)},
                )
                n += 1
                items = []
                continue
            vq, vr, va = cells.get((r, q)), cells.get((r, rate)), cells.get((r, amt))
            if not (_num(vq) and _num(vr) and _num(va)) or _is_numbering_row(cells, r):
                continue
            e = store.add_entity(
                EntityType.BOQ_ITEM,
                f"{model.document}#{sheet}!{r}",
                props={
                    "sheet": sheet,
                    "where": f"[{sheet}] row {r}",
                    "description": str(cells.get((r, desc)) or "")[:120] if desc else "",
                    "qty": float(vq),
                    "rate": float(vr),
                    "amount": float(va),
                },
                evidence={
                    "qty": _ev(store, model, sheet, r, q, vq),
                    "rate": _ev(store, model, sheet, r, rate, vr),
                    "amount": _ev(store, model, sheet, r, amt, va),
                },
            )
            items.append(e.id)
            all_items.append(e.id)
            n += 1
    return n


def _num(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# RECAP ------------------------------------------------------------------------------------


def recap_from_workbook(model: WorkbookModel, store: MemoryStore) -> int:
    """SUBESTIMATE per RECAP line up to the first 'Total' row, plus that total.

    Each line records the single cell its amount formula reads, if any, with that cell's
    cached value and the text labels on its row, so BOQ-02 can say what the line points at.
    """
    single_target: Dict[Tuple[str, int, int], list] = {}
    has_formula = {(e.src_sheet, e.src_row, e.src_col) for e in model.edges}
    # Cells that add up a block of rows (=SUM(F4:F39)): a total even without a label.
    sums = {(e.src_sheet, e.src_row, e.src_col) for e in model.edges if e.target.r2 > e.target.r1}
    for e in model.edges:
        t = e.target
        if t.r1 == t.r2 and t.c1 == t.c2:
            single_target.setdefault((e.src_sheet, e.src_row, e.src_col), []).append(t)
    n = 0
    for sheet in sorted(model.values):
        if model.sheets.get(sheet) is None or model.sheets[sheet].kind != "RECAP":
            continue
        cells = model.values[sheet]
        header = None
        for r in range(1, min(_max_row(cells), HEADER_SCAN_ROWS) + 1):
            labels = _row_labels(cells, r)
            desc = _find(labels, r"^description")
            rs = _find(labels, r"^amount \(rs\.?\)$", r"^amount$")
            cr = _find(labels, r"amount.*cr")
            if desc is not None and rs is not None:
                header = (r, desc, rs, cr)
                break
        if header is None:
            continue
        hr, desc, rs, cr = header
        lines: List[str] = []
        for r in range(hr + 1, _max_row(cells) + 1):
            d, v = cells.get((r, desc)), cells.get((r, rs))
            if not isinstance(d, str):
                continue
            if re.match(r"\s*total", d, re.I):
                if _num(v):
                    store.add_entity(
                        EntityType.SUBESTIMATE,
                        f"{model.document}#{sheet}!recap_total",
                        props={
                            "kind": "recap_total",
                            "sheet": sheet,
                            "where": f"[{sheet}] row {r}",
                            "label": d.strip(),
                            "amount": float(v),
                            "lines": list(lines),
                        },
                        evidence={"amount": _ev(store, model, sheet, r, rs, v)},
                    )
                    n += 1
                break
            if not _num(v):
                continue
            targets = single_target.get((sheet, r, rs), [])
            target = None
            if len(targets) == 1:
                t = targets[0]
                tv = model.values.get(t.sheet, {})
                target = {
                    "ref": f"[{t.sheet}]!{cell_address(t.r1, t.c1)}",
                    "value": tv.get((t.r1, t.c1)),
                    "row_labels": [
                        str(x).strip()
                        for (rr, _), x in sorted(tv.items())
                        if rr == t.r1 and isinstance(x, str)
                    ][:4],
                    "known": t.sheet in model.values,
                    "is_sum": (t.sheet, t.r1, t.c1) in sums,
                }
            ev = {"amount": _ev(store, model, sheet, r, rs, v)}
            vcr = cells.get((r, cr)) if cr is not None else None
            if _num(vcr):
                ev["amount_cr"] = _ev(store, model, sheet, r, cr, vcr)
            e = store.add_entity(
                EntityType.SUBESTIMATE,
                f"{model.document}#{sheet}!{r}",
                props={
                    "kind": "recap_line",
                    "sheet": sheet,
                    "where": f"[{sheet}] row {r}",
                    "label": d.strip()[:100],
                    "amount": float(v),
                    "amount_cr": float(vcr) if _num(vcr) else None,
                    "target": target,
                    "formula": (sheet, r, rs) in has_formula,
                },
                evidence=ev,
            )
            lines.append(e.id)
            n += 1
    return n

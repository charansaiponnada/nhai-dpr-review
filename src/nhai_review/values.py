"""Small value parsers shared by extractors, normalizers and the table gate."""

from __future__ import annotations

import re
from typing import Dict, Optional

_NUM = re.compile(r"^\(?\s*(-?\d[\d,]*(?:\.\d+)?|-?\.\d+)\s*\)?$")
_LHS_RHS = re.compile(
    r"^\s*([\d.,]+)\s*\(?\s*LHS\s*\)?\s*/\s*([\d.,]+)\s*\(?\s*RHS\s*\)?\s*$", re.I
)
_BLANKS = {"", "-", "\u2013", "\u2014", "na", "n/a", "nil"}


def parse_number(value) -> Optional[float]:
    """Parse ``1,220``, ``550``, ``10.00`` or ``(12.5)`` (negative). None if not a number."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace(" ", "")
    if s.lower() in _BLANKS:
        return None
    m = _NUM.match(s)
    if not m:
        return None
    num = float(m.group(1).replace(",", ""))
    if s.startswith("(") and s.endswith(")"):
        num = -num
    return num


def parse_lhs_rhs(value) -> Optional[Dict[str, float]]:
    """Parse ``10.00 (LHS)/ 7.50 (RHS)`` into {'lhs': 10.0, 'rhs': 7.5}.

    A plain number comes back as {'both': n}. Anything else is None.
    """
    if value is None:
        return None
    s = str(value)
    m = _LHS_RHS.match(re.sub(r"\s+", " ", s).strip())
    if m:
        lhs, rhs = parse_number(m.group(1)), parse_number(m.group(2))
        if lhs is not None and rhs is not None:
            return {"lhs": lhs, "rhs": rhs}
        return None
    n = parse_number(s)
    return {"both": n} if n is not None else None

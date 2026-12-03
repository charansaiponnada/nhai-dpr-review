"""Chainage parsing and formatting.

Chainages appear in many shapes across a DPR package: ``12+040``, ``9+295.16m``,
``117020`` (metres, in spreadsheets), ``12.5 km``. Everything is converted to metres
(float). A bare number is ambiguous, so it is only read when the caller says which unit a
column uses (``plain="metres"`` or ``plain="km"``).

Existing and design chainages are different systems; callers keep that in
``Entity.chainage_system`` and must never compare across systems without a mapping.
"""

from __future__ import annotations

import re
from typing import Optional

_KM_PLUS_M = re.compile(
    r"^\s*(?:ch\.?\s*)?(\d{1,4})\s*\+\s*(\d{3}(?:\.\d+)?)\s*(?:m|mtr|mtrs)?\s*$", re.I
)
_KM_UNIT = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*km\s*$", re.I)
_PLAIN = re.compile(r"^\s*(\d{1,7}(?:\.\d+)?)\s*(?:m)?\s*$", re.I)


def parse_chainage(value, *, plain: Optional[str] = None) -> Optional[float]:
    """Return the chainage in metres, or None when the value is not a chainage.

    ``plain`` is "metres" or "km" for columns that hold bare numbers.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if plain == "metres":
            return float(value)
        if plain == "km":
            return float(value) * 1000.0
        return None
    s = str(value).strip()
    m = _KM_PLUS_M.match(s)
    if m:
        return int(m.group(1)) * 1000.0 + float(m.group(2))
    m = _KM_UNIT.match(s)
    if m:
        return float(m.group(1)) * 1000.0
    if plain:
        m = _PLAIN.match(s)
        if m:
            n = float(m.group(1))
            return n if plain == "metres" else n * 1000.0
    return None


def format_chainage(metres: float, decimals: int = 0) -> str:
    """Format metres as ``km+mmm`` (``12+040``); decimals keep the fractional metres."""
    q = round(metres, decimals)
    km = int(q // 1000)
    rem = q - km * 1000
    if decimals:
        return f"{km}+{rem:0{4 + decimals}.{decimals}f}"
    return f"{km}+{int(round(rem)):03d}"


def same_chainage(a: Optional[float], b: Optional[float], tol_m: float = 0.5) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol_m

"""Cell-level dependency graph over formula references.

``reach`` answers: starting from these cells, which cells (transitively) read them? That is how
an error buried in a hidden sheet is traced to the RECAP totals it feeds.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, Iterable, Iterator, List, Set, Tuple

from ..extract.workbook import Edge, Ref

Cell = Tuple[str, int, int]


class LineageGraph:
    def __init__(self, edges: Iterable[Edge]) -> None:
        self._single: Dict[Cell, List[Cell]] = defaultdict(list)
        self._ranges: Dict[str, List[Tuple[Ref, Cell]]] = defaultdict(list)
        for e in edges:
            src: Cell = (e.src_sheet, e.src_row, e.src_col)
            t = e.target
            if t.r1 == t.r2 and t.c1 == t.c2:
                self._single[(t.sheet, t.r1, t.c1)].append(src)
            else:
                self._ranges[t.sheet].append((t, src))

    def dependents(self, cell: Cell) -> Iterator[Cell]:
        yield from self._single.get(cell, ())
        sheet, row, col = cell
        for ref, src in self._ranges.get(sheet, ()):
            if ref.contains(sheet, row, col):
                yield src

    def reach(self, starts: Iterable[Cell], limit: int = 200_000) -> Set[Cell]:
        """Cells that read the starts, directly or through other cells (starts excluded)."""
        starts = list(starts)
        seen: Set[Cell] = set(starts)
        found: Set[Cell] = set()
        stack = list(starts)
        while stack and len(found) < limit:
            for dep in self.dependents(stack.pop()):
                if dep not in seen:
                    seen.add(dep)
                    found.add(dep)
                    stack.append(dep)
        return found

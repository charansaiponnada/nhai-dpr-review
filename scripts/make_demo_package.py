"""Build a synthetic DPR package for demos and screenshots.

Everything is invented (Alpha-Beta section, NH-000). No sample data is used or needed.

    python scripts/make_demo_package.py out/demo-package
    nhai-review run out/demo-package --out out/demo
    nhai-review serve --out out/demo --package out/demo-package
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.helpers import (  # noqa: E402
    make_estimate_workbook,
    make_schedule_pdf,
    make_structure_pdf,
    schedule_rows,
)

PARA = (
    "Traffic volume counts were carried out at two locations on the project road for seven "
    "consecutive days. The average daily traffic in passenger car units has been worked out "
    "for each homogeneous section and projected over the concession period using elasticity "
    "based growth rates. The design traffic in million standard axles is derived from these "
    "projections and the axle load survey, and is used for the pavement design that follows."
)


def text_pdf(path: Path, pages: list) -> None:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page(width=595, height=842)
        page.insert_textbox(pymupdf.Rect(60, 60, 535, 780), text, fontsize=10)
    doc.save(str(path))
    doc.close()


A3 = (1191, 842)
RED, GREEN, BLUE, BROWN, GREY = (
    (0.85, 0.1, 0.1),
    (0.1, 0.55, 0.2),
    (0.1, 0.3, 0.85),
    (0.55, 0.3, 0.1),
    (0.6, 0.6, 0.6),
)


def _ch(m: float) -> str:
    return f"{int(m) // 1000}+{int(m) % 1000:03d}"


def _frame(page, title: str, lines: list) -> None:
    """Sheet border and title block, as on a CAD drawing sheet."""
    page.draw_rect(pymupdf.Rect(20, 20, A3[0] - 20, A3[1] - 20), width=1.6)
    page.draw_rect(pymupdf.Rect(30, 30, A3[0] - 30, A3[1] - 30), width=0.6)
    tb = pymupdf.Rect(A3[0] - 330, A3[1] - 130, A3[0] - 30, A3[1] - 30)
    page.draw_rect(tb, width=1)
    for i in range(1, 5):
        page.draw_line((tb.x0, tb.y0 + 20 * i), (tb.x1, tb.y0 + 20 * i), width=0.4)
    page.insert_text((tb.x0 + 8, tb.y0 + 14), title, fontsize=9, fontname="hebo")
    for i, line in enumerate(lines):
        page.insert_text((tb.x0 + 8, tb.y0 + 34 + 20 * i), line, fontsize=7)


def _profile_levels(m: float) -> tuple:
    import math

    gl = 104 + 1.4 * math.sin(m / 190) + 0.6 * math.sin(m / 61)
    frl = 105.6 + 0.0011 * (m - 10500) + 0.4 * math.sin(m / 700)
    return gl, frl


def plan_profile_pdf(path: Path, sheets: list) -> None:
    """Synthetic plan and profile sheets: alignment, chainage, structures, profile and data table.

    sheets: list of (start_m, end_m, [(chainage_m, structure label), ...]).
    """
    doc = pymupdf.open()
    for n, (a, b, structures) in enumerate(sheets, start=1):
        page = doc.new_page(width=A3[0], height=A3[1])
        x0, x1 = 90, 1120
        px = lambda m: x0 + (m - a) / (b - a) * (x1 - x0)  # noqa: E731, B023
        _frame(
            page,
            "PLAN & PROFILE (SYNTHETIC DEMO)",
            [
                f"Design Ch. {_ch(a)} to {_ch(b)}",
                "Alpha-Beta section of NH-000",
                f"Drg. No. PP-{n:02d}    Sheet {n} of {len(sheets)}",
                "Scale  H 1:2500   V 1:250",
            ],
        )
        # ---- plan
        page.insert_text((40, 58), "PLAN", fontsize=10, fontname="hebo")
        cl = 200
        for off, color, width, dashes in (
            (-80, GREEN, 0.8, "[6 3] 0"),
            (80, GREEN, 0.8, "[6 3] 0"),
            (-30, None, 0.6, None),
            (30, None, 0.6, None),
            (-22, (0, 0, 0), 1.1, None),
            (22, (0, 0, 0), 1.1, None),
            (-3, (0, 0, 0), 0.6, None),
            (3, (0, 0, 0), 0.6, None),
        ):
            page.draw_line(
                (x0, cl + off), (x1, cl + off), color=color or GREY, width=width, dashes=dashes
            )
        page.draw_line((x0, cl), (x1, cl), color=RED, width=0.7, dashes="[10 3 2 3] 0")
        existing = [
            (x, cl + 34 + 10 * __import__("math").sin((x - x0) / 140)) for x in range(x0, x1 + 1, 8)
        ]
        page.draw_polyline(existing, color=GREY, width=0.8, dashes="[3 2] 0")
        page.insert_text((x0 + 4, cl - 86), "ROW", fontsize=6, color=GREEN)
        page.insert_text((x1 - 90, cl + 58), "existing road (centre line)", fontsize=6, color=GREY)
        step = 100
        m = (a // step) * step
        while m <= b:
            if m >= a:
                x = px(m)
                page.draw_line((x, cl - 6), (x, cl + 6), color=RED, width=0.7)
                page.insert_text((x - 11, cl + 100), _ch(m), fontsize=6)
                page.draw_line((x, cl + 92), (x, cl + 84), width=0.4)
            m += step
        for k, (sm, label) in enumerate(structures):
            x = px(sm)
            box = pymupdf.Rect(x - 4, cl - 40, x + 4, cl + 40)
            page.draw_rect(box, color=BLUE, fill=(0.85, 0.9, 1.0), width=0.9)
            ty = cl - 120 + 18 * (k % 2)
            page.draw_line((x, cl - 40), (x + 18, ty + 4), color=BLUE, width=0.5)
            page.insert_text((x + 20, ty), label, fontsize=7, color=BLUE, fontname="hebo")
            page.insert_text((x + 20, ty + 9), f"Design Ch. {_ch(sm)}", fontsize=6.5, color=BLUE)
        page.insert_text((1080, 62), "N", fontsize=11, fontname="hebo")
        page.draw_polyline(
            [(1084, 70), (1078, 92), (1084, 86), (1090, 92), (1084, 70)], width=0.8, fill=(0, 0, 0)
        )
        # ---- profile
        top, bot, datum = 360, 620, 100.0
        py = lambda rl: bot - (rl - datum) / 10 * (bot - top)  # noqa: E731, B023
        page.insert_text((40, top - 12), "PROFILE", fontsize=10, fontname="hebo")
        for rl in range(100, 111):
            page.draw_line((x0, py(rl)), (x1, py(rl)), color=(0.85, 0.85, 0.85), width=0.3)
            page.insert_text((x0 - 26, py(rl) + 2), f"{rl:.1f}", fontsize=5.5, color=GREY)
        m = (a // step) * step
        while m <= b:
            if m >= a:
                page.draw_line((px(m), top), (px(m), bot), color=(0.85, 0.85, 0.85), width=0.3)
            m += step
        page.draw_rect(pymupdf.Rect(x0, top, x1, bot), width=0.6)
        ms = [a + (b - a) * i / 200 for i in range(201)]
        page.draw_polyline([(px(v), py(_profile_levels(v)[0])) for v in ms], color=BROWN, width=1)
        page.draw_polyline([(px(v), py(_profile_levels(v)[1])) for v in ms], color=BLUE, width=1.4)
        page.insert_text((x1 - 120, top + 14), "Design FRL", fontsize=7, color=BLUE)
        page.insert_text((x1 - 120, top + 24), "Existing ground", fontsize=7, color=BROWN)
        for sm, _ in structures:
            gl, frl = _profile_levels(sm)
            page.draw_rect(
                pymupdf.Rect(px(sm) - 6, py(gl) - 14, px(sm) + 6, py(gl)),
                color=BLUE,
                width=0.8,
            )
        # ---- data table
        rows = ("CHAINAGE", "EXISTING GL", "DESIGN FRL")
        for i, name in enumerate(rows):
            y = 640 + 22 * i
            page.draw_line((34, y), (x1, y), width=0.5)
            page.insert_text((36, y + 14), name, fontsize=5.5, fontname="hebo")
        page.draw_line((34, 706), (x1, 706), width=0.5)
        page.draw_line((x0, 640), (x0, 706), width=0.5)
        m = (a // step) * step
        while m <= b:
            if m >= a:
                gl, frl = _profile_levels(m)
                for i, text in enumerate((_ch(m), f"{gl:.3f}", f"{frl:.3f}")):
                    page.insert_text((px(m) + 2, 640 + 22 * i + 14), text, fontsize=5.5, rotate=0)
            m += step
    doc.save(str(path))
    doc.close()


def cross_section_pdf(path: Path) -> None:
    """Synthetic typical cross-section sheet (dimensions in metres, invented)."""
    doc = pymupdf.open()
    page = doc.new_page(width=A3[0], height=A3[1])
    _frame(
        page,
        "TYPICAL CROSS SECTION (SYNTHETIC DEMO)",
        [
            "TCS-1: four-lane divided, on embankment",
            "Alpha-Beta section of NH-000",
            "Drg. No. TCS-01    Sheet 1 of 1",
            "Not to scale",
        ],
    )
    cx, y, s = 595, 330, 26  # centre, formation level, px per metre
    parts = [
        ("Earthen shoulder", 1.0),
        ("Paved shoulder", 1.5),
        ("Carriageway 2 x 3.5", 7.0),
        ("Median", 1.5),
    ]
    for side in (-1, 1):
        edges = [0.0]
        for _, w in parts:
            edges.append(edges[-1] + w)
        total = edges[-1]
        pts = []
        for e in edges:
            xx = cx + side * (total - e) * s
            pts.append((xx, y - (0.0 if e < 1 else 6 + (e - 1) * 1.2)))
        page.draw_polyline(pts, width=1.4)
        outer = cx + side * total * s
        page.draw_line((outer, pts[0][1]), (outer + side * 90, y + 120), color=BROWN, width=1)
        for (name, w), e in zip(parts, edges, strict=False):
            if name == "Median" and side == 1:
                continue
            mid = cx + side * (total - e - w / 2) * s
            page.insert_text(
                (mid - 30, y + 30 + 12 * (parts.index((name, w)) % 2)), name, fontsize=6.5
            )
            page.insert_text((mid - 8, y - 42), f"{w:.1f}", fontsize=7, color=BLUE)
            page.draw_line(
                (cx + side * (total - e) * s, y - 38),
                (cx + side * (total - e - w) * s, y - 38),
                color=BLUE,
                width=0.5,
            )
    page.draw_line(
        (cx - 400, y + 120), (cx + 400, y + 120), color=BROWN, width=0.6, dashes="[4 3] 0"
    )
    page.insert_text((cx - 400, y + 134), "Existing ground", fontsize=7, color=BROWN)
    page.draw_line((cx, y - 70), (cx, y + 140), color=RED, width=0.6, dashes="[10 3 2 3] 0")
    page.insert_text((cx + 4, y - 74), "Design centre line", fontsize=7, color=RED)
    layers = [
        "Bituminous surface course",
        "Bituminous binder course",
        "Granular base",
        "Granular sub-base",
        "Subgrade",
    ]
    for i, name in enumerate(layers):
        yy = 520 + 22 * i
        page.draw_rect(
            pymupdf.Rect(120, yy, 340, yy + 18),
            color=(0, 0, 0),
            fill=(0.95 - 0.08 * i,) * 3,
            width=0.5,
        )
        page.insert_text((350, yy + 12), name, fontsize=7.5)
    page.insert_text(
        (120, 510),
        "PAVEMENT COMPOSITION (thickness as per pavement design report)",
        fontsize=8,
        fontname="hebo",
    )
    doc.save(str(path))
    doc.close()


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)

    # TCS Schedule 10+000 to 20+000: one wrong length (SCH-02) and one gap (SCH-01).
    rows = schedule_rows(1, 10, 10_000, 500, "TCS-1") + schedule_rows(11, 10, 15_000, 500, "TCS-2")
    rows[3][3] = "450"
    del rows[12]
    make_schedule_pdf(out / "TCS Schedule.pdf", [(rows[:18], True), (rows[18:], False)])

    make_structure_pdf(out / "Schedule B.pdf")
    make_estimate_workbook(out / "Cost Estimate.xlsx")

    text_pdf(
        out / "DPR Main Report.pdf",
        [
            "Detailed Project Report for four laning of Alpha-Beta section of NH-000 from "
            "Design Ch. 10+000 to Design Ch. 20+000. The design length of the project road "
            "is 10.00 km.",
            "Chapter 4 Traffic Surveys\n\n" + PARA,
        ],
    )
    # The pavement report repeats the traffic chapter page (PKG-03).
    text_pdf(out / "Pavement Design Report.pdf", ["Chapter 4 Traffic Surveys\n\n" + PARA])
    text_pdf(out / "Traffic Survey Report.pdf", ["Summary of counts.\n\n" + PARA[:200]])
    for name in (
        "Schedule A",
        "Schedule C",
        "Schedule D",
    ):
        text_pdf(out / f"{name}.pdf", [name])
    plan_profile_pdf(
        out / "Plan and Profile Drawings.pdf",
        [
            (9_800, 11_300, [(10_000, "BOX CULVERT 1 x 3.0"), (11_000, "BOX CULVERT 1 x 2.0")]),
            (11_300, 12_800, [(12_000, "MINOR JUNCTION"), (12_505, "PIPE CULVERT 1 x 1.2")]),
        ],
    )
    cross_section_pdf(out / "Typical Cross Section Drawings.pdf")
    with zipfile.ZipFile(out / "Alignment.kmz", "w") as kmz:
        kmz.writestr("doc.kml", "<kml/>")
    # Geotechnical report and bridge GADs are left out on purpose (PKG-01).


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "out/demo-package"))

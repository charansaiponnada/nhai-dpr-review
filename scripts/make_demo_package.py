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
        "Typical Cross Section Drawings",
        "Plan and Profile Drawings",
    ):
        text_pdf(out / f"{name}.pdf", [name])
    with zipfile.ZipFile(out / "Alignment.kmz", "w") as kmz:
        kmz.writestr("doc.kml", "<kml/>")
    # Geotechnical report and bridge GADs are left out on purpose (PKG-01).


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "out/demo-package"))

"""Synthetic fixtures. The real sample package must never be committed (see AGENTS.md)."""

from __future__ import annotations

import pymupdf

XS = [50, 90, 190, 290, 350, 430, 540]  # six columns
ROW_H = 25


def draw_schedule_page(page, rows, y0=100, with_header=True):
    """Draw a TCS-schedule-like table: 'Chainage (km)' is merged over From and To."""
    ys = [y0 + ROW_H * i for i in range(len(rows) + (2 if with_header else 0) + 1)]
    for y in ys:
        page.draw_line((XS[0], y), (XS[-1], y), width=0.8)
    header_end = 2 if with_header else 0
    for i, x in enumerate(XS):
        if with_header:
            if i != 2:  # no vertical line at x=190 in the first header row (merged cell)
                page.draw_line((x, ys[0]), (x, ys[1]), width=0.8)
            page.draw_line((x, ys[1]), (x, ys[-1]), width=0.8)
        else:
            page.draw_line((x, ys[0]), (x, ys[-1]), width=0.8)

    def put(c0, c1, r, text):
        page.insert_text((XS[c0] + 3, ys[r + 1] - 8), text, fontsize=8)

    if with_header:
        put(0, 1, 0, "Sr.")
        put(1, 3, 0, "Chainage (km)")
        put(3, 4, 0, "Length")
        put(4, 5, 0, "TCS No.")
        put(5, 6, 0, "Description")
        put(1, 2, 1, "From")
        put(2, 3, 1, "To")
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            put(c, c + 1, r + header_end, text)


def make_schedule_pdf(path, pages):
    """pages: list of (rows, with_header)."""
    doc = pymupdf.open()
    for rows, with_header in pages:
        page = doc.new_page(width=595, height=842)
        draw_schedule_page(page, rows, with_header=with_header)
    doc.save(str(path))
    doc.close()


def make_schedule_b_pdf(path, rows):
    """Synthetic Schedule B-like table with From/To/Length chainage columns."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    xs = [40, 80, 220, 360, 460, 560]  # Sr, From, To, Length, Width
    ys = [90 + 24 * i for i in range(len(rows) + 3)]
    for y in ys:
        page.draw_line((xs[0], y), (xs[-1], y), width=0.8)
    for i, x in enumerate(xs):
        if i != 2:  # merge first header row over From/To
            page.draw_line((x, ys[0]), (x, ys[1]), width=0.8)
        page.draw_line((x, ys[1]), (x, ys[-1]), width=0.8)

    def put(c0, r, text):
        page.insert_text((xs[c0] + 3, ys[r + 1] - 7), str(text), fontsize=8)

    put(0, 0, "Sr. No.")
    put(1, 0, "Design Chainage (km)")
    put(3, 0, "Length (m)")
    put(4, 0, "Width (m)")
    put(1, 1, "From")
    put(2, 1, "To")
    for r, row in enumerate(rows, start=2):
        sr, fr, to, length = row[:4]
        width = row[4] if len(row) > 4 else "1.5"
        put(0, r, sr)
        put(1, r, fr)
        put(2, r, to)
        put(3, r, length)
        put(4, r, width)
    doc.save(str(path))
    doc.close()


def schedule_rows(start_serial, n, start_m=10_000, step=500, tcs="TCS-1"):
    """Contiguous invented rows: serial, from, to, length, tcs, description."""
    from nhai_review.chainage import format_chainage

    rows = []
    for i in range(n):
        a = start_m + i * step
        rows.append(
            [
                str(start_serial + i),
                format_chainage(a),
                format_chainage(a + step),
                str(step),
                tcs,
                "Test section",
            ]
        )
    return rows


def make_cost_workbook(path):
    """Synthetic cost-estimate-like workbook with hidden sheets, errors and a foreign title.

    xlsxwriter is used because it can store cached formula results, including error values.
    """
    import xlsxwriter

    wb = xlsxwriter.Workbook(str(path))
    name = (
        "Name of Work: Four laning of Alpha to Beta Section of NH-000 in the State of Examplestan"
    )
    foreign = (
        "Construction of new Six-lane Access Controlled Ring Road from Foo (NH-11) to Bar "
        "(NH-22) in the State of Exampleland under NH (O)"
    )
    recap = wb.add_worksheet("RECAP (HAM)")
    road = wb.add_worksheet("Abs-Road")
    bridge = wb.add_worksheet("Abs-Bridge")
    calc = wb.add_worksheet("Hidden Calc")
    calc2 = wb.add_worksheet("Calc2")
    toll = wb.add_worksheet("Mes-Toll")
    notes = wb.add_worksheet("Old Notes")
    for ws in (calc, calc2, toll, notes):
        ws.hide()
    for ws in (recap, road, bridge):
        ws.write("A1", name)
    toll.write("A1", foreign)
    toll.write("A5", 5)
    recap.write_formula("B2", "='Abs-Road'!C3", None, 100)
    recap.write_formula("B3", "=IFERROR('Hidden Calc'!A1,0)", None, 0)
    recap.write_formula("B4", "='Abs-Bridge'!C3", None, "#REF!")
    recap.write_formula("B5", "=IFERROR(Calc2!A1,0)", None, 0)
    recap.write_formula("B6", "=SUM('Abs-Road'!C1:C9)", None, 100)
    road.write("C3", 100)
    road.write_formula("C4", "='Mes-Toll'!A5", None, 5)
    bridge.write_formula("C3", "='Hidden Calc'!A2*2", None, "#REF!")
    calc.write_formula("A1", "=1/0", None, "#DIV/0!")
    calc.write_formula("A2", "=#REF!", None, "#REF!")
    calc2.write_formula("A1", "=1/0", None, "#DIV/0!")
    notes.write("A1", "#N/A")
    wb.close()

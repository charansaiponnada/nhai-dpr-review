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


def make_schedule_b_pdf(path, rows, col4_label="Width (m)"):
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
    put(4, 0, col4_label)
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


def make_estimate_workbook(path):
    """Synthetic estimate: a Culvert list, one abstract and a RECAP, each with one planted error.

    - Abs-Drain row 8: amount 24 where quantity x rate is 20 (BOQ-01).
    - RECAP row 6: a typed-in lump sum (BOQ-02 manual check).
    - RECAP row 7: total 999 where the lines add up to 574 (BOQ-02).
    - Culvert: two box culverts and a pipe culvert; Schedule B (make_structure_pdf) lists one
      box culvert and the pipe culvert 5 m away (X-02, X-03).
    """
    import xlsxwriter

    wb = xlsxwriter.Workbook(str(path))
    recap = wb.add_worksheet("RECAP (HAM)")
    drain = wb.add_worksheet("Abs-Drain")
    culv = wb.add_worksheet("Culvert")
    for c, label in enumerate(
        ["Sr. No.", "Quantity", "Unit.", "Description of Items", "Rate", "Per", "Amount"]
    ):
        drain.write(4, c, label)
    for c in range(7):
        drain.write(5, c, c + 1)  # column numbering row
    drain.write_row(6, 0, [1, 10, "Cum", "Excavation", 2.5, "Cum"])
    drain.write_formula("G7", "=E7*B7", None, 25)
    drain.write_row(7, 0, [2, 4, "Cum", "Concrete", 5, "Cum", 24])
    drain.write("B9", "Total Rs.")
    drain.write_formula("G9", "=SUM(G7:G8)", None, 49)
    for c, label in enumerate(["Sr. No.", "Design Chainage", "Type of structure", "Amount"]):
        culv.write(3, c, label)
    culv.write_row(4, 0, [1, 10000, "Box Culvert", 100])
    culv.write_row(5, 0, [2, 11000, "Box Culvert", 200])
    culv.write_row(6, 0, [3, 12500, "Pipe Culvert", 50])
    culv.write("B8", "Total Cost of Culverts in Rs.")
    culv.write_formula("D8", "=SUM(D5:D7)", None, 350)
    for c, label in enumerate(["Sr. No.", "Description", "Amount (Rs.)", "Amount (Rs. Cr.)"]):
        recap.write(2, c, label)
    recap.write_row(3, 0, [1, "Sub Estimate No. 1 : Drain"])
    recap.write_formula("C4", "='Abs-Drain'!G9", None, 49)
    recap.write_formula("D4", "=C4/10^7", None, 49 / 10**7)
    recap.write_row(4, 0, [2, "Sub Estimate No. 2 : Culverts"])
    recap.write_formula("C5", "=Culvert!D8", None, 350)
    recap.write_row(5, 0, [3, "Sub Estimate No. 3 : Lump provision", 175])
    recap.write("B7", "Total Civil Cost:")
    recap.write_formula("C7", "=SUM(C4:C6)", None, 999)
    wb.close()


def make_structure_pdf(path):
    """Synthetic Schedule B: extent and length text, two headed structure tables, a summary.

    The summary says 1 box culvert (the estimate has 2). The pipe culvert table puts the pipe
    culvert at 12+505, 5 m from the estimate's 12+500. The text states a design length of
    10.05 km against a declared extent of 10 km.
    """
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text(
        (40, 50), "Upgradation of Alpha-Beta (Design Ch. 10+000 to Design Ch. 20+000)", fontsize=9
    )
    page.insert_text((40, 66), "The design length of the project road is 10.05 km.", fontsize=9)

    def table(y, heading, labels, rows):
        page.insert_text((40, y - 12), heading, fontsize=9)
        xs = [40 + 130 * i for i in range(len(labels) + 1)]
        ys = [y + 22 * i for i in range(len(rows) + 2)]
        for yy in ys:
            page.draw_line((xs[0], yy), (xs[-1], yy), width=0.8)
        for x in xs:
            page.draw_line((x, ys[0]), (x, ys[-1]), width=0.8)
        for r, row in enumerate([labels, *rows]):
            for c, text in enumerate(row):
                page.insert_text((xs[c] + 3, ys[r + 1] - 7), str(text), fontsize=8)

    table(
        140,
        "A. Details of New Construction of Box Culverts",
        ["Sr. No", "Design Chainage (km)", "Span (m)"],
        [["1", "10+000", "1 x 3"]],
    )
    table(
        260,
        "Additional pipe culverts shall be provided at following locations:",
        ["Sr. No", "Design Chainage (km)", "Span (m)"],
        [["1", "12+505", "1 x 1.2"]],
    )
    table(
        380,
        "7.7 A summary of Culverts, Bridges and Structures:",
        ["Sr. No.", "Name of the Structure", "Total Numbers"],
        [["1", "Box Culverts", "01"], ["2", "Pipe Culverts", "01"], ["3", "ROB", "-"]],
    )
    doc.save(str(path))
    doc.close()

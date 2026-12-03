"""Table collapse on raw rows shaped like the sample package (values are invented)."""

from nhai_review.extract.tables import (
    RawTable,
    collapse_document_tables,
    collapse_table,
    gate,
)

# Two header rows, merged cells -> None, leaf labels not aligned with data columns.
WIDE = [
    [
        "Sr.\nNo.",
        "Design Chainage\n(Km)",
        None,
        None,
        None,
        None,
        "Length (m)",
        None,
        None,
        None,
        None,
        "Paved\nWidth (m)",
        "Total\n(m)",
        "Remarks",
    ],
    [None, "", "From", "", "", "To", "LHS", "", "", "RHS", "", None, None, None],
    [
        "1",
        "10+000",
        None,
        None,
        "10+500",
        None,
        "500",
        None,
        "500",
        None,
        None,
        "10.00 (LHS)/\n7.50 (RHS)",
        "1000",
        "TCS-A",
    ],
    [
        "2",
        "11+200",
        None,
        None,
        "11+800",
        None,
        "600",
        None,
        "600",
        None,
        None,
        "5.50",
        "1200",
        "TCS-B",
    ],
]


def test_positional_labels_for_misaligned_headers():
    t = collapse_table(RawTable(page=3, rows=WIDE, source="s.pdf"))
    assert t.header_rows == 2
    assert t.labels == [
        "Sr. No.",
        "Design Chainage (Km) / From",
        "Design Chainage (Km) / To",
        "Length (m) / LHS",
        "Length (m) / RHS",
        "Paved Width (m)",
        "Total (m)",
        "Remarks",
    ]
    assert t.kept_columns == [0, 1, 4, 6, 8, 11, 12, 13]
    first = t.records()[0]
    assert first["Design Chainage (Km) / From"] == "10+000"
    assert first["Design Chainage (Km) / To"] == "10+500"
    assert first["Paved Width (m)"] == "10.00 (LHS)/ 7.50 (RHS)"
    assert gate(t).passed


def test_overlap_labels_when_boxes_exist():
    # Header 'Chainage' spans x 90..290; leaf 'From' / 'To' sit over the two data columns.
    rows = [
        ["Sr.", "Chainage", None, "Length"],
        ["", "From", "To", ""],
        ["1", "1+000", "1+500", "500"],
        ["2", "1+500", "2+000", "500"],
    ]
    bb = [
        [(50, 0, 90, 20), (90, 0, 290, 20), None, (290, 0, 350, 20)],
        [(50, 20, 90, 40), (90, 20, 190, 40), (190, 20, 290, 40), (290, 20, 350, 40)],
        [(50, 40, 90, 60), (90, 40, 190, 60), (190, 40, 290, 60), (290, 40, 350, 60)],
        [(50, 60, 90, 80), (90, 60, 190, 80), (190, 60, 290, 80), (290, 60, 350, 80)],
    ]
    t = collapse_table(RawTable(page=1, rows=rows, bboxes=bb, source="x.pdf"))
    assert t.labels == ["Sr.", "Chainage / From", "Chainage / To", "Length"]
    assert t.rows[0].bboxes[1] == (90, 40, 190, 60)


def test_empty_columns_and_rows_are_dropped():
    rows = [
        ["Sr. No.", "Item", "Blank", "Qty"],
        ["1", "Kerb", None, "10"],
        [None, None, None, None],
        ["2", "Drain", "", "20"],
    ]
    t = collapse_table(RawTable(page=1, rows=rows))
    assert t.labels == ["Sr. No.", "Item", "Qty"]
    assert len(t.rows) == 2


def test_numbering_row_is_header_not_data():
    rows = [
        ["Sr. No.", "Quantity", "Rate", "Amount"],
        ["1", "2", "3", "4"],
        ["1", "10", "5", "50"],
        ["2", "4", "5", "20"],
    ]
    t = collapse_table(RawTable(page=1, rows=rows))
    assert t.header_rows == 2
    assert len(t.rows) == 2


def test_continuation_is_stitched_and_restart_is_not():
    header = [["Sr.", "Chainage", None, "Len"], [None, "From", "To", None]]
    p1 = RawTable(1, header + [["1", "1+000", "1+500", "500"], ["2", "1+500", "2+000", "500"]])
    p2 = RawTable(2, [["3", "2+000", "2+500", "500"], ["4", "2+500", "3+000", "500"]])
    tables = collapse_document_tables([p1, p2])
    assert len(tables) == 1
    assert [r.cells[0] for r in tables[0].rows] == ["1", "2", "3", "4"]
    assert tables[0].page_last == 2

    p3 = RawTable(2, [["1", "9+000", "9+500", "500"], ["2", "9+500", "10+000", "500"]])
    assert len(collapse_document_tables([p1, p3])) == 2  # serial restarts: a new table

    far = RawTable(5, [["3", "2+000", "2+500", "500"]])
    assert len(collapse_document_tables([p1, far])) == 2  # not the next page


def test_repeated_header_on_next_page_continues():
    header = [["Sr.", "Chainage", None, "Len"], [None, "From", "To", None]]
    p1 = RawTable(1, header + [["1", "1+000", "1+500", "500"]])
    p2 = RawTable(2, header + [["2", "1+500", "2+000", "500"]])
    tables = collapse_document_tables([p1, p2])
    assert len(tables) == 1 and len(tables[0].rows) == 2


def test_gate_flags_dropped_rows_and_text_in_numeric_columns():
    header = [["Sr.", "Chainage", None, "Len"], [None, "From", "To", None]]
    ok = collapse_table(
        RawTable(
            1,
            header
            + [
                ["1", "1+000", "1+500", "500"],
                ["2", "1+500", "2+000", "500"],
                ["3", "2+000", "2+500", "500"],
            ],
        )
    )
    assert gate(ok).passed

    dropped = collapse_table(
        RawTable(
            1,
            header
            + [
                ["1", "1+000", "1+500", "500"],
                ["2", "1+500", "2+000", "500"],
                ["4", "2+500", "3+000", "500"],
            ],
        )
    )
    g = gate(dropped)
    assert not g.passed and any("goes from 2 to 4" in r for r in g.reasons)

    messy = collapse_table(
        RawTable(
            1,
            header
            + [
                ["1", "1+000", "1+500", "500"],
                ["2", "1+500", "2+000", "five hundred"],
                ["3", "2+000", "2+500", "500"],
                ["4", "2+500", "3+000", "500"],
                ["5", "3+000", "3+500", "500"],
            ],
        )
    )
    assert any("not numeric" in r for r in gate(messy).reasons)

    empty = collapse_table(RawTable(1, header))
    assert not gate(empty).passed

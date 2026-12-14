# Rule catalog

Status: **done** means implemented with tests; **planned** means designed, not built.
Tier: MVP is the target for the 14 Dec submission; stretch is cut first if time runs short
(cut order: STD rules, XLS-04, X-01).

| ID | Check | Tier | Status |
|---|---|---|---|
| SCH-01 | Chainage ranges contiguous: no gaps, overlaps or reversed ranges | MVP | done (TCS + Schedule B range tables) |
| SCH-02 | Length equals To minus From (escalates above 10 m) | MVP | done (TCS + Schedule B range tables; with several length columns, passes if any matches, else ALERT) |
| XLS-01 | Error values, severity ranked by lineage to RECAP | MVP | done |
| XLS-02 | Visible sheets that read hidden sheets | MVP | done |
| XLS-03 | Every sheet carries the master project title | MVP | done |
| XLS-04 | Sub-estimate numbers unique and consistent with RECAP | MVP | planned |
| XLS-05 | Formula pattern breaks (hard-coded value in a formula column) | stretch | planned |
| XLS-06 | Cached vs recomputed values | stretch | planned |
| BOQ-01 | Quantity x rate = amount in every abstract item | MVP | done (visible abstract sheets; column-numbering rows skipped) |
| BOQ-02 | Abstract totals add up; RECAP lines link to a total row, hold its value and convert Rs to Cr; RECAP total adds up | MVP | done (typed-in RECAP amounts are MANUAL_CHECK) |
| BOQ-03 | Duplicate items; priced zero-quantity items | stretch | planned |
| X-01 | Project length: declared design extent, stated lengths (at their precision, design vs existing kept apart), TCS Schedule start and end | MVP | done (PDF text and TCS Schedule; KMZ, curve report, deck planned) |
| X-02 | Structure numbers per type: Schedule B summary vs estimate structure rows | MVP | done |
| X-03 | Structure locations: every estimate structure in a Schedule B table at the same design chainage and type, and back | MVP | done (table type read from its heading) |
| X-05 | TCS type per chainage range across Schedule B, TCS Schedule, workbook | MVP | done (TCS Schedule vs Schedule B TCS listing; workbook planned) |
| X-04 | Design traffic: Traffic Survey, Pavement Design, DPR | stretch | planned |
| X-06 | Pavement type across TCS, estimate items, Pavement report, DPR | stretch | planned |
| X-07 | Deck headline claims vs estimate and schedules | stretch | planned |
| GEO-A | Curve report, KMZ line and schedule end chainage describe one alignment | MVP | planned |
| GEO-H | Radius vs centre-to-start distance; station continuity | MVP | planned |
| GEO-V | K = L / A; K against the project-declared table | MVP | planned |
| GEO-K | KMZ chainage labels sit at a consistent offset from the alignment | stretch | planned |
| GEO-W | Curve widening against the declared table | stretch | planned |
| SCH-03 | TCS widths vs declared carriageway widths in Schedule B | stretch | planned |
| PKG-01 | Expected document types present | MVP | done (file and folder names) |
| PKG-02 | Revision and date labels across files (ALERT only) | stretch | planned |
| PKG-03 | Duplicate pages and annexures by text hash | MVP | done (consecutive runs reported once) |
| STD-01, 02, 05 | Normalize IRC citations; same code with different editions; missing edition | MVP | planned |
| STD-03, 04 | Manual vs configuration; cited in DPR but absent in Schedule D (MANUAL_CHECK) | stretch | planned |
| PDF-01 | Bookmark and link target contains the heading | stretch | planned |
| TXT-01 | One place name spelled two ways | stretch | planned |
| EXT-01, 02 | Extraction alerts: table failed the gate; columns not recognised | n/a | done (pipeline) |

## Verdicts and severity

PASS, FAIL, ALERT (inputs missing or unreadable: the check could not run), MANUAL_CHECK (needs an
officer's judgement), NA. Severity applies to FAIL only: critical (affects approval or safety),
major (changes quantities or cost), minor (no downstream effect), advisory (needs judgement).

## Threshold sources

A rule that compares against a limit declares where the limit came from: `project` (read from
the DPR, Schedule B or D, or the consultant's own workbook sheets, flagged for officer
verification), `manual@<edition>`, or `expert`. Limits are never typed from memory.

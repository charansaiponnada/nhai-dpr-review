# Design summary

Condensed from the HLD and LLD. If this file and the code disagree, the code wins; update this
file in the same change.

## Pipeline

```
package -> intake (hash, classify) -> scheduler (page-range tasks) -> extractors
        -> normalizer (entities + evidence) -> store -> rules (stages 0-3) + lineage
        -> optional local-model roles -> findings -> review UI -> exports
```

Today the CLI runs this sequentially on the in-memory store (`pipeline.py`). The scheduler,
Postgres store, API and UI are not built.

## Key decisions and why

| Decision | Why |
|---|---|
| Rules decide, models assist | LLM audits miss many inserted inconsistencies and degrade with input size; fixed orchestration beat model-driven multi-agent in a comparable study. Deterministic checks are explainable and testable |
| No LangChain, ADK or A2A | The workflow is a fixed pipeline; a small custom harness keeps context short and auditable |
| PyMuPDF native extraction first | Real DPR PDFs have live text and vector drawings; OCR is a fallback behind an interface |
| Table gate before trust | Dropped rows and misaligned columns are caught by serial-number, type and column checks; failing tables escalate instead of feeding rules |
| Header labels by box overlap | Merged header cells make grid columns unreliable; overlap of cell boxes is robust, with a positional fallback |
| Workbook as dependency graph | Estimates are calculation engines; severity should follow what an error feeds, not which sheet it sits in |
| Postgres + PostGIS | Relational, spatial (alignment, chainage to coordinates) and JSONB evidence in one store |
| Local-only | DPR packages are confidential and must not leave the machine |
| Verdict separate from severity | ALERT and MANUAL_CHECK say "could not check" or "needs judgement" without pretending to be a pass or a failure |

## Table collapse (extract/tables.py)

1. Clean cells; detect the header block (rows before the first row starting with a serial number).
2. Drop columns empty in every data row (merged-cell artefacts).
3. Assign header labels to data columns by horizontal overlap of cell boxes; without boxes, spans
   fill to the right and the leaf row is matched one-to-one (exact column first, then the nearest
   free data column).
4. Stitch continuation pages: same grid, adjacent page, serial numbers carry on (a restart at 1
   is a new table); a repeated header also continues.
5. Gate: header present, serial numbers consecutive, numeric columns parse.

## Workbook lineage (extract/workbook.py, lineage/graph.py)

Read-only, formulas and cached values loaded separately. Formula operands become cell-level
edges (`'Sheet'!A1:B2`). `LineageGraph.reach` follows readers transitively. XLS-01 severity:
inside a RECAP or reaching a RECAP error = critical; reaching a RECAP total with the error masked
= major; visible sheet or feeding visible sheets = minor; hidden orphan = advisory.

## Data model

See `src/nhai_review/models.py` and `db/schema.sql`. Evidence locators: pdf {page, bbox},
xlsx {sheet, cell}, pptx {slide}, kmz {placemark}, package {file name, with the package file
list as text}. Boxes are unrotated page coordinates; apply the page rotation at render time.

Entities by source:

| Entity | Built by | From |
|---|---|---|
| `TCS_RANGE`, `SCHEDULE_RANGE` | `normalize/schedule.py`, `schedule_b.py` | From/To/Length tables |
| `STRUCTURE` | `normalize/schedule_b.py`, `estimate.py` | Schedule B tables with one chainage column (type from a type column or the table heading); estimate sheets with a chainage and a structure-type column (visible sheets only) |
| `BOQ_ITEM` | `normalize/estimate.py` | Abstract rows with numeric Quantity, Rate, Amount |
| `SUBESTIMATE` | `normalize/estimate.py` | `abstract_total` (a 'Total' row), `recap_line` (with the single cell its formula reads), `recap_total` |
| `PARAM` | `normalize/text.py`, `schedule_b.py` | `project_extent`, `project_length` (tagged design / existing / unlabelled), `page_hash`, `package_file`, `structure_count` (Schedule B summary) |

Workbook cell values are kept only for sheets up to 50,000 cells (abstracts, RECAP, structure
lists); the large measurement sheets keep formulas and errors only. PDF text is read from
reports and schedules; drawing sets (plan and profile, drawings) are skipped for text because
their text is CAD labels.

## Facts about real packages that shaped the design (shapes only, no data)

- Coordinates are UTM 43N (confirmed: all curve-report element start points coincide with KMZ
  line vertices).
- KMZ chainage labels are annotations offset from the alignment; use the curve-report elements
  and linear referencing for positions.
- Cost workbook: many hidden sheets feed visible ones; cached error cells appear in both.
- Chainage appears as `12+040`, `9+295.16m`, bare metres, and in existing and design systems.

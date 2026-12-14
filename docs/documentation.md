---
title: NHAI DPR Review Assistant
subtitle: Project documentation
---

# 1. What this is

The DPR Review Assistant reads a Detailed Project Report package for a National Highway section
and checks it the way an auditor would. It opens the main report, the technical schedules, the
cost estimate workbook, the drawings and the alignment file. It reads the tables, cells and
formulas in them, checks them against each other and against their own arithmetic, and hands the
reviewing officer a list of observations. Each observation points to the page and box, or the
sheet and cell, that it came from.

The tool runs on one machine. It makes no network calls, uses no hosted model and sends no
telemetry. It opens every input read-only.

Three rules shape the whole design:

- A rule decides every verdict. A language model, when one is added, may help read text or word a
  suggestion, but it never sets a verdict or a severity.
- A finding without evidence cannot be stored. The store refuses a failure whose evidence does
  not resolve to a real location in a real file.
- If an input cannot be read, the tool says so with an ALERT or a MANUAL_CHECK. A parse failure
  never turns into a pass.

# 2. The problem

A DPR for one highway section runs to thousands of pages across dozens of files, and the same
facts are written down in several of them. Project length appears in the main report, the
schedules and the alignment. Each culvert and bridge appears in Schedule B, the cost estimate and
the plan and profile drawings. Lane configuration appears in the TCS schedule, the typical
cross-sections and Schedule B. Costs roll up from item rates through abstract sheets to a RECAP
sheet.

Reviewers check this by sampling, because there is not enough time to check every row. The errors
that get through are ordinary ones:

- a structure priced in the estimate but missing from Schedule B, or listed at another chainage
- a schedule row whose length does not equal To minus From, or a gap between two rows
- an abstract item where quantity times rate is not the amount
- a RECAP line typed in by hand instead of linked to its sub-estimate total
- the same pages pasted into two reports, or a required report missing from the package

Each of these costs little to fix during review. After award it can mean a change of scope, a
cost variation, or a structure built in the wrong place.

# 3. How it works

The pipeline runs in five steps. `pipeline.py` runs them in order on an in-memory store.

```
package folder
  -> intake: hash every file, classify it by name
  -> extract: PDF tables and text, workbook cells, formulas and lineage
  -> normalise: typed entities, each with its source location
  -> rules: YAML packs with Python checks, stages 0 to 3
  -> outputs: report.md, findings.json, run_manifest.json
  -> review UI: the officer accepts, rejects or asks for information
```

## 3.1 Extraction

PDF pages are read with PyMuPDF from their native text layer. Table extraction (`extract/tables.py`)
works in five steps:

1. Clean the cells and find the header block: every row before the first row that starts with a
   serial number.
2. Drop columns that are empty in every data row. These are left over from merged cells.
3. Assign header labels to data columns by how much their cell boxes overlap horizontally. When
   boxes are missing, header spans fill to the right and the last header row is matched one to one.
4. Stitch tables that continue onto the next page. The grid must match, the page must be
   adjacent and the serial numbers must carry on. A restart at 1 begins a new table.
5. Run a verification gate. The header must be present, serial numbers must be consecutive and
   numeric columns must parse.

A table that fails the gate does not feed any rule. It raises EXT-01 with the page as evidence, so
the officer knows which table the tool could not trust.

Workbooks are opened read-only with openpyxl, once for cached values and once for formulas. Every
formula operand becomes an edge in a cell-level dependency graph (`lineage/graph.py`), including
references into hidden sheets. Rules use this graph to tell whether an error reaches the RECAP
total or sits in a sheet nothing reads.

Drawing sets are not read for text, because their text is CAD labels. They are still listed and
can be opened in the review UI.

## 3.2 Normalisation

Normalisers turn rows into entities. Each entity keeps a reference to the evidence for every value
it holds.

| Entity | Built by | From |
|---|---|---|
| `TCS_RANGE`, `SCHEDULE_RANGE` | `normalize/schedule.py`, `schedule_b.py` | From, To and Length tables |
| `STRUCTURE` | `normalize/schedule_b.py`, `estimate.py` | Schedule B structure tables; estimate rows with a chainage and a structure type |
| `BOQ_ITEM` | `normalize/estimate.py` | Abstract rows with numeric Quantity, Rate and Amount |
| `SUBESTIMATE` | `normalize/estimate.py` | Abstract totals, RECAP lines with the cell their formula reads, the RECAP total |
| `PARAM` | `normalize/text.py`, `schedule_b.py` | Declared extent, stated lengths, page hashes, package files, Schedule B structure counts |

A row that cannot be read still becomes an entity, with `None` in the unreadable field, so a rule
can raise an ALERT for it instead of skipping it.

Chainage is parsed from forms such as `12+040`, `9+295.16m` and bare metres. Design and existing
chainage are separate systems. A table with both is read on its design columns; a table with only
existing columns is labelled existing. No rule compares values across the two systems.

## 3.3 Evidence

Every value a rule uses carries an evidence record with a locator:

| Locator kind | Fields |
|---|---|
| `pdf` | document, page, bounding box in unrotated page coordinates |
| `xlsx` | document, sheet, cell |
| `pptx` | document, slide |
| `kmz` | document, placemark |
| `package` | the package file list itself |

`MemoryStore.add_finding` rejects a finding that cites an evidence id it does not hold, and
rejects a FAIL with no evidence at all.

## 3.4 Verdicts and severity

| Verdict | Meaning |
|---|---|
| PASS | The item was checked and is consistent |
| FAIL | The item was checked and is inconsistent; evidence is attached |
| ALERT | The check could not run: an input was missing or unreadable |
| MANUAL_CHECK | The documents allow more than one reading; an officer must decide |
| NA | The rule does not apply to this item |

Severity applies to FAIL only. Critical affects approval or safety. Major changes quantities or
cost. Minor has no downstream effect. Advisory needs judgement. Some rules raise severity from
magnitude (a length difference above 10 m) or from lineage (an error that reaches the RECAP total).

# 4. Rules

Each rule is one Python function in `rules/checks/` and one YAML pack in `rulepacks/`. The pack
holds the title, a plain-language interpretation, the parameters, the threshold source, the
default severity, the suggested action and embedded tests. Checks report every item they examine,
including passes, so the report shows what was found consistent as well as what failed.

Stages run in order: 0 checks the package, 1 checks within a document, 2 checks across documents.

| ID | Stage | Check | Threshold source | Default severity |
|---|---|---|---|---|
| PKG-01 | 0 | The package contains the main report, Schedules A to D, the TCS schedule, cross-sections, plan and profile, KMZ, cost estimate, and the traffic, pavement, geotechnical and bridge reports, matched by file and folder name | expert | major |
| PKG-03 | 0 | No page has text identical to another page; covers and dividers are skipped | expert | advisory |
| SCH-01 | 1 | Chainage ranges are contiguous: no gaps, no overlaps, no reversed ranges (tolerance 0.5 m) | project | major |
| SCH-02 | 1 | Length equals To minus From (tolerance 0.5 m; above 10 m it becomes major) | project | minor |
| BOQ-01 | 1 | In every abstract item, quantity times rate equals amount within Rs 1; above Rs 1,000 it is major | expert | major |
| BOQ-02 | 1 | Abstract totals add up; each RECAP line links to a total row, holds its value and converts rupees to crore correctly; the RECAP total adds up. A typed-in RECAP amount is a manual check | expert | major |
| XLS-01 | 1 | Cached error values, ranked by where they flow: into the RECAP is critical, masked on the way is major, visible is minor, hidden and unused is advisory | project | minor |
| XLS-02 | 1 | Visible sheets that read hidden sheets; higher when the hidden sheet holds errors or another project's title | project | advisory |
| XLS-03 | 1 | Every sheet carries the same project title; a sheet sharing fewer than 60% of the master title's words is flagged | project | advisory |
| X-01 | 2 | Every declared design extent agrees, stated lengths equal the extent at their written precision, and the TCS schedule starts and ends at the extent | expert | minor |
| X-02 | 2 | For each structure type, the Schedule B summary count equals the number of structures the estimate prices | project | major |
| X-03 | 2 | Each priced structure appears in Schedule B at the same design chainage and type, and each scheduled structure is priced (pairing window 50 m, tolerance 0.5 m) | expert | major |
| X-05 | 2 | Each TCS range carries the same cross-section type in the TCS schedule and in Schedule B | project | major |
| EXT-01, EXT-02 | n/a | A table failed verification, or its columns were not recognised | n/a | ALERT |

## 4.1 Where thresholds come from

No limit is typed from memory. Each pack names its source:

- `project`: the value is read from, or implied by, the project's own documents, and the officer
  should confirm it
- `manual@<edition>`: a named edition of an IRC or MoRTH manual (none are used yet)
- `expert`: a reviewed value set by a domain expert, such as the Rs 1 rounding tolerance in BOQ-01

## 4.2 Planned rules

The catalogue in `docs/rules.md` lists rules that are designed but not built. They include
sub-estimate numbering (XLS-04), design traffic across reports (X-04), pavement type across
documents (X-06), curve-report and KMZ alignment checks (GEO-A, GEO-H, GEO-V), IRC citation
editions (STD-01 to STD-05) and revision labels across files (PKG-02).

# 5. Installation and use

Python 3.10 or later is required. Development happens on Windows and CI runs on Ubuntu.

```bash
git clone https://github.com/charansaiponnada/nhai-dpr-review.git
cd nhai-dpr-review
python -m venv .venv
.venv\Scripts\activate              # Linux or macOS: . .venv/bin/activate
pip install -e ".[dev]"
```

To try it without a real package, build the synthetic demo:

```bash
python scripts/make_demo_package.py out/demo-package
nhai-review run out/demo-package --out out/demo
nhai-review serve --out out/demo --package out/demo-package
```

Then open `http://127.0.0.1:8787`.

## 5.1 Commands

| Command | What it does |
|---|---|
| `nhai-review run <folder> --out <dir>` | Reviews a package. `--only SCH-01,XLS-01` runs selected rules |
| `nhai-review serve --out <dir> --package <folder>` | Starts the review UI on `127.0.0.1:8787`. `--host` and `--port` change the address. Without `--package` the UI shows findings but cannot open source files |
| `nhai-review rules [--test]` | Lists rule packs and, with `--test`, runs their embedded tests |
| `nhai-review sample --out <dir> --per-rule 10` | Draws a stratified sample of findings into `accuracy_sample.csv` for labelling |
| `nhai-review score <csv>` | Computes precision per rule from a labelled sample |

## 5.2 Outputs

A run writes three files to the output folder, and the UI adds a fourth.

| File | Contents |
|---|---|
| `findings.json` | Every finding (id, rule, verdict, severity, title, detail, suggested action, evidence references), the evidence records, and a summary per rule of items checked, passed, failed, alerted and sent for manual check |
| `report.md` | A readable report: failures counted by severity, a table of results per rule, then every finding sorted by severity |
| `run_manifest.json` | Tool version, run time, the package name, every file with its size and SHA-256, the rule packs used, extraction statistics and files skipped for lack of a reader |
| `review.json` | The officer's decision and note per finding, written by the UI. It is kept apart from the machine output |

The same package and the same rule packs always give the same findings. Findings hold no clock
values and do not depend on dictionary order.

# 6. The review UI

`nhai-review serve` starts a small server built on Python's standard library. The frontend is
plain HTML, CSS and JavaScript with no external assets, so it works with no internet connection.

![The review workspace on the synthetic demo package: files, the source PDF with evidence boxed, and suggestions](images/review.png)

The Review view has three panes:

- **Files.** Every file in the package with its observation count, coloured by the worst severity
  among them. "All observations" and "Package checks" sit above the file list, and a summary at the
  bottom shows how many findings have been reviewed.
- **Source.** The file itself. PDF pages are rendered by the server and every cited value is boxed
  in its severity colour. Clicking a box opens its finding. Workbooks show the cells around the
  cited ones, with every cell of the selected finding outlined and the sheet tabs below.
- **Suggestions.** Findings sorted by severity, filtered by file, severity, review status and
  search text. The selected card shows the detail, evidence chips that jump to the source, the
  rule's reasoning and threshold source, the suggested correction, and Accept, Reject and Needs
  info buttons with a note field.

![A BOQ-02 finding in the cost estimate: the RECAP total cell outlined in its sheet](images/workbook.png)

The Rules view lists every rule with its interpretation, threshold source and counts. The Package
view lists files with their hashes, extraction statistics and skipped files. Export writes the
filtered findings, with review decisions, to a CSV file.

The header offers light, dark and system themes. Each decision shows a toast with an Undo button,
and clearing a recorded decision asks for confirmation first. Below 960 px wide, the file and
suggestion panes become drawers.

| Key | Action |
|---|---|
| `j` / `k` or arrow keys | Next or previous finding |
| `a`, `r`, `i` | Accept, reject, needs info |
| `/` | Focus the search box |
| `Ctrl K` | Search files and findings |

Links can open a view directly: `#<file name>`, `#<finding id>`, `#<finding id>:<evidence id>`,
`#rules` and `#package`.

## 6.1 API

| Endpoint | Returns |
|---|---|
| `GET /api/run` | Findings, evidence, manifest, report and saved reviews |
| `GET /api/files` | Package files relative to `--package` |
| `GET /api/doc?name=<file>` | Page sizes and evidence boxes for a PDF, sheet names for a workbook |
| `GET /api/page?name=<file>&page=<n>` | One PDF page as a PNG |
| `GET /api/source?id=<evidence id>` | A PNG crop for PDF evidence, a JSON cell window for workbook evidence |
| `POST /api/review` | Saves `{finding_id, status, note}`; status is draft, accepted, rejected or needs_info |

# 7. Testing and accuracy

The test suite (`pytest`) runs on synthetic data only. `tests/helpers.py` builds PDFs and
workbooks in code, with errors seeded where a test needs them. Rule packs carry their own tests,
which `nhai-review rules --test` runs. Lint and format checks use ruff.

Precision is measured on real packages by sampling. `nhai-review sample` draws findings stratified
by rule and verdict, a reviewer labels each one as a true positive, a false positive or unclear
against its cited page or cell, and `nhai-review score` computes precision per rule. The sample
CSV contains project text, so it stays in the git-ignored `out/` folder.

This method found one noisy rule. On a real package, SCH-02 raised 466 alerts on Schedule B
tables that had several length columns (per side and total). Checking each alert against its
cited values showed that one column matched the span in most rows. SCH-02 now passes a row if any
of its length columns equals the span, and raises an ALERT listing every value otherwise. Alerts
fell to 17: 11 unreadable cells and 6 rows where no column matched. No new failures appeared.

Recall is measured on synthetic packages with seeded errors, because real packages have no
ground-truth labels.

# 8. Extending the tool

To add a rule:

1. Write the check in `rules/checks/<module>.py` as a function `(store, params)` that yields an
   outcome for every item it examines, with evidence on every non-PASS outcome.
2. Add `rulepacks/<ID>.yaml` with the id, family, stage, title, interpretation, inputs, check,
   params, threshold source, severity, suggested action and tests.
3. Add an end-to-end test that confirms the finding carries the right evidence.
4. Update the status column in `docs/rules.md`.

Extractors return plain structures and never create findings. Normalisers turn those structures
into entities with evidence at the finest level available, a cell rather than a page. A new entity
type goes into `EntityType` in `models.py`.

`AGENTS.md` lists the conventions every change must keep: Python 3.10 compatibility, type hints,
line length 100, Pydantic v2 models, synthetic test data only.

# 9. Limitations

- The pipeline runs sequentially on an in-memory store. A process pool, a Postgres and PostGIS
  store and a review API are designed but not built.
- Scanned pages are not read. There is no OCR or vision fallback yet.
- Curve reports, KMZ alignment geometry and presentation decks are not checked.
- No language model is connected. The engine menu in the UI shows the local model slot as not
  configured.
- Schedule B normalisation covers chainage-range tables and structure tables. Other tables are
  listed but not checked.

# 10. Repository layout

```
src/nhai_review/
  extract/          PDF tables, workbook model, page router
  normalize/        entities from schedules, Schedule B, the estimate and report text
  rules/            engine, rule-pack loader and the checks
  rulepacks/        one YAML pack per rule, with embedded tests
  lineage/          workbook dependency graph
  store/            in-memory store with the evidence gate
  webui/            local review server and frontend
  pipeline.py       run order
  report.py         report.md, findings.json, run_manifest.json
  cli.py            nhai-review command
scripts/            synthetic demo package and documentation PDF builder
tests/              pytest suite on synthetic data
docs/               design notes, rule catalogue, UI notes, this document
```

# 11. Data policy

Real DPR packages are often confidential. This repository holds none. `.gitignore` blocks PDFs,
spreadsheets, decks and KMZ files, and tests build their inputs in code. Do not paste rows, page
text or project figures from a real package into tests, documentation, issues or commit messages.

# NHAI DPR Review Assistant

Evidence-first, rule-led review of Detailed Project Reports (DPRs) for National Highway projects.
Built for the NHAI Innovation Hackathon 8.0 (final submission 14 Dec 2026, 11:00).

The tool reads a DPR package, turns schedules, estimates and curve data into structured entities
that keep their source location, runs deterministic validators across them, and writes
severity-ranked observations for an officer to accept, reject or edit. A local language model is
planned for narrative extraction and wording only; it never decides whether something is wrong.

![Review workspace: package files, the source PDF with evidence highlighted, and suggestions](docs/images/review.png)

## See it

The review workspace has three panes, like a LaTeX editor next to its PDF:

- **Files**: every file in the package, each with a count of its observations, coloured by the
  worst severity.
- **Source**: the real document. PDF pages are rendered with every cited value boxed in its
  severity colour. Workbooks show the cells around the cited ones, with all of a finding's cells
  (quantity, rate, amount) outlined together. Click a box to open its suggestion.
- **Suggestions**: what each rule found, the evidence chips that jump to the source, a suggested
  change, and Accept / Reject / Needs info with a note. Decisions are saved to `review.json` next
  to the run (`j`/`k` to move, `a` to accept, `r` to reject).

| Workbook evidence, outlined in place | Engine menu: rules decide, a local model may only assist |
|---|---|
| ![BOQ-01 finding: quantity, rate and amount cells outlined in the abstract sheet](docs/images/workbook.png) | ![Engine menu: rules engine active, local LLM not configured](docs/images/engines.png) |

![Rules tab: what each rule checks, its threshold source, and checked, pass and fail counts](docs/images/rules.png)

The screenshots use a synthetic package, not the hackathon sample. Try it:

```bash
pip install -e ".[dev]"
python scripts/make_demo_package.py out/demo-package
nhai-review run out/demo-package --out out/demo
nhai-review serve --out out/demo --package out/demo-package
```

Open `http://127.0.0.1:8787`. A link like `#fi-000012` opens that finding with its source.

## Principles

- **Rules decide, models assist.** Every finding comes from a checkable rule.
- **Evidence or it does not exist.** A finding needs resolvable evidence (page and box, sheet and
  cell). The store refuses findings without it (the grounding gate).
- **Fail loudly.** Unreadable or missing inputs produce ALERT or MANUAL_CHECK, never a silent pass.
- **Local-only.** No document content leaves the machine. No hosted APIs.
- **Assist the officer.** Every finding is labelled machine-generated and starts as a draft.

## Status

| Area | State |
|---|---|
| Chainage and value parsers | done, tested |
| PDF table extraction: merged-cell collapse, header assignment, page stitching, verification gate | done, tested on synthetic PDFs |
| Page probe and router (text, table, CAD, OCR, vision) | functions done, not wired into the pipeline |
| TCS schedule normalizer and rules SCH-01, SCH-02 | done, tested |
| Schedule B chainage-range tables (From/To/Length) normalized into SCHEDULE_RANGE and checked by SCH-01/SCH-02 | done; conservative on ambiguous length columns (ALERT, not false FAIL) |
| Cross-document rule X-05: TCS type per range, TCS Schedule vs Schedule B | done, tested; design and existing chainage never mixed |
| Workbook model, cell-level lineage, rules XLS-01, XLS-02, XLS-03 | done, tested on synthetic workbooks |
| Cross-document rules X-01 (project length), X-02 (structure numbers), X-03 (structure locations and types) | done, tested on a synthetic package |
| Cost-estimate rules BOQ-01 (qty x rate), BOQ-02 (abstract and RECAP tie-outs) | done, tested on a synthetic workbook |
| Package rules PKG-01 (expected documents), PKG-03 (duplicate pages) | done, tested |
| Accuracy tooling: `nhai-review sample` / `score` (per-rule precision from labelled findings) | done, tested |
| CLI, `report.md`, `findings.json`, run manifest | done, tested |
| Local review UI (`nhai-review serve`) | done, stdlib local server + static frontend |
| Postgres store, API, review workflow persistence | schema written (`db/schema.sql`, syntax-checked only); not built |
| Scheduler (process pool, resumable tasks) | not built |
| Curve-report rules, KMZ/PostGIS, deck tables | not built |
| Local LLM harness, OCR/vision fallback, annotated exports | not built |

**Real sample package has been run locally** (outputs git-ignored under `out/`). Before submission,
re-run full `pytest`, `ruff`, and rule-pack tests in a clean environment and manually spot-check a
sample of findings against source pages/cells.

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
nhai-review rules --test        # list rule packs and run their embedded tests
nhai-review run /path/to/package --out out
nhai-review serve --out out --port 8787
```

Outputs in `out/` (git-ignored): `report.md`, `findings.json`, `run_manifest.json`. The local UI
reads those files and lets you filter findings and inspect evidence.

Optional local database (untested here, needs Docker): `docker compose up -d db`.

## Data policy

The sample DPR material must not be shared, published or used for anything else. `.gitignore`
blocks data files, tests build synthetic inputs in code, and runtime makes no network calls.
Keep this repository private until submission.

## Layout

```
src/nhai_review/
  chainage.py, values.py     parsers (12+040, 9+295.16m, 10.00 (LHS)/7.50 (RHS))
  models.py                  Evidence, Entity, Finding, Verdict, Severity
  store/                     in-memory store with the grounding gate
  extract/                   tables.py (collapse, gate), pdf.py, router.py, workbook.py
  normalize/                 schedule.py (table rows -> TCS_RANGE entities)
  lineage/                   cell-level dependency graph for workbooks
  rules/                     engine, pack loader, checks/ (Python), testing.py
  rulepacks/                 one YAML pack per rule (interpretation, params, source, tests)
  pipeline.py, report.py, cli.py
  webui/                       local stdlib review UI (server + static frontend)
db/schema.sql                 Postgres + PostGIS schema
docs/                         design, rules, frontend, submission/concept/technical docs
tests/                        synthetic fixtures only (see tests/fixtures/README.md)
AGENTS.md                     instructions for coding agents
```

See `docs/design.md` for the architecture and trade-offs and `docs/rules.md` for the rule catalog.
Licence: not chosen yet.

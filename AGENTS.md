# AGENTS.md

Instructions for coding agents (and humans) working in this repository.

## What this is

An evidence-first, rule-led review assistant for NHAI Detailed Project Reports. Read `README.md`
for status and `docs/design.md` for the architecture. The submission deadline is 7 Dec 2026 11:00.

## Non-negotiable rules

1. **Never commit sample data.** The sample package must not be shared or published. Do not add
   PDFs, spreadsheets, decks or KMZ files, and do not paste real rows, page text or project
   figures into tests, docs, fixtures or commit messages. Build synthetic inputs in code
   (`tests/helpers.py`). `.gitignore` blocks data files; do not weaken it.
2. **Local-only.** No network calls at runtime, no hosted LLM APIs, no telemetry. Any model call
   goes through a local OpenAI-compatible endpoint behind an `LLMClient` interface (not built yet).
3. **Rules decide, models assist.** A model may extract, match or write text. It must never set a
   verdict or severity, and it must never be the only source of a finding.
4. **Evidence or it does not exist.** A FAIL needs evidence that exists in the store. Do not bypass
   `MemoryStore.add_finding`.
5. **Fail loudly.** If an input cannot be read, emit ALERT or MANUAL_CHECK with evidence. Never
   skip silently, never guess, never turn a parse failure into a PASS.
6. **No remembered thresholds.** Never type an IRC or MoRTH limit from memory. A rule threshold
   comes from the project's own documents (`source: project`), a named edition
   (`source: manual@<edition>`), or an expert (`source: expert`), and the pack says which.
   Check which edition of a manual the project cites; an older public edition is a different document.
7. **Existing vs design chainage are different systems.** Never compare across them, or across
   alignment revisions, without an explicit mapping.
8. **Read-only on inputs.** Never write back to a source workbook or PDF.
9. **Determinism.** Same input and same rule packs give the same findings. No randomness, no
   dependence on dict ordering, no clock in findings.

## Commands

```bash
pip install -e ".[dev]"
pytest                        # all tests, synthetic data only
ruff check src tests          # lint
ruff format src tests         # format (CI runs ruff format --check)
nhai-review rules --test      # run the tests embedded in rule packs
nhai-review run <folder> --out out
```

## Conventions

- Python 3.10 compatible (no 3.11+ only features). Type hints throughout. Line length 100.
- Pydantic v2 for data models. Dataclasses for internal structures.
- `import pymupdf` (not `fitz`).
- Tests are plain pytest in `tests/`, import helpers as `from .helpers import ...`.
- One commit per logical change, imperative subject line.

## How to add a rule

1. Write the check in `src/nhai_review/rules/checks/<module>.py`: a function
   `(store, params) -> Iterator[CheckOutcome]`. Yield an outcome for every item examined,
   including PASS, so the report can say what is consistent. Attach `EvidenceRef`s to every
   non-PASS outcome.
2. Add `src/nhai_review/rulepacks/<ID>.yaml`: `id`, `family`, `stage` (0 package, 1 within a
   document, 2 across documents, 3 parameters), `title`, plain-language `interpretation`,
   `inputs`, `check` (`module.function`), `params`, `source`, default `severity`,
   `suggested_action`, and `tests`.
3. Entity-based rules get embedded `tests` (entities in, verdict counts out). Workbook rules are
   tested with synthetic workbooks in `tests/` (see `tests/test_workbook_lineage.py`).
4. Add an end-to-end test that checks the finding carries the right evidence.
5. Update the status column in `docs/rules.md`.

Severity applies to FAIL only. Escalate severity from lineage or magnitude where it helps
(see `checks/workbook.py` and `checks/schedule.py`).

## How to add an extractor or entity type

- Extractors return plain structures (`RawTable`, `WorkbookModel`); they do not create findings.
- Normalizers (`normalize/`) turn them into entities with evidence at the finest useful level
  (a cell, not a page). Rows that cannot be read still become entities with `None` values so a
  rule can raise an ALERT.
- Add the entity type to `EntityType` and document it in `docs/design.md`.

## Definition of done

- `pytest`, `ruff check` and `ruff format --check` pass.
- New behaviour has a synthetic-data test, including the failure case.
- No real data, no network access, no new hard-coded limits.
- `README.md` status and `docs/rules.md` are updated.

## Known gaps (do not assume these exist)

Scheduler and process pool, Postgres store, API, review UI, Schedule B parsing, cost-estimate
BOQ rules, curve-report rules (GEO-H, GEO-V), KMZ loading with PostGIS, deck tables, LLM harness,
OCR or vision fallback, annotated PDF export. The code has not been run on the real sample.

## Platform notes

Windows is a target. Process pools use spawn: guard entry points with
`if __name__ == "__main__":`, open documents inside each worker, and never pass PyMuPDF objects
between processes.

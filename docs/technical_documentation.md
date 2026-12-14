# Technical Documentation — NHAI DPR Review Assistant

## 1. Solution architecture

```text
DPR package folder
  -> intake/classify (pipeline.py)
  -> extractors
       - PDF tables: extract/pdf.py + extract/tables.py
       - workbooks: extract/workbook.py
  -> normalizers
       - TCS ranges: normalize/schedule.py
       - Schedule B ranges: normalize/schedule_b.py
  -> store (store/memory.py, grounding gate)
  -> rules engine (rules/engine.py, rulepacks/*.yaml, rules/checks/*.py)
  -> outputs (report.py): report.md, findings.json, run_manifest.json
  -> local review UI (webui/server.py + static/*)
```

### Components

- **Models** (`models.py`): `Evidence`, `Locator`, `Entity`, `FindingDraft/Finding`, `Verdict`,
  `Severity`, `RuleSummary`.
- **Store** (`store/memory.py`): in-memory backend; refuses unknown evidence refs; refuses FAIL
  findings without evidence.
- **Extractors**: raw table extraction and workbook graph extraction. Extractors do not create findings.
- **Normalizers**: create entities with evidence refs; unreadable/ambiguous values become ALERT inputs.
- **Rules**: YAML metadata + Python checks. Checks return outcomes for every examined item, including PASS.
- **Report/UI**: JSON/Markdown outputs; local stdlib server for review.

## 2. Validation logic

### Schedule rules

- **SCH-01 Chainage ranges contiguous**: for contiguous schedules (TCS), adjacent rows must meet
  within tolerance; gaps/overlaps/reversed ranges FAIL. For non-contiguous Schedule B range tables,
  gaps/overlaps are not checked; reversed ranges still FAIL.
- **SCH-02 Length equals To minus From**: `abs((To-From)-Length) <= tolerance` passes; differences
  above major threshold escalate severity. Missing/unreadable chainage/length yields ALERT.
  Ambiguous Schedule B length columns (e.g., LHS/RHS/Total present without unambiguous total) are
  marked ambiguous and produce ALERT, not false FAIL.

### Cross-document rules

- **X-05 TCS type per chainage range**: every TCS Schedule range is matched to the Schedule B TCS
  listing by From/To chainage (within tolerance, same chainage system only). Same type passes,
  a different type FAILs with evidence from both documents, an unreadable type is an ALERT, and a
  range found in only one document is a MANUAL_CHECK. If one side has no ranges at all, the rule
  raises an ALERT instead of passing.

### Chainage systems

Range tables that carry both Existing and Design chainage columns are read on the design columns;
tables with only Existing columns are labelled `existing`. Rules never match ranges across
systems.

### Workbook rules

- **XLS-01 Error values ranked by lineage**: cached workbook errors are reported with severity based
  on dependency reach (RECAP/visible/hidden impact).
- **XLS-02 Visible sheets read hidden sheets**: flags hidden dependencies; escalates when hidden sheet
  has errors or foreign project title.
- **XLS-03 Project title consistency**: compares sheet titles against dominant project title.

### Evidence and fail-loud behavior

- Every FAIL must include evidence refs resolvable in store.
- Extraction/table-gate failures emit `EXT-01`/`EXT-02` ALERT findings with page evidence.
- Missing/unhandled inputs are reported in manifest/skipped files; no silent pass.

## 3. Performance / accuracy assessment

### Automated checks

Run locally:

```bash
python -m compileall src tests
pytest
ruff check src tests
ruff format --check src tests
nhai-review rules --test
```

### Run on a real package (local, not committed)

The pipeline has been run end to end on a real DPR package. Outputs stay under the git-ignored
`out/` folder and are not reproduced here, because the package is confidential.
On that package X-05 matched every TCS Schedule range to the Schedule B TCS listing, and choosing
design over existing chainage columns removed a false SCH-02 length mismatch.

### Precision method

```bash
nhai-review sample --out out --per-rule 10   # writes out/accuracy_sample.csv
# reviewer checks each row against the cited page or cell, labels tp / fp / unclear
nhai-review score out/accuracy_sample.csv    # precision = tp / (tp + fp), per rule
```

The sample is stratified by rule and verdict and evenly spaced by finding id. The same
findings always give the same sample. The CSV contains project text and stays in `out/`.

First result: the SCH-02 alerts on Schedule B. Most come from tables with several length columns
(per side and total), where the normalizer marks the length as ambiguous rather than risk a false
FAIL. Re-checking each alert against its own cited values found three groups. In the largest,
To minus From equals the picked length exactly. In the second, the picked column is a both-sides
total (exactly twice the span), so a FAIL there would have been false. The third, a small group,
has cells that really are unreadable. No alert hid a real length error. The guard prevented false
FAILs, but its alerts were noisy.

Fix: when a table has several length columns, SCH-02 now passes a row if any one of them equals
the span. Otherwise it raises an ALERT listing every column's value, and never a FAIL. On that
package, SCH-02 alerts fell from 466 to 17 (11 unreadable cells, 6 rows where no column matches)
with no new FAILs. The 6 non-matching rows are left for officer review.

Recall is measured on synthetic packages with seeded errors (`tests/`), not on real packages, which
have no ground-truth labels.

## 4. Limitations

- No scheduler/process pool; pipeline runs sequentially.
- No Postgres/API/review workflow persistence; in-memory store only.
- Schedule B normalization currently targets chainage-range tables with From/To/Length; non-range tables not normalized.
- No cost-estimate BOQ rules or curve/KMZ/geo rules; one cross-document rule (X-05) so far.
- Router/OCR/vision/LLM assist not wired.
- pytest 9.2 fails with an internal `NodeId` error on Python 3.10.0, so dev dependencies pin
  `pytest<9`. The full suite passes in a clean virtual environment.
- Outputs from real packages may include sensitive project information and are git-ignored; do not commit.

## 5. Potential for further development

- Implement X-01/X-02 cross-document consistency checks.
- Add BOQ/cost arithmetic and recap tie-outs with lineage.
- Add curve report + KMZ/PostGIS alignment checks with explicit design/existing chainage mapping.
- Wire router and OCR/vision fallback behind interfaces and confidence gates.
- Add local LLMClient for extraction/writing assistance with strict citation/grounding checks.
- Add Postgres store, review workflow API, accept/reject/edit audit trail, and annotated PDF export.
# Concept Note — NHAI DPR Review Assistant

## Proposed solution

An evidence-first, rule-led assistant that reviews NHAI DPR packages and produces structured,
traceable draft observations for officers. The system extracts structured entities from DPR PDFs,
spreadsheets, drawings metadata, and schedules; runs deterministic validation rules; and emits
findings with source evidence, severity, and suggested action.

The design intentionally separates **extraction** from **judgement**: rules decide verdict and
severity; AI/ML components assist with extraction, matching, and wording only.

## Methodology

1. **Intake and manifest**. Hash files, classify by type/name, record run manifest for traceability.
2. **Extraction**. Native PDF table/text extraction (PyMuPDF), workbook parsing (openpyxl) with
   formula/cached-value/cell lineage capture. Table extraction uses merged-cell collapse, header
   overlap assignment, page stitching, and a verification gate.
3. **Normalization**. Convert raw rows/cells into typed entities (e.g., `TCS_RANGE`,
   `SCHEDULE_RANGE`) with chainage values, properties, and evidence locators.
4. **Deterministic validation**. Rule packs (YAML metadata + Python checks) evaluate entities and
   emit PASS/FAIL/ALERT/MANUAL_CHECK/NA. FAIL findings require evidence and severity.
5. **Lineage-aware workbook checks**. Build cell dependency graph; escalate error severity by impact
   on RECAP/visible sheets.
6. **Review UI**. Local web UI for filtering findings, inspecting evidence, and supporting officer
   review. All outputs are machine-generated drafts.
7. **Future AI assistance**. Local LLM (OpenAI-compatible endpoint behind `LLMClient`) for narrative
   extraction/summarization only; never sets verdict/severity; never sole evidence source.

## Technology stack

- **Language/runtime**: Python 3.10, Windows-compatible.
- **PDF/document extraction**: PyMuPDF (`pymupdf`) for native text/tables/bboxes.
- **Spreadsheets**: openpyxl for values/formulas/sheet state; xlsxwriter in synthetic tests.
- **Data models**: Pydantic v2 models for Evidence/Entity/Finding/RulePack.
- **Rules**: YAML rule packs + Python check functions; deterministic execution.
- **Storage**: in-memory store with grounding gate; target Postgres + PostGIS schema in `db/schema.sql`.
- **Frontend**: local stdlib HTTP server + static HTML/CSS/JS (no external CDN/runtime dependency).
- **Quality**: pytest, ruff, synthetic fixtures; no real project data committed.

## Intended application

- NHAI DPR appraisal support for technical schedules, cost workbook hygiene, and cross-document
  consistency checks.
- Produce an officer-reviewable observation register with source evidence and suggested action.
- Reduce manual sample-based checking by running exhaustive deterministic checks where structured
  extraction is reliable; flag extraction uncertainty as ALERT/MANUAL_CHECK.
- Enable auditable runs: same input + same rule packs => same findings; run manifest records files,
  hashes, rules, and extraction stats.
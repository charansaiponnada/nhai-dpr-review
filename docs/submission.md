# Hackathon Submission Mapping

This document maps the repository to NHAI Innovation Hackathon 8.0 deliverables.

## Problem statement fit

NHAI asks for AI/ML/document intelligence/CV solutions that automate aspects of DPR review, with
reliable, explainable, evidence-linked observations that assist officers.

## Deliverable mapping

| Hackathon deliverable | Repository artifact | Status |
|---|---|---|
| 1. Concept note (solution, methodology, tech stack, intended application) | `docs/concept_note.md` | draft in-repo |
| 2. Working prototype / PoC for technical schedule validation and cross-document consistency checking | `src/nhai_review/`, CLI `nhai-review run`, rules SCH/XLS/X-05, Schedule B normalization | implemented MVP slice |
| 3. Sample outputs with discrepancies, source references, supporting evidence | `out/` (git-ignored local run), `report.md`, `findings.json`, `run_manifest.json`; UI via `nhai-review serve` | local sample run available, not committed |
| 4. Technical documentation (architecture, validation logic, performance/accuracy, limitations, future development) | `docs/design.md`, `docs/rules.md`, `docs/frontend.md`, `docs/technical_documentation.md` | draft/in progress |
| 5. Source code with technical documentation | repo source + tests + docs | in progress |

## Expected solution characteristics

- **Evidence-linked observations**: `Evidence`/`Locator`/`EvidenceRef`; store grounding gate refuses FAIL findings without known evidence.
- **Severity classification**: Critical/Major/Minor/Advisory for FAIL; ALERT/MANUAL_CHECK/NA for non-failure states.
- **No unsupported assertions**: deterministic rule checks over extracted values; unreadable inputs become ALERT/MANUAL_CHECK.
- **Assist, not replace**: findings marked `machine_generated=true`, `status=draft`; UI labels "pending officer review".

## Current prototype scope

Implemented:
- PDF table extraction, collapse, header assignment, page stitching, verification gate.
- TCS Schedule normalization and SCH-01/SCH-02 checks.
- Schedule B From/To/Length range normalization and conservative SCH-02 checks; ambiguous length columns produce ALERT.
- Workbook model, cell lineage, XLS-01/XLS-02/XLS-03.
- CLI, report/findings/manifest outputs.
- Local review UI.

Planned / gaps:
- Schedule B non-range tables, BOQ/cost rules, curve/KMZ/geo rules, cross-document rules other than X-05.
- Router wiring, OCR/vision fallback, local LLM assist interface.
- Postgres/API/review workflow persistence, annotated exports.
- Full real-sample accuracy assessment and officer workflow evaluation.
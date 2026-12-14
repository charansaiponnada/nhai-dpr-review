# Frontend / Review UI

The review UI is a local, dependency-free web app served by `nhai-review serve`. It reads
`findings.json`, `run_manifest.json`, and `report.md` from an output directory and presents them
for officer review.

## Run

```bash
nhai-review run "path/to/package" --out out
nhai-review serve --out out --host 127.0.0.1 --port 8787 --package "path/to/package"
```

`--package` is optional. With it, each evidence card gets **Show in source**: the PDF page
rendered with the evidence highlighted, or the workbook cells around the cited cell. Sources are
opened read-only.

Open `http://127.0.0.1:8787`.

## What it shows

- **Observations**: severity strip (critical, major, minor, advisory, manual check, could not
  check; each is a filter), family chips, search, review-status filter, CSV export. The list is
  sorted by severity; `j`/`k` or arrow keys move through it.
- **Finding detail**: verdict, severity, the rule's plain-language interpretation and threshold
  source, detail, suggested action, and every evidence reference with its locator.
- **Officer review**: accept, reject or ask for information, with a note. Decisions are saved to
  `review.json` in the output folder; findings themselves are never edited.
- **Rules & coverage**: every rule, what it checked, and how many items passed.
- **Package**: files, hashes, extraction stats and skipped files.

- **Links**: `#<finding id>` selects a finding, `#<finding id>:source[:n]` also opens evidence
  `n`'s preview, `#rules` and `#package` open those tabs.

## API

- `GET /api/run`: findings, evidence, manifest, report and saved reviews.
- `GET /api/source?id=<evidence id>`: PNG for PDF evidence, JSON cell window for workbook
  evidence, file list for package evidence. Needs `--package`.
- `POST /api/review` `{finding_id, status, note}`: status is draft, accepted, rejected or
  needs_info. Unknown finding ids are rejected.

## Design constraints

- Local-only: static files and JSON are served from localhost; no CDN, no telemetry, no external APIs.
- Evidence-first: UI renders only what is present in output artifacts; it does not infer missing evidence.
- Officer-in-the-loop: findings are displayed as draft/machine-generated observations.
- No sample data in repo: real run outputs remain in git-ignored `out/`.

## Files

- `src/nhai_review/webui/server.py` — stdlib ThreadingHTTPServer, `/api/run`, `/api/source`, `/api/review`, static files.
- `src/nhai_review/webui/static/index.html` — layout.
- `src/nhai_review/webui/static/app.js` — data loading, filters, detail rendering.
- `src/nhai_review/webui/static/styles.css` — styling/print layout.
- `tests/test_webui.py` — API, static, source preview and review tests.
# Frontend / Review UI

The review UI is a local, dependency-free web app served by `nhai-review serve`. It reads
`findings.json`, `run_manifest.json`, and `report.md` from an output directory and presents them
for officer review.

## Run

```bash
nhai-review run "path/to/package" --out out
nhai-review serve --out out --host 127.0.0.1 --port 8787
```

Open `http://127.0.0.1:8787`.

## What it shows

- **Run summary**: package name, generation time, finding counts, severity counts, rule summary table.
- **Findings list**: filter/search by rule, verdict, severity, and text.
- **Finding detail**: title, rule, verdict, severity, status, machine-generated label, detail, suggested action.
- **Evidence**: each evidence reference resolves to document/page/bbox or workbook sheet/cell, extracted text, extraction method, and confidence.
- **Manifest/extraction**: file hashes/sizes, extraction stats, skipped files.

## Design constraints

- Local-only: static files and JSON are served from localhost; no CDN, no telemetry, no external APIs.
- Evidence-first: UI renders only what is present in output artifacts; it does not infer missing evidence.
- Officer-in-the-loop: findings are displayed as draft/machine-generated observations.
- No sample data in repo: real run outputs remain in git-ignored `out/`.

## Files

- `src/nhai_review/webui/server.py` — stdlib ThreadingHTTPServer, `/api/run`, static file serving.
- `src/nhai_review/webui/static/index.html` — layout.
- `src/nhai_review/webui/static/app.js` — data loading, filters, detail rendering.
- `src/nhai_review/webui/static/styles.css` — styling/print layout.
- `tests/test_webui.py` — API/static smoke test.
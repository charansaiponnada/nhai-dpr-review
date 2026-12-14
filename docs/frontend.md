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

The **Review** view has three panes:

- **Files**: the package tree (from `--package`, else the documents the evidence names), each file
  with its observation count coloured by the worst severity. "All observations" and "Package
  checks" (evidence that is the file list itself) sit on top.
- **Source**: the file itself. PDF pages are rendered by the server and every cited value is boxed
  in its severity colour (from the evidence bbox, else a text search on the page). Workbooks show a
  window of cells around the cited ones, with every cell of the selected finding outlined and the
  sheet tabs below. Page navigation and zoom sit in the pane header.
- **Suggestions**: cards sorted by severity, filtered by file, severity, review status and search.
  The selected card shows the detail, evidence chips (click to jump), the suggested change, the
  rule's interpretation and threshold source, and Accept / Reject / Needs info with a note.

The **engine menu** (top right) shows what decides verdicts (the rules engine) and the optional
local model, which is not configured; a model may extract or word text and never sets a verdict.

**Rules** lists every rule with what it checked and how many items passed. **Package** shows files,
hashes, extraction stats and skipped files.

- **Themes**: light, dark or system (follows the OS), chosen in the header and kept in
  `localStorage`. Colours are CSS variables per `[data-theme]` in `styles.css`.
- **Feedback**: each decision shows a toast with Undo; clearing a recorded decision asks first.
- **Small screens**: under 960 px the files and suggestions panes become drawers; the sidebar can
  also be collapsed on desktop.
- **Keys**: `j`/`k` or arrows move, `a` accept, `r` reject, `i` needs info, `/` search,
  `Ctrl K` (or `⌘ K`) opens a palette over files and observations.
- **Links**: `#<file name>` opens a file and its observations, `#<finding id>` opens a finding with its source, `#<finding id>:<evidence id>` jumps
  to one piece of evidence, `#rules` and `#package` open those views. `?engines` opens the engine
  menu on load (used for screenshots).

## API

- `GET /api/run`: findings, evidence, manifest, report and saved reviews.
- `GET /api/files`: package files, relative to `--package`.
- `GET /api/doc?name=<file>`: page sizes and evidence boxes for a PDF, sheet names for a workbook.
- `GET /api/page?name=<file>&page=<n>`: one full PDF page as PNG.
- `GET /api/source?id=<evidence id>`: PNG crop for PDF evidence, JSON cell window for workbook
  evidence, file list for package evidence.
- `POST /api/review` `{finding_id, status, note}`: status is draft, accepted, rejected or
  needs_info. Unknown finding ids are rejected.

All file endpoints need `--package` and open sources read-only.

## Design constraints

- Local-only: static files and JSON are served from localhost; no CDN, no telemetry, no external APIs.
- Evidence-first: UI renders only what is present in output artifacts; it does not infer missing evidence.
- Officer-in-the-loop: findings are displayed as draft/machine-generated observations.
- No real project data in repo: real run outputs remain in git-ignored `out/`.

## Files

- `src/nhai_review/webui/server.py` — stdlib ThreadingHTTPServer, the API above and static files.
- `src/nhai_review/webui/static/index.html` — layout.
- `src/nhai_review/webui/static/app.js` — data loading, filters, detail rendering.
- `src/nhai_review/webui/static/styles.css` — theme tokens, layout and responsive rules.
- `src/nhai_review/webui/static/icon.svg` — app icon, also the favicon.
- `tests/test_webui.py` — API, static, source preview and review tests.
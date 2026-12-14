"""Small stdlib HTTP server for the local review UI.

Serves the static frontend and JSON endpoints over an output directory produced by
``nhai-review run``:

- ``GET /api/run``: findings, evidence, manifest, report and saved officer reviews.
- ``GET /api/source?id=<evidence id>``: the evidence in its source document. A PDF page comes
  back as a PNG with the cited value highlighted; a workbook cell as JSON with the rows around
  it. Needs the package folder (``serve(..., package_dir=...)``); sources are opened read-only.
- ``POST /api/review``: save an officer's decision on a finding to ``review.json`` in the
  output folder. Findings themselves are never changed.

Binds to localhost; no network calls beyond the local browser.
"""

from __future__ import annotations

import json
import mimetypes
import threading
import warnings
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

STATIC_DIR = Path(__file__).resolve().parent / "static"
REVIEW_STATUSES = ("draft", "accepted", "rejected", "needs_info")
MAX_NOTE = 2000
MAX_BODY = 16_000
CELL_WINDOW_ROWS = 4  # rows shown above and below a cited cell
CELL_WINDOW_COLS = (3, 6)  # columns shown left and right of a cited cell
RENDER_ZOOM = 1.6
_review_lock = threading.Lock()


def _safe_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=4)
def _evidence_index(findings_path: str, mtime: float) -> Dict[str, dict]:
    data = json.loads(Path(findings_path).read_text(encoding="utf-8"))
    return {e["id"]: e for e in data.get("evidence", [])}


@lru_cache(maxsize=8)
def _package_files(package_dir: str) -> Dict[str, Path]:
    """File name -> path. Evidence names documents by file name; first match in sorted order."""
    out: Dict[str, Path] = {}
    for p in sorted(Path(package_dir).rglob("*")):
        if p.is_file():
            out.setdefault(p.name, p)
    return out


@lru_cache(maxsize=2)
def _workbook(path: str):
    import openpyxl

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return openpyxl.load_workbook(path, read_only=True, data_only=True)


def render_pdf_evidence(path: Path, page_no: int, bbox, text: str) -> bytes:
    """PNG of the page around the evidence, with the evidence boxed. The file is opened from
    bytes, so nothing can be written back to it."""
    import pymupdf

    with pymupdf.open(stream=path.read_bytes(), filetype="pdf") as doc:
        page = doc[page_no - 1]
        rects: List[Any] = []
        if bbox:
            rects.append(pymupdf.Rect(bbox))
        else:
            for line in [ln.strip() for ln in (text or "").splitlines() if ln.strip()][:1] or [""]:
                probe = " ".join(line.split()[:8])
                if probe:
                    rects.extend(page.search_for(probe)[:3])
        for r in rects:
            page.draw_rect(r + (-3, -3, 3, 3), color=(0.85, 0.1, 0.1), width=1.6)
        clip = None
        if rects:
            top = min(r.y0 for r in rects) - 140
            bottom = max(r.y1 for r in rects) + 140
            clip = pymupdf.Rect(0, max(0, top), page.rect.width, min(page.rect.height, bottom))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(RENDER_ZOOM, RENDER_ZOOM), clip=clip)
        return pix.tobytes("png")


def workbook_window(path: Path, sheet: str, cell: str) -> Dict[str, Any]:
    from openpyxl.utils import get_column_letter
    from openpyxl.utils.cell import column_index_from_string, coordinate_from_string

    col_letter, row = coordinate_from_string(cell)
    col = column_index_from_string(col_letter)
    ws = _workbook(str(path))[sheet]
    r1, r2 = max(1, row - CELL_WINDOW_ROWS), row + CELL_WINDOW_ROWS
    c1, c2 = max(1, col - CELL_WINDOW_COLS[0]), col + CELL_WINDOW_COLS[1]
    rows = []
    for r_idx, values in enumerate(
        ws.iter_rows(min_row=r1, max_row=r2, min_col=c1, max_col=c2, values_only=True), start=r1
    ):
        rows.append([r_idx, ["" if v is None else str(v)[:60] for v in values]])
    return {
        "kind": "xlsx",
        "sheet": sheet,
        "cell": cell,
        "columns": [get_column_letter(c) for c in range(c1, c2 + 1)],
        "focus": [row, col - c1],
        "rows": rows,
    }


class ReviewHandler(BaseHTTPRequestHandler):
    out_dir: Path
    package_dir: Optional[Path] = None

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _send_file(self, path: Path) -> None:
        if not path.is_file():
            self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain; charset=utf-8")
            return
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._send(HTTPStatus.OK, path.read_bytes(), ctype)

    def _reviews(self) -> Dict[str, Any]:
        path = self.out_dir / "review.json"
        return _safe_json(path) if path.exists() else {}

    def _api_run(self) -> None:
        findings_path = self.out_dir / "findings.json"
        manifest_path = self.out_dir / "run_manifest.json"
        report_path = self.out_dir / "report.md"
        missing = [p.name for p in (findings_path, manifest_path) if not p.exists()]
        if missing:
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {
                    "error": "missing output files",
                    "missing": missing,
                    "out_dir": str(self.out_dir),
                },
            )
            return
        payload = _safe_json(findings_path)
        payload["manifest"] = _safe_json(manifest_path)
        payload["report_markdown"] = (
            report_path.read_text(encoding="utf-8") if report_path.exists() else ""
        )
        payload["out_dir"] = str(self.out_dir)
        payload["reviews"] = self._reviews()
        payload["sources_available"] = self.package_dir is not None
        self._send_json(HTTPStatus.OK, payload)

    def _api_source(self, query: Dict[str, List[str]]) -> None:
        if self.package_dir is None:
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"error": "source preview needs the package folder: serve --package <folder>"},
            )
            return
        findings_path = self.out_dir / "findings.json"
        index = _evidence_index(str(findings_path), findings_path.stat().st_mtime)
        ev = index.get((query.get("id") or [""])[0])
        if ev is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "unknown evidence id"})
            return
        loc = ev["locator"]
        if loc["kind"] == "package":
            files = sorted(_package_files(str(self.package_dir)))
            self._send_json(HTTPStatus.OK, {"kind": "package", "files": files})
            return
        path = _package_files(str(self.package_dir)).get(loc["document"])
        if path is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"{loc['document']} not in package"})
            return
        if loc["kind"] == "pdf" and loc.get("page"):
            png = render_pdf_evidence(path, int(loc["page"]), loc.get("bbox"), ev.get("text", ""))
            self._send(HTTPStatus.OK, png, "image/png")
            return
        if loc["kind"] == "xlsx" and loc.get("sheet") and loc.get("cell"):
            self._send_json(HTTPStatus.OK, workbook_window(path, loc["sheet"], loc["cell"]))
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"no preview for {loc['kind']} evidence"})

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/api/run", "/api/source"):
            try:
                if path == "/api/run":
                    self._api_run()
                else:
                    self._api_source(parse_qs(parsed.query))
            except Exception as exc:  # pragma: no cover - defensive
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
            return

        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (STATIC_DIR / rel).resolve()
        if STATIC_DIR not in target.parents and target != STATIC_DIR:
            self._send(HTTPStatus.FORBIDDEN, b"forbidden", "text/plain; charset=utf-8")
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.exists() and rel not in ("index.html", "app.js", "styles.css"):
            target = (STATIC_DIR / "index.html").resolve()
        self._send_file(target)

    def do_POST(self) -> None:  # noqa: N802
        if urlparse(self.path).path != "/api/review":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "bad request body"})
            return
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            finding_id = str(body["finding_id"])
            status = str(body.get("status", "draft"))
            note = str(body.get("note", ""))[:MAX_NOTE]
        except (ValueError, KeyError, TypeError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "expected finding_id, status, note"})
            return
        if status not in REVIEW_STATUSES:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"status must be {REVIEW_STATUSES}"})
            return
        known = {f["id"] for f in _safe_json(self.out_dir / "findings.json").get("findings", [])}
        if finding_id not in known:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "unknown finding id"})
            return
        with _review_lock:
            reviews = self._reviews()
            reviews[finding_id] = {"status": status, "note": note}
            (self.out_dir / "review.json").write_text(
                json.dumps(reviews, indent=2, sort_keys=True), encoding="utf-8"
            )
        self._send_json(HTTPStatus.OK, {"finding_id": finding_id, **reviews[finding_id]})


def serve(
    out_dir: Path,
    host: str = "127.0.0.1",
    port: int = 8787,
    package_dir: Optional[Path] = None,
) -> ThreadingHTTPServer:
    attrs = {
        "out_dir": Path(out_dir).resolve(),
        "package_dir": Path(package_dir).resolve() if package_dir else None,
    }
    handler = type("Handler", (ReviewHandler,), attrs)
    return ThreadingHTTPServer((host, port), handler)

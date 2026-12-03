"""Small stdlib HTTP server for the local review UI.

Serves the static frontend and exposes read-only JSON endpoints over an output directory
produced by ``nhai-review run``. No network calls are made beyond the local browser.
"""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _safe_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class ReviewHandler(BaseHTTPRequestHandler):
    out_dir: Path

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
        self._send_json(HTTPStatus.OK, payload)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/run":
            try:
                self._api_run()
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


def serve(out_dir: Path, host: str = "127.0.0.1", port: int = 8787) -> ThreadingHTTPServer:
    handler = type("Handler", (ReviewHandler,), {"out_dir": Path(out_dir).resolve()})
    server = ThreadingHTTPServer((host, port), handler)
    return server

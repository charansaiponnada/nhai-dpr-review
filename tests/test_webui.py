import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from nhai_review.webui.server import serve


def _write_out(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "notice": "Machine-generated observations, pending officer review.",
        "findings": [
            {
                "id": "fi-1",
                "rule_id": "SCH-02",
                "verdict": "FAIL",
                "severity": "minor",
                "title": "Length mismatch",
                "detail": "To minus From differs.",
                "suggested_action": "Fix it.",
                "evidence": [{"evidence_id": "ev-1", "role": "from"}],
                "status": "draft",
                "explained_by": "rule",
                "machine_generated": True,
            }
        ],
        "evidence": [
            {
                "id": "ev-1",
                "locator": {
                    "kind": "pdf",
                    "document": "demo.pdf",
                    "page": 1,
                    "bbox": [0, 0, 10, 10],
                    "sheet": None,
                    "cell": None,
                    "slide": None,
                    "section_path": None,
                },
                "text": "10+000",
                "method": "pdf-native-table",
                "confidence": 1.0,
            }
        ],
        "rule_summaries": [
            {
                "rule_id": "SCH-02",
                "title": "Length equals To minus From",
                "checked": 1,
                "passed": 0,
                "failed": 1,
                "alerts": 0,
                "manual_checks": 0,
                "not_applicable": 0,
            }
        ],
    }
    (out / "findings.json").write_text(json.dumps(payload), encoding="utf-8")
    (out / "run_manifest.json").write_text(
        json.dumps(
            {
                "package": "demo",
                "generated_at": "2026-01-01T00:00:00+00:00",
                "files": [],
                "rules": [],
                "extraction": {},
                "skipped_files": [],
            }
        ),
        encoding="utf-8",
    )
    (out / "report.md").write_text("# report", encoding="utf-8")


def test_serve_api_and_static(tmp_path):
    out = tmp_path / "out"
    _write_out(out)
    server = serve(out, host="127.0.0.1", port=0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/run", timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        assert data["manifest"]["package"] == "demo"
        assert data["findings"][0]["rule_id"] == "SCH-02"
        assert data["report_markdown"] == "# report"

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
        assert "DPR Review Assistant" in html
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/app.js", timeout=5) as resp:
            js = resp.read().decode("utf-8")
        assert "fetch('/api/run'" in js
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_source_preview_and_review(tmp_path):
    import pymupdf

    out = tmp_path / "out"
    _write_out(out)
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "10+000")
    doc.save(str(pkg / "demo.pdf"))
    doc.close()

    server = serve(out, host="127.0.0.1", port=0, package_dir=pkg)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"{base}/api/source?id=ev-1", timeout=10) as resp:
            assert resp.headers["Content-Type"] == "image/png"
            assert resp.read()[:4] == b"\x89PNG"
        with urllib.request.urlopen(f"{base}/api/doc?name=demo.pdf", timeout=10) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
        assert doc["kind"] == "pdf" and len(doc["pages"]) == 1
        assert doc["marks"] == [{"evidence_id": "ev-1", "page": 1, "bbox": [0, 0, 10, 10]}]
        with urllib.request.urlopen(f"{base}/api/page?name=demo.pdf&page=1", timeout=10) as resp:
            assert resp.read()[:4] == b"\x89PNG"
        with urllib.request.urlopen(f"{base}/api/files", timeout=5) as resp:
            assert json.loads(resp.read().decode("utf-8"))["files"] == ["demo.pdf"]

        def post(body: dict) -> int:
            req = urllib.request.Request(
                f"{base}/api/review",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=5) as resp:
                    return resp.status
            except urllib.error.HTTPError as err:
                return err.code

        assert post({"finding_id": "fi-1", "status": "accepted", "note": "ok"}) == 200
        assert post({"finding_id": "fi-1", "status": "bogus"}) == 400
        assert post({"finding_id": "fi-404", "status": "accepted"}) == 404
        saved = json.loads((out / "review.json").read_text(encoding="utf-8"))
        assert saved == {"fi-1": {"note": "ok", "status": "accepted"}}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

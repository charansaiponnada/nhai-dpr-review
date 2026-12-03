import json
import threading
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

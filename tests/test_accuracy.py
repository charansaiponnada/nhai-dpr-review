import csv
import json

import pytest

from nhai_review.accuracy import sample, score


def _findings(tmp_path):
    ev = [
        {
            "id": "ev-1",
            "locator": {"document": "doc.pdf", "page": 3, "sheet": None, "cell": None},
            "text": "1+000",
        }
    ]
    findings = [
        {
            "id": f"fi-{i:03d}",
            "rule_id": "R-A" if i < 25 else "R-B",
            "verdict": "FAIL",
            "severity": "minor",
            "title": f"t{i}",
            "detail": "",
            "evidence": [{"evidence_id": "ev-1", "role": "x"}],
        }
        for i in range(30)
    ]
    p = tmp_path / "findings.json"
    p.write_text(json.dumps({"findings": findings, "evidence": ev}), encoding="utf-8")
    return p


def test_sample_is_stratified_and_deterministic(tmp_path):
    fj = _findings(tmp_path)
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    assert sample(fj, a, per_stratum=4) == 8  # 4 of 25 from R-A, 4 of 5 from R-B
    sample(fj, b, per_stratum=4)
    assert a.read_text() == b.read_text()
    rows = list(csv.DictReader(a.open()))
    assert rows[0]["evidence"] == "doc.pdf p3: '1+000'"


def test_score_precision_and_bad_label(tmp_path):
    fj = _findings(tmp_path)
    c = tmp_path / "s.csv"
    sample(fj, c, per_stratum=4)
    rows = list(csv.DictReader(c.open()))
    for row, label in zip(rows, ["tp", "tp", "tp", "fp", "unclear", "", "tp", "fp"], strict=True):
        row["label"] = label
    with c.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    s = score(c)
    assert s["R-A"]["precision"] == 0.75
    assert (s["R-B"]["unclear"], s["R-B"]["unlabelled"], s["R-B"]["precision"]) == (1, 1, 0.5)

    rows[0]["label"] = "yes"
    with c.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(ValueError):
        score(c)

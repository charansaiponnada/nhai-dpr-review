"""Precision assessment: draw a deterministic sample of findings, label it, score it.

`sample` writes a CSV with one row per sampled finding and its evidence locators. A reviewer
fills the `label` column with `tp` (finding is real), `fp` (finding is wrong) or `unclear`
after checking the source page or cell. `score` reads the labelled CSV back and reports
precision per rule. The CSV holds project text, so it belongs in the git-ignored `out/`.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

FIELDS = [
    "finding_id",
    "rule_id",
    "verdict",
    "severity",
    "title",
    "detail",
    "evidence",
    "label",
    "note",
]
LABELS = ("tp", "fp", "unclear")


def _locator(ev: dict) -> str:
    loc = ev["locator"]
    where = loc["document"]
    if loc.get("page") is not None:
        where += f" p{loc['page']}"
    if loc.get("sheet"):
        where += f" {loc['sheet']}!{loc.get('cell') or ''}"
    return f"{where}: {ev.get('text', '')!r}"


def sample(findings_path: Path, csv_path: Path, per_stratum: int = 10) -> int:
    """Write up to `per_stratum` findings per (rule, verdict), evenly spaced by id order."""
    data = json.loads(findings_path.read_text(encoding="utf-8"))
    evidence = {e["id"]: e for e in data["evidence"]}
    strata: Dict[tuple, List[dict]] = defaultdict(list)
    for f in data["findings"]:
        strata[(f["rule_id"], f["verdict"])].append(f)
    rows = []
    for key in sorted(strata):
        group = sorted(strata[key], key=lambda f: f["id"])
        step = max(1, len(group) // per_stratum)
        for f in group[::step][:per_stratum]:
            rows.append(
                {
                    "finding_id": f["id"],
                    "rule_id": f["rule_id"],
                    "verdict": f["verdict"],
                    "severity": f.get("severity") or "",
                    "title": f["title"],
                    "detail": f.get("detail") or "",
                    "evidence": " | ".join(
                        _locator(evidence[r["evidence_id"]]) for r in f["evidence"]
                    ),
                    "label": "",
                    "note": "",
                }
            )
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def score(csv_path: Path) -> Dict[str, Dict[str, float]]:
    """Per rule: counts of tp/fp/unclear/unlabelled and precision over tp+fp."""
    out: Dict[str, Dict[str, float]] = {}
    with csv_path.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            label = row["label"].strip().lower()
            if label and label not in LABELS:
                raise ValueError(f"{row['finding_id']}: label {label!r} not in {LABELS}")
            s = out.setdefault(row["rule_id"], {k: 0 for k in (*LABELS, "unlabelled")})
            s[label or "unlabelled"] += 1
    for s in out.values():
        judged = s["tp"] + s["fp"]
        s["precision"] = s["tp"] / judged if judged else float("nan")
    return dict(sorted(out.items()))

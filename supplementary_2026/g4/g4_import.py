#!/usr/bin/env python3
"""G4 review import and kappa computation.

Not run yet. Reads the two filled review workbooks (two reviewers, one file each,
same layout as exported), validates every review_id carries an A/B/C label,
maps review_id -> task_id through review_key.json, computes three-class Cohen's
kappa and selects, in original candidate-pool order, the first 100 tasks both
reviewers labelled A.

Usage:
  python g4_import.py --reviewer1 path/to/reviewer1/filled.xlsx ... \
                      --reviewer2 path/to/reviewer2/filled.xlsx ...

Reviewer input may be a single xlsx or a directory containing the batch files
(review_batch_*.xlsx). Usage is decided by the flag's path type.

Output: supplementary_2026/g4/g4_report.json
  kappa < 0.60          -> status "fail",         final list omitted, exit code 2.
  both-A tasks < 100    -> status "insufficient", final list omitted, exit code 2,
                           with the actual both-A count recorded.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

REPO = Path(__file__).resolve().parents[2]
DEFAULT_KEY = REPO / "supplementary_2026" / "g4" / "review_key.json"
DEFAULT_INPUT = REPO / "supplementary_2026" / "t2" / "candidates_T2.json"
DEFAULT_OUT = REPO / "supplementary_2026" / "g4" / "g4_report.json"
LABELS = ("A", "B", "C")
KAPPA_MIN = 0.60
SELECT_N = 100

ROUND_PATHS = {
    "main": {"key": DEFAULT_KEY, "out": DEFAULT_OUT},
    "round1": {"key": REPO / "supplementary_2026" / "g4" / "round1" / "review_key_round1.json",
               "out": REPO / "supplementary_2026" / "g4" / "round1" / "g4_report_round1.json"},
    "round2": {"key": REPO / "supplementary_2026" / "g4" / "round2" / "review_key_round2.json",
               "out": REPO / "supplementary_2026" / "g4" / "round2" / "g4_report_round2.json"},
}

COL_REVIEW_ID = 1
COL_LABEL = 5


def _workbooks(path: Path, suffix: str | None = None) -> list[Path]:
    if path.is_dir():
        pattern = f"*{suffix}.xlsx" if suffix else "review_*batch*.xlsx"
        files = sorted(path.glob(pattern))
        if not files:
            raise SystemExit(f"no {pattern} under {path}")
        return files
    if not path.exists():
        raise SystemExit(f"not found: {path}")
    return [path]


def read_reviewer(paths: list[Path], who: str) -> dict[str, str]:
    labels: dict[str, str] = {}
    for p in paths:
        wb = load_workbook(p, data_only=True)
        if "items" not in wb.sheetnames:
            raise SystemExit(f"{p}: missing 'items' sheet")
        ws = wb["items"]
        for row in ws.iter_rows(min_row=2, values_only=True):
            rid = row[COL_REVIEW_ID - 1]
            if rid is None:
                continue
            rid = str(rid).strip()
            raw = row[COL_LABEL - 1] if len(row) >= COL_LABEL else None
            label = None if raw is None else str(raw).strip().upper()
            if label not in LABELS:
                raise SystemExit(
                    f"{who}/{p.name}: review_id {rid} has label {raw!r}, expected A/B/C"
                )
            if rid in labels:
                raise SystemExit(f"{who}: duplicate review_id {rid} (multiple files?)")
            labels[rid] = label
    return labels


def cohen_kappa(a: list[str], b: list[str]) -> dict:
    n = len(a)
    if n != len(b) or n == 0:
        raise SystemExit("reviewers must cover the same non-empty id set")
    observed = sum(1 for x, y in zip(a, b) if x == y) / n
    counts_a = {l: sum(1 for x in a if x == l) for l in LABELS}
    counts_b = {l: sum(1 for x in b if x == l) for l in LABELS}
    expected = sum((counts_a[l] / n) * (counts_b[l] / n) for l in LABELS)
    if expected >= 1.0:
        raise SystemExit("degenerate: expected agreement == 1 (single label by both?)")
    kappa = (observed - expected) / (1 - expected)
    return {
        "kappa": round(kappa, 6),
        "observed_agreement": round(observed, 6),
        "expected_agreement": round(expected, 6),
        "n_items": n,
        "counts_reviewer1": counts_a,
        "counts_reviewer2": counts_b,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reviewer1", type=Path, required=True)
    ap.add_argument("--reviewer2", type=Path, required=True)
    ap.add_argument("--round", choices=["main", "round1", "round2"], default="main",
                    help="selects the default key/out paths; see ROUND_PATHS")
    ap.add_argument("--suffix1", default=None,
                    help="file-name suffix used to pick reviewer 1's workbooks in a shared directory")
    ap.add_argument("--suffix2", default=None,
                    help="file-name suffix used to pick reviewer 2's workbooks in a shared directory")
    ap.add_argument("--key", type=Path, default=None)
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    round_cfg = ROUND_PATHS[args.round]
    if args.key is None:
        args.key = round_cfg["key"]
    if args.out is None:
        args.out = round_cfg["out"]

    key = json.loads(args.key.read_text(encoding="utf-8"))
    pool = json.loads(args.input.read_text(encoding="utf-8"))
    pool_clean = [r for r in pool if r.get("condition") == "clean"]
    pool_order = [r["task_id"] for r in pool_clean]

    r1 = read_reviewer(_workbooks(args.reviewer1, args.suffix1), "reviewer1")
    r2 = read_reviewer(_workbooks(args.reviewer2, args.suffix2), "reviewer2")

    if set(r1) != set(r2):
        only1 = sorted(set(r1) - set(r2))[:10]
        only2 = sorted(set(r2) - set(r1))[:10]
        raise SystemExit(f"reviewers cover different ids; only1={only1} only2={only2}")
    if set(r1) != set(key):
        missing = sorted(set(key) - set(r1))[:10]
        extra = sorted(set(r1) - set(key))[:10]
        raise SystemExit(f"labels do not match review_key; missing={missing} extra={extra}")

    ids = sorted(r1)
    stats = cohen_kappa([r1[i] for i in ids], [r2[i] for i in ids])

    disagreements = [
        {
            "review_id": i,
            "task_id": key[i]["task_id"],
            "batch": key[i]["batch"],
            "reviewer1": r1[i],
            "reviewer2": r2[i],
        }
        for i in ids
        if r1[i] != r2[i]
    ]

    both_a = {key[i]["task_id"] for i in ids if r1[i] == "A" and r2[i] == "A"}
    selected = [t for t in pool_order if t in both_a]

    report = {
        "schema": "g4_report/v1",
        "round": args.round,
        "input": {
            "candidates_T2": str(args.input.relative_to(REPO)).replace("\\", "/"),
            "review_key": str(args.key.relative_to(REPO)).replace("\\", "/"),
        },
        "kappa": stats["kappa"],
        "observed_agreement": stats["observed_agreement"],
        "expected_agreement": stats["expected_agreement"],
        "n_items": stats["n_items"],
        "counts_reviewer1": stats["counts_reviewer1"],
        "counts_reviewer2": stats["counts_reviewer2"],
        "kappa_threshold": KAPPA_MIN,
        "disagreements": disagreements,
        "n_both_a": len(both_a),
    }

    if stats["kappa"] < KAPPA_MIN:
        report["status"] = "fail"
        report["note"] = (
            f"kappa {stats['kappa']} < {KAPPA_MIN}: annotator agreement too low, "
            "final 100-task list not produced; stop and revise rules with reviewers."
        )
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        print(f"FAIL: kappa={stats['kappa']} < {KAPPA_MIN}; report written, no list")
        return 2

    if len(selected) < SELECT_N:
        report["status"] = "insufficient"
        report["n_available_both_a"] = len(selected)
        report["note"] = (
            f"only {len(selected)} tasks labelled A by both reviewers; need {SELECT_N}. "
            "kappa itself is reported above and is not the blocking condition here."
        )
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        print(f"INSUFFICIENT: only {len(selected)} both-A tasks available, need {SELECT_N}")
        return 2

    report["status"] = "pass"
    report["selected_task_ids"] = selected[:SELECT_N]
    report["n_selected"] = SELECT_N
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    print(f"PASS: kappa={stats['kappa']}, selected {SELECT_N} tasks")
    return 0


if __name__ == "__main__":
    sys.exit(main())

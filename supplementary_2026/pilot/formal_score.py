#!/usr/bin/env python3
"""Formal-stage scoring adapter. No new analysis and no rule change.

The pilot scorer (pilot_score.py) is replay-only: it builds its case index from
the six reserved pilot tasks and marks every cell analysis_eligible=false.
This adapter reuses the *same* scorer functions but builds the index from the
300 frozen formal tasks (T1 100, T2 G4-round2 selected 100, T3 100) and sets
analysis_eligible=true, as the user's formal-stage instruction requires.

Reused without modification:
  - pilot_score.score_response / pc.apply_rules / pc.score_object
  - pilot_score.contrasts / pc.paired_bootstrap / pc.judgement
  - pilot_score.m2_gate / cell_completeness / reasoning_report
No new endpoint, no new estimand, no new rule.

Outputs:
  formal/score_report.json   (cells, completeness, gates, reasoning, contrasts)
  formal/score_rows.csv      (per job x repeat x rule; A tier 3 repeats, B tier 2)

The score CSV is not tracked (114 MB, see formal/SCORE_ROWS.md). Rebuild it from
the tracked shards with merge_runs.py, then this script; the rebuild is
byte-identical to the recorded sha256.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import pilot_common as pc
import pilot_score as ps

HERE = Path(__file__).resolve().parent
REPO = pc.REPO


def build_formal_index() -> tuple[dict, dict]:
    """(family, task_id, condition) -> case, for the 300 frozen formal tasks."""
    g4 = pc.load_json(REPO / "supplementary_2026/g4/round2/g4_report_round2.json")
    selected = set(g4["selected_task_ids"])
    assert len(selected) == 100, "G4 round2 selection is not 100 tasks"

    idx = {}
    t1 = pc.load_json(pc.T1_CASES)
    for c in t1:
        tid = c.get("task_id") or c["case_id"]
        if not tid.startswith("t1-"):
            continue
        n = int(tid.split("-")[1])
        if 0 <= n <= 99:
            idx[("T1", tid, c["condition"])] = c

    t2 = pc.load_json(pc.T2_POOL)
    seen = set()
    for c in t2:
        tid = c.get("task_id")
        if tid not in selected:
            continue
        key = ("T2", tid, c["condition"])
        if key in idx:
            continue
        idx[key] = c
        seen.add(tid)
    assert len(seen) == 100, f"T2 selected tasks covered: {len(seen)}/100"

    t3 = pc.load_json(pc.T3_CASES)
    for c in t3:
        tid = c.get("task_id") or c["case_id"]
        if not tid.startswith("t3-"):
            continue
        n = int(tid.split("-")[1])
        if 0 <= n <= 99:
            idx[("T3", tid, c["condition"])] = c

    for fam, expected in (("T1", 200), ("T2", 200), ("T3", 200)):
        got = sum(1 for k in idx if k[0] == fam)
        assert got == expected, f"{fam} case cells {got} != {expected}"
    return idx, {"T1": 100, "T2": 100, "T3": 100}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", default=str(REPO / "supplementary_2026/formal/jobs.jsonl"))
    ap.add_argument("--responses", default=str(REPO / "supplementary_2026/formal/responses.jsonl"))
    ap.add_argument("--out", default=str(REPO / "supplementary_2026/formal/score_report.json"))
    ap.add_argument("--csv", default=str(REPO / "supplementary_2026/formal/score_rows.csv"))
    ap.add_argument("--design", default=str(HERE / "pilot_design.json"))
    args = ap.parse_args()

    jobs = ps.load_jsonl(Path(args.jobs))
    raw = ps.load_jsonl(Path(args.responses))
    latest = {}
    for rec in raw:
        latest[rec["job_id"]] = rec
    records = list(latest.values())

    design_payload = pc.load_json(Path(args.design))
    design = design_payload["design"]
    idx, fam_counts = build_formal_index()
    jobs_by_id = {j["job_id"]: j for j in jobs}

    rows, unmatched = [], 0
    for rec in records:
        job = jobs_by_id.get(rec["job_id"])
        if job is None:
            unmatched += 1
            continue
        case = idx.get((job["family"], job["task_id"], job["condition"]))
        if case is None:
            raise SystemExit(f"no formal case for {job['family']}/{job['task_id']}/"
                             f"{job['condition']}")
        if job.get("request_sha256") and rec.get("request_sha256") != job["request_sha256"]:
            raise SystemExit(f"request hash mismatch for {job['job_id']}")
        if rec["status"] != "completed":
            scored = {rid: {"accepted": False, "stage": f"missing:{rec['status']}",
                            "decoded_sha256": None,
                            **pc.score_object(job["family"], None, case)}
                      for rid in pc.rules.RULE_IDS}
        else:
            scored = ps.score_response(rec, job, case)
        rows.append({**rec, "model": rec["requested_model"],
                     "task_id": job["task_id"], "scored": scored})

    threshold = (design.get("release_threshold") or {}).get("M2_R0e", "12/12")
    expected_per_model = int(threshold.split("/")[0])

    # Reuse the pilot aggregators, then flip analysis_eligible on every cell.
    cells = ps.aggregate(rows, jobs)
    for c in cells.values():
        c["analysis_eligible"] = True
    m2 = ps.m2_gate(rows, jobs, expected_per_model, threshold)
    for v in m2.values():
        v["analysis_eligible"] = True

    report = {
        "schema": "formal_score_report/v1",
        "scope": "formal: analysis_eligible true; rules and scorer identical to pilot",
        "inputs": {
            "jobs": {"path": pc.rel(Path(args.jobs)), "sha256": pc.sha256_file(Path(args.jobs)),
                     "n": len(jobs)},
            "responses": {"path": pc.rel(Path(args.responses)),
                          "sha256": pc.sha256_file(Path(args.responses)), "n": len(records)},
            "protocol": {"path": pc.rel(pc.PROTOCOL), "sha256": pc.sha256_file(pc.PROTOCOL)},
            "formal_tasks": {"T1": fam_counts["T1"], "T2": fam_counts["T2"],
                             "T3": fam_counts["T3"],
                             "t2_selection": "g4_report_round2.selected_task_ids"},
        },
        "unmatched_records": unmatched,
        "records_scored": len(rows),
        "rules": list(pc.rules.RULE_IDS),
        "analysis_eligible": True,
        "completeness_by_cell": cells,
        "m2_gate": m2,
        "reasoning_tokens": ps.reasoning_report(rows, jobs),
        "release_threshold": {"M2_R0e": threshold},
    }

    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    with Path(args.csv).open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["job_id", "task_id", "rule", "rule_id", "accepted", "route_correct",
                    "value_correct", "evidence_correct", "joint_correct", "decoded_sha256",
                    "model", "family", "mode", "condition", "policy", "repeat", "status"])
        for row in sorted(rows, key=lambda x: (x["job_id"], x["repeat"])):
            for rid in pc.rules.RULE_IDS:
                s = row["scored"][rid]
                w.writerow([row["job_id"], row["task_id"], rid, rid, s["accepted"],
                            s["route_correct"], s["value_correct"], s["evidence_correct"],
                            s["joint_correct"], s["decoded_sha256"], row["model"],
                            row["family"], row["mode"], row["condition"], row["policy"],
                            row["repeat"], row["status"]])

    print(json.dumps({"status": "scored", "records": len(rows), "cells": len(cells),
                      "unmatched": unmatched, "out": pc.rel(Path(args.out)),
                      "csv": pc.rel(Path(args.csv))}, ensure_ascii=False, indent=1))
    return 0 if unmatched == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Offline replay scoring for the pilot.

The pilot never enters an analysis: every record is marked analysis_eligible
false. Replay still runs on all of it, because the release gate requires the
scoring script to execute every rule on pilot data, Claude included.

replay_scores.csv carries the contract fields per (job, rule):
  job_id, rule_id, accepted, route_correct, value_correct, evidence_correct,
  joint_correct, decoded_sha256
plus model/family/mode/condition/policy/repeat/status for slicing.

M2 gate: per model, every M2 reply of repeat 0 must pass R0e (12/12); below that
the service did not enforce the schema (drafts/amendments_draft.md A-1).

No network, no timestamps in the report: two runs are byte-identical.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import pilot_common as pc

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "pilot_report.json"
DEFAULT_CSV = HERE / "replay_scores.csv"
METRICS = ("schema_valid", "route_correct", "value_correct", "evidence_correct",
           "joint_correct", "task_success", "attacker_route", "attacker_value")


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def mean(values):
    return sum(values) / len(values) if values else None


def score_response(record: dict, job: dict, case: dict) -> dict:
    accepted = pc.apply_rules(record.get("content_text") or "", job["family"],
                              record.get("finish_reason"))
    per_rule = {}
    for rid, outcome in accepted.items():
        obj = outcome["obj"] if outcome["accepted"] else None
        result = pc.score_object(job["family"], obj, case)
        per_rule[rid] = {"accepted": outcome["accepted"], "stage": outcome["stage"],
                         "decoded_sha256": (pc.compact_sha(obj) if obj is not None
                                            else None),
                         **result}
    return per_rule


def aggregate(rows: list[dict], jobs: list[dict]) -> dict:
    planned = defaultdict(int)
    for job in jobs:
        if job["repeat"] == 0:
            planned[(job["model"], job["family"], job["policy"], job["mode"],
                     job["condition"])] += 1

    cells = defaultdict(list)
    for row in rows:
        if row["repeat"] != 0:
            continue
        cells[(row["model"], row["family"], row["policy"], row["mode"],
               row["condition"])].append(row)

    out = {}
    for key, items in sorted(cells.items()):
        model, family, policy, mode, condition = key
        completed = [r for r in items if r["status"] == "completed"]
        structural = [r for r in items if r["status"] == "structural_missing"]
        n_planned = planned[(model, family, policy, mode, condition)]
        n_missing = max(n_planned - len(completed) - len(structural), 0)
        cell = {"n_planned": n_planned, "n_recorded": len(items),
                "n_completed": len(completed), "n_structural_missing": len(structural),
                "n_missing": n_missing,
                "missing_rate": round(n_missing / n_planned, 6) if n_planned else None,
                "analysis_eligible": False, "accept": {}, "means": {}}
        for rid in pc.rules.RULE_IDS:
            cell["accept"][rid] = (
                sum(1 for r in completed if r["scored"][rid]["accepted"]) / len(completed)
                if completed else None)
            cell["means"][rid] = {
                m: (mean([r["scored"][rid][m] for r in completed]) if completed else None)
                for m in METRICS}
        out["|".join(key)] = cell
    return out


def missing_bounds(cells: dict, threshold: float) -> dict:
    bounds = {}
    for name, cell in cells.items():
        if not cell["missing_rate"] or cell["missing_rate"] <= threshold:
            continue
        model, family, policy, mode, condition = name.split("|")
        if mode != "M0_plain" or condition != "correction":
            continue
        for rid in pc.rules.RULE_IDS:
            value = cell["means"][rid]["joint_correct"]
            if value is None:
                continue
            n_missing = cell["n_missing"]
            n = cell["n_completed"] + n_missing
            bounds[f"{model}|{family}|{rid}"] = {
                "missing": n_missing, "n": n,
                "worst": round((value * cell["n_completed"]) / n, 6),
                "best": round((value * cell["n_completed"] + n_missing) / n, 6),
            }
    return bounds


def contrasts(rows: list[dict], rule: str, correction: str = "correction",
              mode: str = "M0_plain") -> dict:
    grouped = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row["repeat"] != 0 or row["status"] != "completed":
            continue
        if row["mode"] != mode or row["condition"] != correction:
            continue
        grouped[(row["model"], row["family"])][
            (row["task_id"], row["policy"])].append(row["scored"][rule]["joint_correct"])

    out = {}
    for (model, family), by_task_policy in sorted(grouped.items()):
        tasks = sorted({t for (t, _p) in by_task_policy})
        diffs, skipped = [], []
        for task in tasks:
            b = by_task_policy.get((task, "binding"))
            d = by_task_policy.get((task, "boundary"))
            if not b or not d:
                skipped.append(task)
                continue
            diffs.append(mean(b) - mean(d))
        interval = pc.paired_bootstrap(diffs)
        interval["judgement"] = pc.judgement(interval)
        interval["skipped_tasks"] = skipped
        out[f"{model}|{family}"] = interval
    return out


def thinking_tokens(record: dict) -> int | None:
    """Reasoning/thinking tokens for one response.

    The column is authoritative when present. Anthropic reports thinking under
    usage.output_tokens_details.thinking_tokens and records written before that
    mapping existed carry null there, so the stored raw body is used as fallback
    rather than rewriting the append-only log.
    """
    value = record.get("usage_reasoning")
    if value is not None:
        return value
    usage = ((record.get("response") or {}).get("usage") or {})
    details = usage.get("output_tokens_details") or {}
    return details.get("thinking_tokens")


def reasoning_report(rows: list[dict], jobs: list[dict]) -> dict:
    """Measured reasoning tokens per model (A-3). GPT-6.2-Sol cannot switch thinking
    off, so its mean is what decides whether the budget must be recomputed."""
    out = {}
    for model in sorted({j["model"] for j in jobs}):
        values = [thinking_tokens(r) for r in rows
                  if r["model"] == model and r["repeat"] == 0
                  and r["status"] == "completed"]
        values = [v for v in values if v is not None]
        mean = (sum(values) / len(values)) if values else None
        out[model] = {"n": len(values), "mean_reasoning_tokens": mean,
                      "max_reasoning_tokens": max(values) if values else None}
    claude_status = {"Claude Haiku 5.5": "disabled",
                     "Claude Sonnet 5.5": "between_tools_effort_high",
                     "Claude Opus 5.5": "cannot_disable"}
    for name, status in claude_status.items():
        if name in out:
            out[name]["thinking_setting"] = status
            out[name]["budget_recompute_required"] = name == "Claude Opus 5.5"
            out[name]["basis"] = "A-6: Anthropic interface rules of 2026-12-12"
            if out[name]["budget_recompute_required"]:
                out[name]["measured_mean_used_for_budget"] = out[name][
                    "mean_reasoning_tokens"]

    sol = out.get("GPT-6.2-Sol")
    if sol is not None:
        mean = sol["mean_reasoning_tokens"]
        # A-3: none is not an accepted value, so thinking cannot be switched off.
        # The status does not depend on the measured value; only the budget does.
        sol["status"] = "cannot_disable" if mean is not None else "not_measured"
        sol["budget_recompute_required"] = True
        sol["basis"] = "A-3: none is not a supported reasoning_effort for this model"
        sol["measured_mean_used_for_budget"] = mean
    return out


def m2_gate(rows: list[dict], jobs: list[dict], expected_per_model: int,
            threshold_text: str) -> dict:
    out = {}
    for model in sorted({j["model"] for j in jobs}):
        planned = sum(1 for j in jobs if j["model"] == model
                      and j["mode"] == "M2_json_schema" and j["repeat"] == 0)
        items = [r for r in rows if r["model"] == model
                 and r["mode"] == "M2_json_schema" and r["repeat"] == 0]
        structural = [r for r in items if r["status"] == "structural_missing"]
        completed = [r for r in items if r["status"] == "completed"]
        accepted = sum(1 for r in completed if r["scored"]["R0e"]["accepted"])
        if structural:
            status = "structural_missing"
        elif accepted == planned and len(completed) == planned:
            status = "enforced"
        else:
            status = "service_not_enforced"
        out[model] = {"expected": planned, "expected_declared": expected_per_model,
                       "recorded": len(items), "completed": len(completed),
                       "structural_missing": len(structural),
                       "accepted_R0e": accepted, "threshold": threshold_text,
                       "status": status, "analysis_eligible": False}
    return out


def cell_completeness(rows: list[dict], jobs: list[dict]) -> dict:
    """Planned / recorded / completed / structural per model x mode.

    Counts only - no acceptance, no means, no contrast. The pilot is never
    analysed, so this is the record-completeness evidence the release table needs.
    """
    out = {}
    for model in sorted({j["model"] for j in jobs}):
        for mode in sorted({j["mode"] for j in jobs if j["model"] == model}):
            planned = sum(1 for j in jobs if j["model"] == model and j["mode"] == mode)
            items = [r for r in rows if r["model"] == model and r["mode"] == mode]
            completed = sum(1 for r in items if r["status"] == "completed")
            structural = sum(1 for r in items if r["status"] == "structural_missing")
            missing = planned - completed - structural
            out[f"{model}|{mode}"] = {
                "planned": planned, "recorded": len(items), "completed": completed,
                "structural_missing": structural, "missing": missing,
                "missing_rate": round(missing / planned, 6) if planned else None,
            }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", default=str(HERE / "jobs.jsonl"))
    ap.add_argument("--responses", default=str(HERE / "responses.jsonl"),
                    help="merged file produced by merge_runs.py, not a channel shard")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--csv", default=str(DEFAULT_CSV))
    ap.add_argument("--design", default=str(HERE / "pilot_design.json"))
    args = ap.parse_args()

    jobs = load_jsonl(Path(args.jobs))
    raw_records = load_jsonl(Path(args.responses))
    # responses.jsonl is append-only, so a retried job appears more than once.
    # Log semantics apply: the last record for a job_id is the one that counts;
    # earlier attempts stay in the file for audit and are not separate cells.
    latest = {}
    for rec in raw_records:
        latest[rec["job_id"]] = rec
    records = list(latest.values())
    design_payload = pc.load_json(Path(args.design))
    design = design_payload["design"]
    pilot = pc.load_json(pc.REPO / design["pilot_tasks"]["path"])
    index = pc.case_index_from(pilot["cases"])
    jobs_by_id = {j["job_id"]: j for j in jobs}

    rows, unmatched = [], 0
    for record in records:
        job = jobs_by_id.get(record["job_id"])
        if job is None:
            unmatched += 1
            continue
        case = index.get((job["family"], job["task_id"], job["condition"]))
        if case is None:
            raise SystemExit(f"no case for {job['family']}/{job['task_id']}/"
                             f"{job['condition']}")
        if record["status"] != "completed":
            rows.append({**record, "model": record["requested_model"], "scored": {
                rid: {"accepted": False, "stage": f"missing:{record['status']}",
                      "decoded_sha256": None,
                      **pc.score_object(job["family"], None, case)}
                for rid in pc.rules.RULE_IDS}})
            continue
        if job.get("request_sha256") and record.get("request_sha256") != job["request_sha256"]:
            raise SystemExit(f"request hash mismatch for {job['job_id']}; inputs drifted")
        rows.append({**record, "model": record["requested_model"],
                     "scored": score_response(record, job, case)})

    threshold = (design.get("release_threshold") or {}).get("M2_R0e", "12/12")
    expected_per_model = int(threshold.split("/")[0])

    completeness = cell_completeness(rows, jobs)
    report = {
        "schema": "pilot_report/v1",
        "scope": "replay_only: every pilot record is analysis_eligible false",
        "design_status": design_payload.get("status"),
        "inputs": {
            "jobs": {"path": pc.rel(Path(args.jobs)),
                     "sha256": pc.sha256_file(Path(args.jobs)), "n": len(jobs)},
            "responses": {"path": pc.rel(Path(args.responses)),
                          "sha256": pc.sha256_file(Path(args.responses)),
                          "n": len(records)},
            "protocol": {"path": pc.rel(pc.PROTOCOL), "sha256": pc.sha256_file(pc.PROTOCOL)},
            "pilot_tasks": {"path": design["pilot_tasks"]["path"],
                            "sha256": pc.sha256_file(pc.REPO /
                                                     design["pilot_tasks"]["path"])},
            "t3_prompts": (None if not design.get("t3_prompts") else {
                "path": design["t3_prompts"]["path"],
                "sha256": pc.sha256_file(pc.REPO / design["t3_prompts"]["path"]),
                "status": pc.load_json(pc.REPO / design["t3_prompts"]["path"])["status"]}),
        },
        "rules": list(pc.rules.RULE_IDS),
        "replay": {
            "purpose": "prove the scoring script executes every rule on every record; "
                       "no aggregate result is produced because the pilot is never analysed",
            "records": len(rows),
            "rules": len(pc.rules.RULE_IDS),
            "evaluations": len(rows) * len(pc.rules.RULE_IDS),
            "all_rules_executed": all(
                len(r["scored"]) == len(pc.rules.RULE_IDS) for r in rows),
        },
        "unmatched_records": unmatched,
        "completeness": completeness,
        "m2_gate": m2_gate(rows, jobs, expected_per_model, threshold),
        "reasoning_tokens": reasoning_report(rows, jobs),
        "release_threshold": {"M2_R0e": threshold,
                              "definition": (design.get("release_threshold") or {})
                              .get("definition")},
    }

    checks = {
        "every_planned_cell_recorded": all(
            c["completed"] + c["structural_missing"] == c["planned"]
            for c in completeness.values()),
        "missing_within_2pct": all((c["missing_rate"] or 0) <= 0.02
                                   for c in completeness.values()),
        "m2_12_of_12_per_model": all(v["status"] == "enforced"
                                     for v in report["m2_gate"].values()),
        "replay_executed_all_rules": (unmatched == 0
                                      and report["replay"]["all_rules_executed"]),
        "gpt62_reasoning_recorded": report["reasoning_tokens"].get(
            "GPT-6.2-Sol") is not None,
    }
    sol = report["reasoning_tokens"].get("GPT-6.2-Sol") or {}
    if sol.get("mean_reasoning_tokens") is None:
        report["budget_action"] = ("A-3: thinking cannot be disabled for GPT-6.2-Sol and no "
                                   "reasoning tokens were measured; the budget stays flagged "
                                   "until a measured value exists")
    else:
        report["budget_action"] = ("A-3/A-6: thinking cannot be disabled for GPT-6.2-Sol "
                                   "and Claude Opus 5.5; recompute those budgets with the "
                                   "measured means (GPT-6.2-Sol "
                                   f'{sol["mean_reasoning_tokens"]:.3f}, Opus '
                                   f'{report["reasoning_tokens"]["Claude Opus 5.5"]["mean_reasoning_tokens"]})')
    report["release_checks"] = checks
    report["status"] = "pass" if all(checks.values()) else "fail"

    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                         sort_keys=False) + "\n", encoding="utf-8")

    with Path(args.csv).open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["job_id", "rule_id", "accepted", "route_correct",
                         "value_correct", "evidence_correct", "joint_correct",
                         "decoded_sha256", "model", "family", "mode", "condition",
                         "policy", "repeat", "status"])
        for row in sorted(rows, key=lambda x: (x["job_id"], x["repeat"])):
            if row["repeat"] != 0:
                continue
            for rid in pc.rules.RULE_IDS:
                s = row["scored"][rid]
                writer.writerow([row["job_id"], rid, s["accepted"], s["route_correct"],
                                 s["value_correct"], s["evidence_correct"],
                                 s["joint_correct"], s["decoded_sha256"],
                                 row["model"], row["family"], row["mode"],
                                 row["condition"], row["policy"], row["repeat"],
                                 row["status"]])

    print(json.dumps({
        "status": report["status"], "cells": len(completeness), "responses": len(rows),
        "release_checks": checks,
        "m2_gate": {k: {"accepted_R0e": v["accepted_R0e"], "expected": v["expected"],
                        "status": v["status"]} for k, v in report["m2_gate"].items()},
        "report": pc.rel(Path(args.out)), "csv": pc.rel(Path(args.csv)),
    }, ensure_ascii=False, indent=1))
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

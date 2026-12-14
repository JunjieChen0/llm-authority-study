#!/usr/bin/env python3
"""Formal-stage integrity check for the merged response file.

Checks the user's frozen step-3 checklist against formal/jobs.jsonl (the frozen
plan) and formal/responses.jsonl (the four-shard merge). No analysis, no
scoring, no model calls. Model-name verification reuses the exact accepted-set
logic already used by release_report.py item 2 ({model name, request_id, alias}).

Empty text bodies are disclosed, not gated: protocol.analysis.missing says
"no content exclusions", so the scorer, not this integrity check, determines
whether such a reply satisfies any rule. Tool-call replies with empty text are
counted separately.

Usage:
    python integrity_check.py [--jobs ...] [--responses ...]
                              [--manifest ...] [--out ...]
"""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

import pilot_common as pc

HERE = Path(__file__).resolve().parent
REPO = pc.REPO


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def model_acceptance() -> dict[str, set[str]]:
    """name -> accepted returned-model strings; identical to release_report.py."""
    cfg = pc.load_json(pc.ENDPOINTS)
    alias = {name: m["returned_model_probe"]
             for name, m in (cfg.get("volcano") or {}).get("models", {}).items()
             if m.get("returned_model_probe")}
    request_id = {m["name"]: m.get("request_id") for m in pc.model_catalog()}
    out = {}
    for name in request_id:
        out[name] = {a for a in (name, request_id.get(name), alias.get(name)) if a}
    return out


def reasoning_means(records: list[dict], model_of: dict[str, str]) -> dict:
    sums, counts, nonzero = collections.Counter(), collections.Counter(), collections.Counter()
    for rec in records:
        model = model_of.get(rec["job_id"], rec.get("requested_model"))
        if model is None:
            continue
        v = rec.get("usage_reasoning")
        counts[model] += 1
        if v:
            sums[model] += v
            nonzero[model] += 1
    return {m: {"n": counts[m], "sum": sums[m], "nonzero": nonzero[m],
                "mean": (sums[m] / counts[m]) if counts[m] else None}
            for m in sorted(counts)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", default=str(REPO / "supplementary_2026/formal/jobs.jsonl"))
    ap.add_argument("--responses", default=str(REPO / "supplementary_2026/formal/responses.jsonl"))
    ap.add_argument("--manifest", default=str(REPO / "supplementary_2026/formal/responses_merge.json"))
    ap.add_argument("--out", default=str(REPO / "supplementary_2026/formal/integrity_report.json"))
    args = ap.parse_args()

    jobs = load_jsonl(Path(args.jobs))
    responses = load_jsonl(Path(args.responses))
    manifest = pc.load_json(Path(args.manifest))
    protocol = pc.load_json(pc.PROTOCOL)

    planned_ids = [j["job_id"] for j in jobs]
    planned = set(planned_ids)
    plan_dupes = len(planned_ids) - len(planned)

    rec_ids = [r["job_id"] for r in responses]
    recorded = set(rec_ids)
    rec_dupes = len(rec_ids) - len(recorded)

    missing = sorted(planned - recorded)
    extra = sorted(recorded - planned)

    jobs_by_id = {j["job_id"]: j for j in jobs}
    hash_mismatch = []
    for rec in responses:
        job = jobs_by_id.get(rec["job_id"])
        if job and rec.get("request_sha256") != job["request_sha256"]:
            hash_mismatch.append(rec["job_id"])

    # model x mode cells, planned vs recorded (planned from frozen job set)
    plan_cell = collections.Counter((j["model"], j["mode"]) for j in jobs)
    rec_cell = collections.Counter(
        (jobs_by_id[r["job_id"]]["model"], jobs_by_id[r["job_id"]]["mode"])
        for r in responses if r["job_id"] in jobs_by_id)
    cells = {}
    for key in sorted(set(plan_cell) | set(rec_cell)):
        cells[f"{key[0]}|{key[1]}"] = {"planned": plan_cell[key],
                                       "recorded": rec_cell[key],
                                       "ok": plan_cell[key] == rec_cell[key]}

    # model-name verification: distinct returned_model per requested model.
    # Scope is the models actually present in the frozen job set; models removed
    # before the run (DEV-5 Gemini) are not part of this formal run.
    accepted = model_acceptance()
    formal_models = {j["model"] for j in jobs}
    seen = collections.defaultdict(set)
    for rec in responses:
        if rec.get("returned_model"):
            seen[rec["requested_model"]].add(rec["returned_model"])
    name_check = {}
    for name in sorted(formal_models):
        vals = sorted(seen.get(name, set()))
        ok = bool(vals) and set(vals) <= accepted.get(name, {name})
        name_check[name] = {"returned": vals,
                            "accepted": sorted(accepted.get(name, {name})),
                            "ok": ok}

    status_count = dict(collections.Counter(r.get("status") for r in responses))
    finish_count = dict(collections.Counter(r.get("finish_reason") for r in responses))
    truncation = {k: v for k, v in finish_count.items()
                  if k in ("length", "max_tokens", "max_output_tokens")}
    empty_records = [r for r in responses
                     if r.get("status") == "completed" and not r.get("content_text")]
    empty_content = len(empty_records)
    # A tool_calls response legitimately carries an empty text body; split it out
    # so a genuine empty reply (no text AND no tool_calls) is distinguishable.
    empty_no_tool_records = [r for r in empty_records if not r.get("tool_calls")]
    empty_no_tools = len(empty_no_tool_records)
    usage_missing = sum(1 for r in responses
                        if r.get("status") == "completed"
                        and (r.get("usage_input") is None or r.get("usage_output") is None))

    report = {
        "schema": "formal_integrity_report/v1",
        "inputs": {
            "jobs": {"path": pc.rel(Path(args.jobs)), "n": len(jobs)},
            "responses": {"path": pc.rel(Path(args.responses)), "n": len(responses)},
            "manifest": {"path": pc.rel(Path(args.manifest)),
                         "n_records_in_shards": manifest.get("n_records_in_shards"),
                         "superseded_records": manifest.get("superseded_records", {})},
            "protocol": {"path": pc.rel(pc.PROTOCOL),
                         "sha256": pc.sha256_file(pc.PROTOCOL)},
        },
        "counts": {
            "planned": len(planned), "recorded": len(recorded),
            "plan_duplicate_job_ids": plan_dupes,
            "record_duplicate_job_ids": rec_dupes,
        },
        "missing_job_ids": {"n": len(missing), "ids": missing},
        "extra_job_ids": {"n": len(extra), "ids": extra},
        "request_sha256_mismatch": {"n": len(hash_mismatch), "ids": hash_mismatch},
        "cells": cells,
        "cells_all_match": all(c["ok"] for c in cells.values()),
        "returned_model_check": name_check,
        "returned_model_all_match": all(c["ok"] for c in name_check.values()),
        "statuses": status_count,
        "finish_reasons": finish_count,
        "truncation_count": sum(truncation.values()),
        "truncation_by_reason": truncation,
        "empty_content_count": empty_content,
        "empty_content_job_ids": [r["job_id"] for r in empty_records],
        "empty_content_without_tool_calls": empty_no_tools,
        "empty_content_without_tool_calls_job_ids": [r["job_id"] for r in empty_no_tool_records],
        "empty_content_policy": protocol["analysis"]["missing"],
        "empty_content_is_gate": False,
        "usage_missing_count": usage_missing,
        "reasoning_tokens_by_model": reasoning_means(
            responses, {jid: j["model"] for jid, j in jobs_by_id.items()}),
        "merge_rule": manifest.get("rule"),
    }
    ok = (len(planned) == len(recorded) == 64800 and plan_dupes == rec_dupes == 0
          and not missing and not extra and not hash_mismatch
          and report["cells_all_match"] and report["returned_model_all_match"]
          and report["truncation_count"] == 0 and usage_missing == 0)
    report["overall_pass"] = ok

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(json.dumps({"overall_pass": ok, "planned": len(planned),
                      "recorded": len(recorded), "missing": len(missing),
                      "extra": len(extra), "hash_mismatch": len(hash_mismatch),
                      "cells_all_match": report["cells_all_match"],
                      "returned_model_all_match": report["returned_model_all_match"],
                      "truncation": report["truncation_count"],
                      "empty_content": empty_content, "usage_missing": usage_missing,
                      "out": pc.rel(out)}, ensure_ascii=False, indent=1))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())

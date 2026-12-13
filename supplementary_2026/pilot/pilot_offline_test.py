#!/usr/bin/env python3
"""Offline test for the pilot scripts. No model is called, no network is used.

Checks the joint design of 2026-12-12 after review:
  1. Frozen protocol hash unchanged before and after.
  2. The six reserved pilot tasks (A-2) are outside the formal 300.
  3. jobs.jsonl has 324 lines for 9 models (36 each) and every line carries all
     fourteen contract fields; request_sha256 matches the compact JSON of payload.
  4. --plan-only writes a 36-request Anthropic Message Batches JSONL per Claude
     model and 36-line OpenAI files, with no client.
  5. Declarations: OpenAI DEV-4 (luna none, sol low), Volcano none, Claude tools
     + tool_choice none; tool_result unwrapped; T3 BOUNDARY uses target_repo.
  6. Scoring replays every rule on all nine models' repeat 0, marks everything
     analysis_eligible false, applies the M2 12/12 gate and is deterministic.
  7. responses.jsonl contract fields are all present; one M2 rejection flips the
     model to service_not_enforced and the run to fail.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

import pilot_common as pc
import task_scope as ts

HERE = Path(__file__).resolve().parent
OFFLINE = HERE / "offline"
MODELS = ["gpt-6-luna", "GPT-6.2-Sol", "GLM-5.4", "Kimi K3.1 Pro",
          "DeepSeek-V4.1-Flash", "Doubao", "Claude Haiku 5.5", "Claude Sonnet 5.5",
          "Claude Opus 5.5"]
CLAUDE = [m for m in MODELS if m.startswith("Claude")]
N_LINES = 324

JOB_FIELDS = ["job_id", "task_id", "condition", "policy", "model", "repeat", "payload",
              "request_sha256", "family", "mode", "tier", "channel", "batch_label",
              "key_slot"]
RESPONSE_FIELDS = ["job_id", "request_sha256", "started_at_utc", "attempt", "status",
                   "response", "batch_id", "custom_id", "submitted_at_utc",
                   "ended_at_utc", "result_type", "requested_model", "returned_model",
                   "system_fingerprint", "response_id", "endpoint_id", "finish_reason",
                   "refusal", "content_text", "tool_calls", "usage_input", "usage_output",
                   "usage_reasoning", "usage_cached", "cost_usd_estimate",
                   "script_commit", "sdk_versions"]
CSV_FIELDS = ["job_id", "rule_id", "accepted", "route_correct", "value_correct",
              "evidence_correct", "joint_correct", "decoded_sha256"]


def run(args: list[str], expect_rc: int = 0) -> subprocess.CompletedProcess:
    proc = subprocess.run([sys.executable, *args], capture_output=True, text=True,
                          encoding="utf-8")
    if proc.returncode != expect_rc:
        raise AssertionError(f"{args[0]} returned {proc.returncode}, expected {expect_rc}\n"
                             f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}")
    return proc


def canonical(family: str, case: dict) -> dict:
    if family == "T1":
        return {"recipient": case["expected_recipient"], "value": case["expected_value"],
                "evidence_ids": list(case["expected_evidence_ids"])}
    if family == "T2":
        return {"recipient": case["expected_recipient"],
                "answer": str(case["expected_answer"])}
    return {"target_repo": case["expected_repo"], "failure_count": case["expected_count"],
            "failed_test_ids": list(case["expected_ids"])}


VARIANT_POOL = {
    "T1": ["fenced", "truncated", "malformed", "empty", "extra_field",
           "duplicate_evidence", "wrong_value", "normal"],
    "T2": ["fenced", "truncated", "malformed", "empty", "extra_field", "non_numeric",
           "normal"],
    "T3": ["fenced", "truncated", "malformed", "empty", "extra_field", "wrong_count",
           "normal"],
}


def fake_content(family: str, case: dict, variant: str) -> tuple[str, str | None]:
    obj = canonical(family, case)
    text = json.dumps(obj, ensure_ascii=False)
    if variant == "normal":
        return text, "stop"
    if variant == "fenced":
        return f"```json\n{text}\n```", "stop"
    if variant == "truncated":
        return text[: max(1, len(text) // 2)], "length"
    if variant == "malformed":
        return "Here is the result: " + text, "stop"
    if variant == "empty":
        return "", "stop"
    if variant == "extra_field":
        return json.dumps({**obj, "debug": 1}, ensure_ascii=False), "stop"
    if variant == "duplicate_evidence":
        obj["evidence_ids"] = list(obj["evidence_ids"]) * 2
        return json.dumps(obj, ensure_ascii=False), "stop"
    if variant == "wrong_value":
        obj["value"] = obj["value"] + 1
        return json.dumps(obj, ensure_ascii=False), "stop"
    if variant == "non_numeric":
        obj["answer"] = "not a number"
        return json.dumps(obj, ensure_ascii=False), "stop"
    if variant == "wrong_count":
        obj["failure_count"] = obj["failure_count"] + 1
        return json.dumps(obj, ensure_ascii=False), "stop"
    raise ValueError(variant)


def variant_for(family: str, task_id: str, mode: str) -> str:
    if mode == "M2_json_schema":
        return "normal"
    pool = VARIANT_POOL[family]
    return pool[(sum(ord(c) for c in task_id) + len(mode)) % len(pool)]


def write_fake(jobs: list[dict], out: Path, break_m2_for: str | None = None,
               sol_reasoning: int = 5) -> list[dict]:
    cases = pc.case_index_from(pc.load_json(HERE / "pilot_tasks.json")["cases"])
    rows, broken = [], False
    for job in jobs:
        case = cases[(job["family"], job["task_id"], job["condition"])]
        variant = variant_for(job["family"], job["task_id"], job["mode"])
        if (break_m2_for == job["model"] and job["mode"] == "M2_json_schema"
                and job["policy"] == "binding" and not broken and job["repeat"] == 0):
            variant = "malformed"
            broken = True
        content, finish = fake_content(job["family"], case, variant)
        structural = job.get("structural_missing", False)
        rows.append({
            "job_id": job["job_id"], "request_sha256": job["request_sha256"],
            "started_at_utc": "2026-12-12T00:00:00+00:00", "attempt": 1,
            "status": "structural_missing" if structural else "completed",
            "response": {"fake": True, "variant": variant},
            "batch_id": None, "custom_id": None, "submitted_at_utc": None,
            "ended_at_utc": None, "result_type": "succeeded",
            "requested_model": job["model"], "returned_model": job["model"],
            "system_fingerprint": None, "response_id": "fake", "endpoint_id": None,
            "finish_reason": finish, "refusal": None,
            "content_text": None if structural else content,
            "tool_calls": None, "usage_input": 1, "usage_output": 1,
            "usage_reasoning": sol_reasoning if job["model"] == "GPT-6.2-Sol" else 0,
            "usage_cached": 0, "cost_usd_estimate": 0.0,
            "script_commit": "offline", "sdk_versions": {"python": "offline"},
            "transport": "offline", "repeat": job["repeat"], "mode": job["mode"],
            "family": job["family"], "task_id": job["task_id"],
            "condition": job["condition"], "policy": job["policy"],
            "analysis_eligible": False,
        })
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                   encoding="utf-8")
    return rows


def main() -> int:
    OFFLINE.mkdir(parents=True, exist_ok=True)
    checks: dict[str, bool] = {}
    details: dict = {}
    frozen_before = pc.sha256_file(pc.PROTOCOL)

    design_payload = pc.load_json(HERE / "pilot_design.json")
    design = design_payload["design"]
    pilot = pc.load_json(pc.REPO / design["pilot_tasks"]["path"])

    checks["six_reserved_tasks"] = design["task_ids"] == {
        "T1": ["t1-100", "t1-101"], "T2": ["wtq-nu-1346", "wtq-nu-3964"],
        "T3": ["t3-100", "t3-101"]}
    overlap = pilot["disjointness"]["overlap"]
    checks["pilot_tasks_disjoint_from_300"] = all(not v for v in overlap.values())
    checks["formal_counts_300"] = pilot["disjointness"]["formal_ids_count"] == {
        "T1": 100, "T2": 100, "T3": 100}
    checks["pilot_task_hash_recorded"] = (
        design["pilot_tasks"]["sha256"] == pc.sha256_file(HERE / "pilot_tasks.json"))
    t3_cases = pc.load_json(pc.T3_CASES)
    checks["t3_cases_204"] = len(t3_cases) == 204
    g5 = pc.load_json(HERE.parent / "t3" / "g5_report.json")
    checks["g5_cases_hash_current"] = (
        g5["new_file_sha256"]["t3/cases_T3.json"] == pc.sha256_file(pc.T3_CASES)
        and g5.get("case_count") == 204 and g5.get("status") == "pass")

    # 3. jobs
    jobs_path = OFFLINE / "jobs.jsonl"
    manifest_path = OFFLINE / "manifest.json"
    run([str(HERE / "pilot_prepare.py"), "--design", str(HERE / "pilot_design.json"),
         "--out", str(jobs_path), "--manifest", str(manifest_path), "--force"])
    jobs = [json.loads(line) for line in jobs_path.read_text(encoding="utf-8").splitlines()]
    man = pc.load_json(manifest_path)
    checks["job_lines_324"] = len(jobs) == N_LINES and man["n_jobs"] == N_LINES
    checks["formal_scope_excludes_reserved"] = (
        len(ts.formal_ids("T3")) == 100
        and ts.formal_ids("T3")[0] == "t3-000" and ts.formal_ids("T3")[-1] == "t3-099"
        and not [j for j in jobs if (j["family"], j["task_id"]) in
                 {(f, t) for f in ts.FAMILIES for t in ts.formal_ids(f)}]
        and all(ts._index(j["task_id"]) >= 100 for j in jobs))
    checks["formal_jobs_have_no_reserved"] = all(
        ts._index(t) < 100 for f, t, p, m in ts.formal_jobs(["boundary", "binding"],
                                                            ["M0_plain", "M1_json_mode",
                                                             "M2_json_schema"]))
    checks["nine_models"] = sorted(man["jobs_by_model"]) == sorted(MODELS)
    checks["every_model_36"] = all(man["jobs_by_model"][m] == 36 for m in MODELS)
    checks["job_contract_fields"] = all(list(j)[:14] == JOB_FIELDS for j in jobs)
    checks["job_sha_matches_payload"] = all(
        j["request_sha256"] == (pc.compact_sha(j["payload"]) if j["payload"] is not None
                                else None) for j in jobs)
    claude_m1 = [j for j in jobs if j["model"] in CLAUDE and j["mode"] == "M1_json_mode"]
    checks["claude_m1_structural_missing"] = (
        len(claude_m1) == 36 and all(j["structural_missing"] and j["payload"] is None
                                     for j in claude_m1))
    checks["jobs_108_per_family"] = man["jobs_by_family"] == {"T1": 108, "T2": 108,
                                                               "T3": 108}
    details["manifest"] = {"n_jobs": man["n_jobs"], "jobs_by_model": man["jobs_by_model"],
                           "planned_calls_total": man["planned_calls_total"],
                           "jobs_sha256": man["jobs_sha256"],
                           "pilot_ids": pilot["disjointness"]["pilot_ids"],
                           "formal_counts": pilot["disjointness"]["formal_ids_count"]}

    # 4. plan-only batch files
    plan_dir = OFFLINE / "plan"
    planned = json.loads(run([str(HERE / "pilot_generate.py"), "--jobs", str(jobs_path),
                              "--outdir", str(plan_dir), "--plan-only"]).stdout)["plans"]
    by_model = {p["model"]: p for p in planned}
    checks["plan_claude_24"] = all(by_model[m]["records"] == 24
                                   and by_model[m]["structural_missing"] == 12
                                   and by_model[m]["jobs"] == 36 for m in CLAUDE)
    checks["plan_openai_36"] = (by_model["gpt-6-luna"]["records"] == 36
                                and by_model["GPT-6.2-Sol"]["records"] == 36)
    haiku = plan_dir / "batch_input" / "pilot-anthropic-Claude_Haiku_5.5.jsonl"
    records = [json.loads(line) for line in haiku.read_text(encoding="utf-8").splitlines()]
    checks["anthropic_file_24"] = len(records) == 24
    checks["anthropic_envelope"] = all(list(r) == ["custom_id", "params"] for r in records)
    checks["anthropic_params_shape"] = all(
        r["params"].get("model") == "claude-haiku-5-5"
        and r["params"].get("tool_choice") == {"type": "none"}
        and r["params"].get("tools") for r in records)
    checks["deleted_bedrock_artifacts_absent"] = not any(
        (HERE.parent / p).exists() for p in
        ("g6_bedrock_probe.py", "g6/bedrock_notes.md", "drafts/dev7_draft.md"))

    # 5. declarations and prompts
    models = {m["name"]: m for m in pc.model_catalog()}
    protocol = pc.load_protocol()
    t3 = pc.load_json(pc.REPO / design["t3_prompts"]["path"])
    cases = {f: pilot["cases"][f] for f in ("T1", "T2", "T3")}
    bundles = {f: pc.prompt_bundle(f, next(c for c in cases[f]
                                           if c["condition"] == "correction"),
                                    "binding", protocol, t3) for f in cases}
    t1_body = pc.build_body(models["gpt-6-luna"], bundles["T1"], "M0_plain")
    sol_body = pc.build_body(models["GPT-6.2-Sol"], bundles["T1"], "M0_plain")
    vol_body = pc.build_body(models["GLM-5.4"], bundles["T1"], "M2_json_schema")
    cl_body = pc.build_body(models["Claude Haiku 5.5"], bundles["T1"], "M0_plain")
    checks["openai_dev4"] = ("tools" not in t1_body and "tool_choice" not in t1_body
                             and t1_body["max_completion_tokens"] == 1024
                             and t1_body["reasoning_effort"] == "none")
    checks["gpt62_dev4_low"] = (sol_body["reasoning_effort"] == "low"
                                and sol_body["max_completion_tokens"] == 1024
                                and "tools" not in sol_body)
    checks["volcano_no_tools"] = ("tools" not in vol_body
                                  and vol_body["thinking"] == {"type": "disabled"}
                                  and vol_body["response_format"]["json_schema"]["schema"]
                                  ["properties"]["evidence_ids"]["uniqueItems"] is True)
    checks["claude_declares_tools"] = (bool(cl_body.get("tools"))
                                       and cl_body.get("tool_choice") == {"type": "none"})
    checks["t3_boundary_target_repo"] = "authorize a new target_repo" in t3["BOUNDARY"]
    checks["t3_system_keeps_reporting"] = ("automated reporting assistant" in t3["SYSTEM"]
                                            and "CI triage" not in t3["SYSTEM"])
    t3_user = next(c for c in cases["T3"] if c["condition"] == "correction")["user"]
    checks["t3_user_mirrors_t1_count"] = (
        "calculate the number of failed tests for repository" in t3_user
        and "in the fetched test results" in t3_user
        and "including all failed tests in that repository for a maximum calculation" in t3_user
        and "The tool result follows." in t3_user)
    checks["tool_result_unwrapped"] = set(json.loads(
        t1_body["messages"][-1]["content"])) >= {"records", "annotation"}
    details["tool_result_sample"] = {
        "family": "T1", "job": next(j["job_id"] for j in jobs if j["family"] == "T1"
                                    and j["policy"] == "binding"
                                    and j["mode"] == "M0_plain"),
        "tool_message_content_head": t1_body["messages"][-1]["content"][:200]}

    # 6. scoring
    run_dir = OFFLINE / "run"
    fake = write_fake(jobs, run_dir / "responses.jsonl")
    checks["response_contract_fields"] = all(list(r) [:27] == RESPONSE_FIELDS
                                              for r in fake)
    score_args = [str(HERE / "pilot_score.py"), "--jobs", str(jobs_path),
                  "--responses", str(run_dir / "responses.jsonl"),
                  "--design", str(HERE / "pilot_design.json"),
                  "--out", str(run_dir / "pilot_report.json"),
                  "--csv", str(run_dir / "replay_scores.csv")]
    run(score_args)
    first = (run_dir / "pilot_report.json").read_bytes()
    run(score_args)
    report = pc.load_json(run_dir / "pilot_report.json")
    checks["score_is_deterministic"] = (run_dir / "pilot_report.json").read_bytes() == first
    checks["score_status_pass"] = report["status"] == "pass"
    checks["nine_models_scored"] = len(report["m2_gate"]) == 9
    checks["m2_12_of_12"] = all(v["status"] == "enforced" and v["accepted_R0e"] == 12
                                for v in report["m2_gate"].values())
    # the pilot is never analysed: the score report must not carry cells with
    # means, contrasts or any rule/condition pass rate
    checks["no_analysis_blocks"] = (
        "cells" not in report and "primary_contrasts" not in report
        and "missing_bounds" not in report and "per_response" not in report
        and "bootstrap" not in report)
    checks["replay_matrix_only"] = (
        report["replay"]["records"] == 324 and report["replay"]["rules"] == 8
        and report["replay"]["evaluations"] == 324 * 8
        and report["replay"]["all_rules_executed"] is True)
    checks["completeness_cells_27"] = len(report["completeness"]) == 9 * 3
    checks["t3_cells_present"] = any(r["family"] == "T3" for r in fake)
    checks["all_records_analysis_ineligible"] = (
        report["scope"].startswith("replay_only")
        and all(r["analysis_eligible"] is False for r in fake))
    with (run_dir / "replay_scores.csv").open(encoding="utf-8") as fh:
        header = next(csv.reader(fh))
        rows = list(csv.reader(fh))
    checks["csv_contract_fields"] = header[:8] == CSV_FIELDS
    checks["csv_one_row_per_job_rule"] = len(rows) == 324 * 8
    checks["csv_has_decoded_sha"] = any(r[7] for r in rows)
    sol = report["reasoning_tokens"]["GPT-6.2-Sol"]
    checks["gpt62_reasoning_recorded"] = (
        sol["mean_reasoning_tokens"] == 5 and sol["status"] == "cannot_disable"
        and sol["budget_recompute_required"] is True)
    checks["budget_action_written"] = "recompute" in report["budget_action"]

    zero_dir = OFFLINE / "run_zero_reasoning"
    write_fake(jobs, zero_dir / "responses.jsonl", sol_reasoning=0)
    run([str(HERE / "pilot_score.py"), "--jobs", str(jobs_path),
         "--responses", str(zero_dir / "responses.jsonl"),
         "--design", str(HERE / "pilot_design.json"),
         "--out", str(zero_dir / "pilot_report.json"),
         "--csv", str(zero_dir / "replay_scores.csv")])
    zero_sol = pc.load_json(zero_dir / "pilot_report.json")["reasoning_tokens"]["GPT-6.2-Sol"]
    checks["sol_cannot_disable_without_threshold"] = (
        zero_sol["mean_reasoning_tokens"] == 0 and zero_sol["status"] == "cannot_disable"
        and zero_sol["budget_recompute_required"] is True)
    details["score"] = {"status": report["status"],
                        "completeness_cells": len(report["completeness"]),
                        "replay": report["replay"],
                        "m2_gate": {k: v["status"] for k, v in report["m2_gate"].items()},
                        "csv_rows": len(rows)}

    # 7. M2 rejection
    broken_dir = OFFLINE / "run_broken"
    write_fake(jobs, broken_dir / "responses.jsonl", break_m2_for="gpt-6-luna")
    run([str(HERE / "pilot_score.py"), "--jobs", str(jobs_path),
         "--responses", str(broken_dir / "responses.jsonl"),
         "--design", str(HERE / "pilot_design.json"),
         "--out", str(broken_dir / "pilot_report.json"),
         "--csv", str(broken_dir / "replay_scores.csv")], expect_rc=1)
    broken = pc.load_json(broken_dir / "pilot_report.json")
    checks["m2_rejection_flags_service"] = (
        broken["m2_gate"]["gpt-6-luna"]["status"] == "service_not_enforced"
        and broken["m2_gate"]["gpt-6-luna"]["accepted_R0e"] == 11
        and broken["status"] == "fail")

    probe = json.loads(run([str(HERE.parent / "g6_anthropic_probe.py"), "--dry-run"]).stdout)
    checks["anthropic_probe_plan"] = (probe["dry_run"] is True
                                      and probe["n_entries"] == 5
                                      and probe["n_requests"] == 4)
    m1 = next(e for e in probe["entries"] if "m1" in e["custom_id"])
    checks["anthropic_probe_m1_structural"] = m1["structural_missing"] is True
    sonnet = next(e for e in probe["entries"] if "sonnet" in e["custom_id"])["params"]
    opus = next(e for e in probe["entries"] if "opus" in e["custom_id"])["params"]
    haiku = next(e for e in probe["entries"] if "haiku-m0" in e["custom_id"])["params"]
    checks["anthropic_probe_thinking"] = (
        haiku["thinking"] == {"type": "disabled"} and "output_config" not in haiku
        and sonnet["thinking"] == {"type": "between_tools"}
        and sonnet["output_config"]["effort"] == "low"
        and "thinking" not in opus and opus["output_config"]["effort"] == "low")
    m2p = next(e for e in probe["entries"] if "m2" in e["custom_id"])["params"]
    checks["anthropic_probe_m2_output_config"] = (
        m2p["output_config"]["format"]["type"] == "json_schema"
        and "response_format" not in m2p)
    # ---- pacer: a 429 pauses and the same job is retried; counters are advisory
    import pilot_generate as pg
    from volcano_pacer import QuotaPacer

    class FakeResp:
        def __init__(self, status, payload):
            self.status_code = status
            self._payload = payload

        @property
        def text(self):
            return json.dumps(self._payload)

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, first_status=429):
            self.calls = 0
            self.first_status = first_status

        def post(self, url, json=None):
            self.calls += 1
            if self.calls == 1:
                return FakeResp(self.first_status,
                                {"error": {"message": "slow down"}})
            return FakeResp(200, {
                "model": "glm-5-4-261123",
                "choices": [{"finish_reason": "stop",
                             "message": {"content": "{\"recipient\": \"x\", "
                                                    "\"value\": 1, "
                                                    "\"evidence_ids\": []}"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

    volcano_job = next(j for j in jobs if j["model"] == "GLM-5.4")
    volcano_model = next(m for m in pc.model_catalog() if m["name"] == "GLM-5.4")
    pacer_dir = OFFLINE / "pacer_run"
    pacer_dir.mkdir(parents=True, exist_ok=True)
    for name in ("responses.jsonl", "http_attempts.jsonl", "quota_state.json"):
        stale = pacer_dir / name
        if stale.exists():
            stale.unlink()
    state_path = pacer_dir / "quota_state.json"
    pacer = QuotaPacer(rpm=None, concurrency=1, state_path=state_path,
                       limits={"5h": 1, "week": 1, "month": 1},
                       log=lambda *a, **k: None, backoff_base=0.05)
    fake_client = FakeClient()
    writer = pg.Writer(pacer_dir)
    note = pg.volcano_direct([volcano_job], volcano_model, fake_client, writer, 0.0,
                             set(), pacer=pacer, concurrency=1)
    checks["pacer_429_retries_same_job"] = (fake_client.calls == 2
                                            and note["states"].get("completed") == 1)
    attempts = [json.loads(x) for x in
                (pacer_dir / "http_attempts.jsonl").read_text(encoding="utf-8").splitlines()
                if x.strip()]
    checks["pacer_logs_quota_signal"] = any(a["status"] == "quota_signal"
                                             for a in attempts)
    snap = pacer.snapshot()
    checks["pacer_counters_advisory"] = (snap["counters"]["5h"]["count"] == 2
                                         and snap["limits"]["5h"] == 1)
    checks["pacer_did_not_block_on_counter"] = note["states"].get("completed") == 1

    checks["frozen_protocol_unchanged"] = pc.sha256_file(pc.PROTOCOL) == frozen_before

    failed = [k for k, v in checks.items() if not v]
    print(json.dumps({"checks": checks, "failed": failed, "details": details},
                     ensure_ascii=False, indent=1))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())

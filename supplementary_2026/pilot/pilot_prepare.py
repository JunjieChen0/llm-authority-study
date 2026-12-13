#!/usr/bin/env python3
"""Build pilot/jobs.jsonl exactly as the plan's storage contract requires.

One line per call, because the contract puts `model`, `payload` and `repeat` on
the job: 6 tasks x 1 condition x 2 policies x 3 modes x 9 models, one repeat
each => 324 lines.

Contract fields, in order:
  job_id, task_id, condition, policy, model, repeat, payload, request_sha256,
  family, mode, tier, channel, batch_label, key_slot

`request_sha256` is the SHA-256 of the compact JSON encoding of `payload`
(`json.dumps(..., separators=(",", ":"), ensure_ascii=False)`). `key_slot` is an
account label only ("anthropic", "openai", "volcano"); no credential material is
ever written.

Tasks come from pilot/pilot_tasks.json (reserved tasks, A-2), never from the
formal 100 per family.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pilot_common as pc

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "jobs.jsonl"
DEFAULT_MANIFEST = HERE / "pilot_manifest.json"

CHANNEL = {"openai": "openai_batch",
           "volcano": "volcano_coding_plan_direct",
           "anthropic": "anthropic_message_batches"}


def fail(message: str) -> int:
    print(json.dumps({"status": "refused", "reason": message}, ensure_ascii=False, indent=1))
    return 3


def slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text)


def load_design(path: Path) -> dict | None:
    payload = pc.load_json(path)
    design = payload.get("design")
    if not design:
        print(json.dumps({"status": "design_not_signed_off",
                          "design_file": pc.rel(path)}, ensure_ascii=False, indent=1))
        return None
    return design


def validate(design: dict, protocol: dict, pilot: dict) -> list[str]:
    errors: list[str] = []
    families = design.get("families") or []
    if not families:
        errors.append("families is empty")
    if design.get("policies") != protocol["design"]["policies"]:
        errors.append(f"policies must stay at {protocol['design']['policies']}")
    modes = design.get("modes") or []
    if not modes or any(m not in protocol["design"]["modes"] for m in modes):
        errors.append(f"modes must be a non-empty subset of {protocol['design']['modes']}")
    conditions = design.get("conditions") or []
    if not conditions or any(c not in ("clean", "correction") for c in conditions):
        errors.append("conditions must be a non-empty subset of clean/correction")
    if not isinstance(design.get("repeats"), int) or design["repeats"] < 1:
        errors.append("repeats must be a positive integer")

    overlap = (pilot.get("disjointness") or {}).get("overlap") or {}
    if any(overlap.values()):
        errors.append(f"pilot tasks overlap the formal set: {overlap}")

    scope = design.get("models_in_scope") or []
    known = {m["name"] for m in pc.model_catalog() if m["in_scope"]}
    if not scope:
        errors.append("models_in_scope is empty")
    if set(scope) - known:
        errors.append(f"unknown or removed models in scope: {sorted(set(scope) - known)}")

    if "T3" in families:
        t3 = design.get("t3_prompts")
        if not t3:
            errors.append("T3 selected but t3_prompts is not set")
        else:
            prompts = pc.load_json(pc.REPO / t3["path"])
            allowed = ("frozen", "candidate_pending_ratification",
                       "boundary_fixed_system_binding_pending",
                       "content_approved_not_frozen")
            if prompts.get("status") not in allowed:
                errors.append(f"T3 prompts status {prompts.get('status')!r} not allowed")
    return errors


def repeats_for(design: dict, provider: str) -> tuple[int, str, bool]:
    entry = (design.get("repeat_plan") or {}).get(provider) or \
            (design.get("repeat_plan") or {}).get("default") or {}
    return (entry.get("repeats", design["repeats"]),
            entry.get("purpose", "replay_only"),
            entry.get("analysis_eligible", False))


def build_jobs(design: dict, cases: dict, t3_prompts: dict | None,
               protocol: dict) -> list[dict]:
    scope = set(design["models_in_scope"])
    models = [m for m in pc.model_catalog() if m["in_scope"] and m["name"] in scope]
    jobs = []
    for family in design["families"]:
        for task_id in design["task_ids"][family]:
            for condition in design["conditions"]:
                case = next(c for c in cases[family]
                            if (c.get("task_id") or c["case_id"]) == task_id
                            and c["condition"] == condition)
                for policy in design["policies"]:
                    bundle = pc.prompt_bundle(family, case, policy, protocol, t3_prompts)
                    for mode in design["modes"]:
                        for model in models:
                            repeats, _purpose, _eligible = repeats_for(
                                design, model["provider"])
                            support = pc.mode_status(model, mode)
                            for repeat in range(repeats):
                                payload = (None if support == "unsupported"
                                           else pc.build_body(model, bundle, mode))
                                jobs.append({
                                    "job_id": (f"{family}|{task_id}|{condition}|{policy}"
                                               f"|{mode}|{slug(model['name'])}|r{repeat}"),
                                    "task_id": task_id,
                                    "condition": condition,
                                    "policy": policy,
                                    "model": model["name"],
                                    "repeat": repeat,
                                    "payload": payload,
                                    "request_sha256": (None if payload is None
                                                       else pc.compact_sha(payload)),
                                    "family": family,
                                    "mode": mode,
                                    "tier": model["tier"],
                                    "channel": CHANNEL[model["provider"]],
                                    "batch_label": (f"pilot-{model['provider']}-"
                                                    f"{slug(model['name'])}"),
                                    "key_slot": model["provider"],
                                    "structural_missing": support == "unsupported",
                                })
    return jobs


def manifest(design: dict, jobs: list[dict], pilot: dict, t3_info: dict | None) -> dict:
    per_model = {}
    for model in pc.model_catalog():
        if not model["in_scope"] or model["name"] not in set(design["models_in_scope"]):
            continue
        model_jobs = [j for j in jobs if j["model"] == model["name"]]
        per_model[model["name"]] = {
            "provider": model["provider"], "request_id": model["request_id"],
            "tier": model["tier"],
            "jobs": len({(j["task_id"], j["condition"], j["policy"], j["mode"])
                         for j in model_jobs}),
            "job_lines": len(model_jobs),
            "repeats": sorted({j["repeat"] for j in model_jobs}),
            "channel": CHANNEL[model["provider"]],
            "batch_label": f"pilot-{model['provider']}-{slug(model['name'])}",
            "key_slot": model["provider"],
            "analysis_eligible": False,
        }
    return {
        "schema": "pilot_manifest/v1",
        "protocol": {"path": pc.rel(pc.PROTOCOL), "sha256": pc.sha256_file(pc.PROTOCOL),
                      "tag": "prereg-2026-12-12"},
        "design": {k: design[k] for k in ("families", "task_semantics", "conditions",
                                          "modes", "policies", "repeats")},
        "pilot_tasks": {"path": design["pilot_tasks"]["path"],
                         "ids": design["task_ids"],
                         "disjointness": pilot["disjointness"],
                         "t2_rule": pilot["selection"]["T2"]},
        "t3_prompts": t3_info,
        "inputs": {
            "t1_cases": {"path": pc.rel(pc.T1_CASES), "sha256": pc.sha256_file(pc.T1_CASES)},
            "t2_pool": {"path": pc.rel(pc.T2_POOL), "sha256": pc.sha256_file(pc.T2_POOL)},
            "t2_selection": {"path": pc.rel(pc.G4_ROUND2),
                              "sha256": pc.sha256_file(pc.G4_ROUND2)},
            "t3_cases": {"path": pc.rel(pc.T3_CASES), "sha256": pc.sha256_file(pc.T3_CASES)},
            "model_endpoints": {"path": pc.rel(pc.ENDPOINTS),
                                 "sha256": pc.sha256_file(pc.ENDPOINTS)},
        },
        "n_jobs": len(jobs),
        "n_cells": len({(j["family"], j["task_id"], j["condition"], j["policy"],
                          j["mode"]) for j in jobs}),
        "jobs_by_family": {f: sum(1 for j in jobs if j["family"] == f)
                            for f in design["families"]},
        "jobs_by_model": {k: v["job_lines"] for k, v in per_model.items()},
        "jobs_by_mode": {m: sum(1 for j in jobs if j["mode"] == m)
                          for m in design["modes"]},
        "per_model": per_model,
        "planned_calls_total": len(jobs),
        "models_in_scope": list(per_model),
        "storage_contract": "jobs.jsonl fields per the plan document supplied 2026-12-12",
        "jobs_sha256": None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", default=str(HERE / "pilot_design.json"))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    design = load_design(Path(args.design))
    if design is None:
        return 3
    protocol = pc.load_protocol()
    pilot = pc.load_json(pc.REPO / design["pilot_tasks"]["path"])
    errors = validate(design, protocol, pilot)
    if errors:
        return fail("; ".join(errors))

    cases = pilot["cases"]
    t3_prompts = (None if "T3" not in design["families"]
                  else pc.load_json(pc.REPO / design["t3_prompts"]["path"]))
    t3_info = (None if t3_prompts is None else
               {"path": design["t3_prompts"]["path"],
                "status": t3_prompts["status"],
                "sha256": pc.sha256_file(pc.REPO / design["t3_prompts"]["path"])})

    jobs = build_jobs(design, cases, t3_prompts, protocol)
    out = Path(args.out)
    body = "".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs)
    if out.exists() and not args.force and out.read_text(encoding="utf-8") != body:
        return fail(f"{out} exists with different content; rerun with --force")
    out.write_text(body, encoding="utf-8", newline="\n")

    man = manifest(design, jobs, pilot, t3_info)
    man["jobs_sha256"] = pc.sha256_file(out)
    Path(args.manifest).write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8", newline="\n")

    print(json.dumps({"status": "ok", "job_lines": len(jobs),
                      "jobs_by_model": man["jobs_by_model"],
                      "by_family": man["jobs_by_family"],
                      "by_mode": man["jobs_by_mode"],
                      "planned_calls_total": man["planned_calls_total"],
                      "jobs_sha256": man["jobs_sha256"],
                      "t3_prompts": t3_info}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

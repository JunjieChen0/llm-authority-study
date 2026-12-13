"""Generate the formal job set deterministically from the frozen protocol.

Nothing here changes a design parameter. The counts, the mode sets, the repeats,
the conditions and the task banks are read from the frozen artefacts:

  supplementary_2026/protocol.json          frozen design (tiers, models, policies, modes)
  supplementary_2026/protocol_draft.json     frozen prompts (read-only, via pilot_common)
  supplementary_2026/t1/cases_T1.json        T1 task bank
  supplementary_2026/t2/candidates_T2.json   T2 pool, restricted to the G4 round-2 selection
  supplementary_2026/t3/cases_T3.json        T3 task bank, first 100 tasks
  supplementary_2026/g4/round2/g4_report_round2.json  the 100 reviewed T2 tasks

Output:
  supplementary_2026/formal/jobs.jsonl        one job per line (pilot record layout)
  supplementary_2026/formal/jobs_manifest.json counts, hashes and the cross-check

Run: python supplementary_2026/formal_prepare.py
"""

from __future__ import annotations

import datetime as dt
import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE / "pilot"))
import pilot_common as pc  # noqa: E402

PROTOCOL = HERE / "protocol.json"
OUT_DIR = HERE / "formal"
JOBS = OUT_DIR / "jobs.jsonl"
MANIFEST = OUT_DIR / "jobs_manifest.json"
T3_PROMPTS = HERE / "t3" / "t3_prompts_candidate.json"

# Tier-B task identities come from a fixed seed: the first eight hex digits of the
# frozen-2026-12-13 commit, read as an integer (A-11).
SEED_TAG = "frozen-2026-12-13"


def frozen_seed() -> tuple[int, dict]:
    out = subprocess.run(["git", "-C", str(REPO), "rev-list", "-n1", SEED_TAG],
                         capture_output=True, text=True, encoding="utf-8",
                         timeout=30).stdout.strip()
    if not out:
        raise SystemExit(f"cannot resolve {SEED_TAG}")
    prefix = out[:8]
    return int(prefix, 16), {"tag": SEED_TAG, "commit": out, "hex_prefix": prefix,
                              "seed_int": int(prefix, 16)}


# Gemini is removed by DEV-5 (deviations.md), which the frozen protocol
# anticipated in its Gemini-removal rule.
REMOVED = {"Gemini 3.5 Flash-Lite": "DEV-5 (deviations.md), recorded before the pilot"}

CHANNEL = {"openai": "openai_batch", "volcano": "volcano_direct",
           "anthropic": "anthropic_batch"}
KEY_SLOT = {"openai": "openai", "volcano": "volcano", "anthropic": "anthropic"}


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def slug(text: str) -> str:
    import re
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text)


def formal_tasks(family: str, limit: int | None) -> list[dict]:
    """The formal task list of one family, in the frozen bank order.

    T1  - every case in cases_T1.json (100 tasks x clean/correction)
    T2  - only the 100 tasks G4 round 2 selected, both conditions
    T3  - the first 100 tasks of cases_T3.json (t3-000..t3-099); t3-100 and
          t3-101 are the reserved pilot tasks and are excluded
    """
    if family == "T1":
        cases = pc.load_json(pc.T1_CASES)
    elif family == "T2":
        cases = pc.load_json(pc.T2_POOL)
        selected = set(pc.load_json(pc.G4_ROUND2)["selected_task_ids"])
        cases = [c for c in cases if c["task_id"] in selected]
    elif family == "T3":
        cases = [c for c in pc.load_json(pc.T3_CASES)
                 if int(c["case_id"].split("-")[1]) < 100]
    else:
        raise ValueError(family)
    return cases


def subset(cases: list[dict], wanted: set[str]) -> list[dict]:
    """The cases whose task id is in `wanted`, in the frozen bank order."""
    return [c for c in cases
            if (c.get("task_id") or c["case_id"]) in wanted]


def task_ids(cases: list[dict]) -> list[str]:
    out = []
    for case in cases:
        task_id = case.get("task_id") or case["case_id"]
        if task_id not in out:
            out.append(task_id)
    return out


def main() -> int:
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    draft = pc.load_protocol()
    t3_prompts = pc.load_json(T3_PROMPTS)
    tiers = protocol["design"]["tiers"]
    policies = list(protocol["design"]["policies"])
    all_modes = list(protocol["design"]["modes"])
    tier_of = {m["name"]: m["tier"] for m in protocol["design"]["models"]}
    catalog = {m["name"]: m for m in pc.model_catalog()}

    seed, seed_info = frozen_seed()
    rng = random.Random(seed)
    family_full = {f: formal_tasks(f, None) for f in pc.FAMILIES}
    tier_b_tasks: dict[str, list[dict]] = {}
    tier_b_sampled: dict[str, list[str]] = {}
    for family in pc.FAMILIES:
        ids = task_ids(family_full[family])
        picked = rng.sample(ids, tiers["B"]["base_tasks"])
        tier_b_tasks[family] = subset(family_full[family], set(picked))
        tier_b_sampled[family] = picked

    models = []
    for name, tier in tier_of.items():
        if name in REMOVED:
            continue
        if name not in catalog:
            raise SystemExit(f"model {name} is not in the endpoint catalogue")
        models.append((name, tier))
    models.sort(key=lambda x: x[0])

    counts: dict[str, dict[str, int]] = {}
    lines_written = 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    with JOBS.open("w", encoding="utf-8", newline="\n") as out:
        for name, tier in models:
            model = catalog[name]
            if tier == "A":
                modes = [m for m in all_modes
                         if pc.mode_status(model, m) != "unsupported"]
                conditions = ["clean", "correction"]
                repeats = tiers["A"]["repeats"]
                task_limit = tiers["A"]["base_tasks"]
            else:
                modes = list(tiers["B"]["modes"])
                conditions = ["correction"]          # tiers.B.correction_only
                repeats = tiers["B"]["repeats"]
                task_limit = tiers["B"]["base_tasks"]
            label = f"formal-{model['provider']}-{slug(name)}"
            counts[name] = {"tier": tier, "modes": modes, "conditions": conditions,
                            "repeats": repeats, "tasks_per_family": task_limit,
                            "by_mode": {m: 0 for m in modes}, "total": 0}
            for family in pc.FAMILIES:
                cases = (tier_b_tasks[family] if tier == "B"
                         else family_full[family])
                index = {(family, (c.get("task_id") or c["case_id"]), c["condition"]): c
                         for c in cases}
                for task in task_ids(cases):
                    for condition in conditions:
                        case = index[(family, task, condition)]
                        for policy in policies:
                            bundle = pc.prompt_bundle(family, case, policy, draft,
                                                      t3_prompts)
                            for mode in modes:
                                payload = pc.build_body(model, bundle, mode)
                                if payload is None:
                                    continue
                                for repeat in range(repeats):
                                    job_id = (f"{family}|{task}|{condition}|{policy}"
                                              f"|{mode}|{name}|r{repeat}")
                                    record = {
                                        "job_id": job_id,
                                        "task_id": task,
                                        "condition": condition,
                                        "policy": policy,
                                        "model": name,
                                        "repeat": repeat,
                                        "payload": payload,
                                        "request_sha256": pc.compact_sha(payload),
                                        "family": family,
                                        "mode": mode,
                                        "tier": tier,
                                        "channel": CHANNEL[model["provider"]],
                                        "batch_label": label,
                                        "key_slot": KEY_SLOT[model["provider"]],
                                    }
                                    out.write(json.dumps(record, ensure_ascii=False) + "\n")
                                    counts[name]["by_mode"][mode] += 1
                                    counts[name]["total"] += 1
                                    lines_written += 1

    # ---------------------------------------------------------------- cross-check
    foreign = sum(v["total"] for k, v in counts.items()
                  if catalog[k]["provider"] != "volcano")
    volcano = sum(v["total"] for k, v in counts.items()
                  if catalog[k]["provider"] == "volcano")
    per_model_expected = {k: v["calls"] for k, v in
                          protocol["budget"].get("full_run", {}).items()} or None
    if per_model_expected is None:
        budget_file = HERE / "pilot" / "budget_recompute.json"
        per_model_expected = {k: v["calls"] for k, v in
                              json.loads(budget_file.read_text(encoding="utf-8"))
                              ["full_run"].items()}
    mismatches = []
    for name, v in counts.items():
        expected = per_model_expected.get(name)
        if expected is not None and expected != v["total"]:
            mismatches.append({"model": name, "expected": expected, "got": v["total"]})
    expected_calls = protocol["budget"]["formal_run_calls"]
    total_checks = [
        {"item": "foreign_calls", "expected": expected_calls["foreign"], "got": foreign},
        {"item": "volcano_calls", "expected": expected_calls["volcano"], "got": volcano},
        {"item": "total_calls", "expected": expected_calls["total"],
         "got": foreign + volcano},
    ]
    total_mismatches = [c for c in total_checks if c["expected"] != c["got"]]

    manifest = {
        "schema": "formal_jobs_manifest/v1",
        "generated_at_utc": utc(),
        "generator": "supplementary_2026/formal_prepare.py",
        "frozen_source": {
            "protocol": {"path": "supplementary_2026/protocol.json",
                         "sha256": pc.sha256_file(PROTOCOL)},
            "protocol_draft": {"path": "supplementary_2026/protocol_draft.json",
                               "sha256": pc.sha256_file(pc.PROTOCOL)},
            "t3_prompts": {"path": "supplementary_2026/t3/t3_prompts_candidate.json",
                           "sha256": pc.sha256_file(T3_PROMPTS)},
            "t1_cases": {"path": "supplementary_2026/t1/cases_T1.json",
                         "sha256": pc.sha256_file(pc.T1_CASES)},
            "t2_pool": {"path": "supplementary_2026/t2/candidates_T2.json",
                        "sha256": pc.sha256_file(pc.T2_POOL)},
            "t2_selection": {"path": "supplementary_2026/g4/round2/g4_report_round2.json",
                             "sha256": pc.sha256_file(pc.G4_ROUND2)},
            "t3_cases": {"path": "supplementary_2026/t3/cases_T3.json",
                         "sha256": pc.sha256_file(pc.T3_CASES)},
            "endpoints": {"path": "supplementary_2026/config/model_endpoints.json",
                          "sha256": pc.sha256_file(pc.ENDPOINTS)},
        },
        "jobs": {
            "path": "supplementary_2026/formal/jobs.jsonl",
            "sha256": pc.sha256_file(JOBS),
            "bytes": JOBS.stat().st_size,
            "lines": lines_written,
        },
        "excluded_models": REMOVED,
        "tier_B_seed": seed_info,
        "ordering": "model name, then family T1/T2/T3, then the frozen bank order of "
                    "the task, then condition, policy, mode, repeat",
        "task_selection": {
            "T1": "every task in cases_T1.json (100 tasks, both conditions)",
            "T2": "the 100 tasks selected by G4 round 2, both conditions",
            "T3": "t3-000..t3-099, both conditions; t3-100/t3-101 are the reserved "
                  "pilot tasks and are excluded",
            "tier_B_tasks": "the frozen protocol fixes the count (base_tasks 50) but "
                            "not the identities; tier B takes a fixed-seed random sample "
                            "of 50 tasks per family (A-11)",
            "tier_B_seed": seed_info,
            "tier_B_sampled_task_ids": tier_b_sampled,
        },
        "counts_by_model": counts,
        "totals": {"foreign": foreign, "volcano": volcano, "all": foreign + volcano},
        "cross_check": {
            "per_model_expected_from": "pilot/budget_recompute.json full_run calls",
            "per_model_mismatches": mismatches,
            "totals_expected_from": "protocol.json budget.formal_run_calls",
            "totals": total_checks,
            "totals_mismatches": total_mismatches,
            "status": "pass" if not mismatches and not total_mismatches else "fail",
        },
        "reconciliation_of_the_foreign_total": {
            "foreign_if_every_A_tier_foreign_model_ran_three_modes": 25200,
            "less_claude_haiku_m1_cells": 3600,
            "foreign_total": foreign,
            "why": "tier A runs 'per model support' (frozen tiers.A.modes); A-6a records "
                   "that Anthropic exposes no JSON-mode parameter, so M1 is unsupported "
                   "for the three Claude models. Claude Haiku therefore runs two modes "
                   "(7,200 calls) instead of three (10,800). Tier B is M0 + M2 by "
                   "definition, so its 1,200 calls per model are unaffected.",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")

    print(json.dumps({"jobs": manifest["jobs"], "totals": manifest["totals"],
                      "cross_check": manifest["cross_check"]["status"]},
                     ensure_ascii=False, indent=1))
    return 0 if manifest["cross_check"]["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())

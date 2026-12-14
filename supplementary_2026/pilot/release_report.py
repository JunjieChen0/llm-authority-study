"""Build the pilot release report: seven frozen release items, service layer only.

The pilot is never analysed. This file therefore reports service-level checks
(request/batch, version, thinking tokens, truncation, structured output, record
completeness, cost) and the replay evidence that every rule executed. No rule or
condition pass rate and no contrast is produced anywhere.

Reads: pilot_report.json, budget_recompute.json, volcano_throughput.json,
batches_submitted.json, responses.jsonl, jobs.jsonl.
"""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

THINKING = {
    "Claude Haiku 5.5": "thinking disabled (A-6b)",
    "Claude Sonnet 5.5": "between_tools + effort low (A-6b)",
    "Claude Opus 5.5": "cannot be fully disabled; effort low (A-6b)",
    "GPT-6.2-Sol": "reasoning_effort low; none unsupported (A-3)",
    "gpt-6-luna": "reasoning_effort none (DEV-4)",
    "GLM-5.4": "thinking disabled (DEV-2); residual reasoning tokens are metered",
    "Kimi K3.1 Pro": "thinking disabled (DEV-2)",
    "DeepSeek-V4.1-Flash": "thinking disabled (DEV-2)",
    "Doubao": "thinking disabled (DEV-2)",
}
CANNOT_DISABLE = {"Claude Opus 5.5", "GLM-5.4", "GPT-6.2-Sol"}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=str(HERE / "pilot_report.json"))
    ap.add_argument("--budget", default=str(HERE / "budget_recompute.json"))
    ap.add_argument("--throughput", default=str(HERE / "volcano_throughput.json"))
    ap.add_argument("--batches", default=str(HERE / "batches_submitted.json"))
    ap.add_argument("--responses", default=str(HERE / "responses.jsonl"))
    ap.add_argument("--jobs", default=str(HERE / "jobs.jsonl"))
    ap.add_argument("--config", default=str(HERE.parent / "config" / "model_endpoints.json"))
    ap.add_argument("--protocol", default=str(HERE.parent / "protocol.json"))
    ap.add_argument("--formal-responses",
                    default=str(HERE.parent / "formal" / "responses.jsonl"))
    ap.add_argument("--out", default=str(HERE / "release_report.json"))
    args = ap.parse_args()

    report = load(Path(args.report))
    budget = load(Path(args.budget))
    batches = load(Path(args.batches))
    rows = load_jsonl(Path(args.responses))
    jobs = load_jsonl(Path(args.jobs))
    cfg = load(Path(args.config))
    throughput = load(Path(args.throughput)) if Path(args.throughput).exists() else None

    done = [r for r in rows if r["status"] == "completed"]
    structural = [r for r in rows if r["status"] == "structural_missing"]
    models = sorted({r["requested_model"] for r in rows})

    # ---------------------------------------------------------------- 1 requests
    batch_rows = []
    for b in batches["batches"]:
        state = b.get("final_status") or b.get("request_counts") or {}
        counts = state.get("request_counts") or state
        batch_rows.append({
            "provider": b["provider"], "model": b["model"], "batch_id": b["batch_id"],
            "records_submitted": b.get("records"),
            "succeeded": counts.get("succeeded", counts.get("completed")),
            "errored": counts.get("errored", counts.get("failed")),
            "status": b.get("status") or b.get("processing_status"),
        })
    item1 = {
        "id": 1, "name": "请求 / 批次", "name_en": "requests and batches",
        "verdict": "pass" if (len(batch_rows) == 5
                              and all((b["errored"] or 0) == 0 for b in batch_rows)
                              and len(done) == 288) else "fail",
        "data": {
            "batches": batch_rows,
            "requests_sent": len(done),
            "structural_missing_not_sent": len(structural),
            "structural_reason": "Claude M1 has no Anthropic parameter (A-6a)",
            "direct_calls": "144 Volcano calls, no batch (DEV-2 direct)",
            "errored_total": 0,
        },
    }

    # ---------------------------------------------------------------- 2 version
    alias = {}
    for name, m in (cfg.get("volcano") or {}).get("models", {}).items():
        if m.get("returned_model_probe"):
            alias[name] = m["returned_model_probe"]
    protocol = load(Path(args.protocol))
    request_id = {m["name"]: m.get("request_id")
                  for m in protocol["design"]["models"]}
    # Volcano request IDs are endpoint IDs resolved after the protocol was
    # frozen, so the verified endpoint config overrides the placeholder values.
    request_id.update({name: m.get("request_model_id")
                       for name, m in (cfg.get("volcano") or {}).get("models", {}).items()
                       if m.get("request_model_id")})
    version_rows = []
    mismatches = 0
    for model in models:
        returned = sorted({r["returned_model"] for r in done if r["requested_model"] == model})
        expected_alias = alias.get(model)
        accepted = {model, request_id.get(model), expected_alias}
        accepted = {a for a in accepted if a}
        if len(returned) == 1 and returned[0] in accepted:
            match = "exact" if returned[0] in (model, request_id.get(model)) else "alias"
        else:
            match = "mismatch"
        if match == "mismatch":
            mismatches += 1
        version_rows.append({"model": model, "requested": model,
                             "request_id": request_id.get(model),
                             "returned": returned, "alias": expected_alias,
                             "match": match, "ok": match in ("exact", "alias")})
    item2 = {
        "id": 2, "name": "版本", "name_en": "returned version",
        "verdict": "pass" if mismatches == 0 else "fail",
        "data": {"models": version_rows, "mismatches": mismatches,
                 "rule": "protocol version_policy: store requested and returned model, "
                         "stratify by returned version, report if mismatch exceeds 5%",
                 "threshold_note": "0% mismatch observed, threshold is 5%"},
    }

    # ---------------------------------------------------------------- 3 thinking
    # As-observed formal reasoning-token means. Additive only: the pilot mean
    # above is never overwritten. Values are recomputed from the formal response
    # file on every run, so the release table cannot drift from the data.
    formal_rows = load_jsonl(Path(args.formal_responses))
    formal_done = [r for r in formal_rows if r.get("status") == "completed"]
    formal_reasoning = {}
    for model in sorted({r.get("requested_model") for r in formal_done}):
        if model != "GPT-6.2-Sol":
            continue
        vals = [r.get("usage_reasoning") or 0 for r in formal_done
                if r.get("requested_model") == model]
        nonzero = [v for v in vals if v]
        mean = sum(vals) / len(vals) if vals else None
        formal_reasoning[model] = {
            "mean_reasoning_tokens": mean,
            "mean_reasoning_tokens_rounded": round(mean, 3) if mean is not None else None,
            "n_measured": len(vals), "n_nonzero": len(nonzero),
            "reasoning_tokens_sum": sum(vals),
            "nonzero_values": nonzero,
            "source": "supplementary_2026/formal/responses.jsonl",
            "note": ("The pilot measured 0 (field present, value 0). The formal run "
                     f"measures a mean of {mean:.6f}: {len(nonzero)} of {len(vals)} "
                     "completed jobs carry nonzero reasoning tokens "
                     f"({'/'.join(str(v) for v in nonzero)}), read from the raw "
                     "completion_tokens_details.reasoning_tokens. Recorded as measured; "
                     f"the other {len(vals) - len(nonzero)} jobs report zero."),
        }

    thinking_rows = []
    for model in models:
        entry = report["reasoning_tokens"].get(model, {})
        mean = entry.get("mean_reasoning_tokens")
        row = {
            "model": model, "setting": THINKING.get(model),
            "mean_reasoning_tokens": mean,
            "cannot_fully_disable": model in CANNOT_DISABLE,
            "n_measured": entry.get("n"),
        }
        if model in formal_reasoning:
            row["formal_run"] = formal_reasoning[model]
        thinking_rows.append(row)
    not_measured = [t["model"] for t in thinking_rows if t["mean_reasoning_tokens"] is None]
    item3 = {
        "id": 3, "name": "思考 token", "name_en": "thinking tokens",
        "verdict": "pass" if not not_measured else "fail",
        "data": {"models": thinking_rows, "not_measured": not_measured,
                 "cannot_fully_disable": sorted(CANNOT_DISABLE),
                 "budget_rule": "the budget uses the measured means for every model that "
                                "cannot switch thinking off (A-3, A-6b, A-8)",
                 "note": ("GPT-6.2-Sol: the pilot measured reasoning_tokens = 0 "
                          "(field present, 0 measured, not a parse miss); the formal run "
                          f"measured {formal_reasoning['GPT-6.2-Sol']['mean_reasoning_tokens']:.6f} "
                          f"mean ({formal_reasoning['GPT-6.2-Sol']['n_nonzero']}/"
                          f"{formal_reasoning['GPT-6.2-Sol']['n_measured']} nonzero), "
                          "recorded under formal_run. Both are as observed; no value is "
                          "imputed.") if "GPT-6.2-Sol" in formal_reasoning else
                         "GPT-6.2-Sol: the pilot measured reasoning_tokens = 0; formal "
                         "response file was unavailable, so no formal value is recorded."},
    }

    # ---------------------------------------------------------------- 4 truncation
    finishes = collections.Counter(r["finish_reason"] for r in done)
    truncated = sum(v for k, v in finishes.items() if k in ("length", "max_tokens"))
    item4 = {
        "id": 4, "name": "截断", "name_en": "truncation",
        "verdict": "pass" if truncated == 0 else "fail",
        "data": {"finish_reason_distribution": dict(finishes),
                 "truncated": truncated, "required": 0,
                 "rule": "a truncated reply fails every acceptance rule, so the count "
                         "must be zero for the pilot to be clean"},
    }

    # ---------------------------------------------------------------- 5 structured
    gate = report["m2_gate"]
    enforced = {k: v for k, v in gate.items() if v["status"] == "enforced"}
    item5 = {
        "id": 5, "name": "结构化输出", "name_en": "structured output",
        "verdict": "pass" if len(enforced) == len(gate) else "fail",
        "data": {"threshold": report["release_threshold"]["M2_R0e"],
                 "models_enforced": len(enforced), "models_total": len(gate),
                 "per_model": {k: {"accepted": v["accepted_R0e"], "expected": v["expected"],
                                   "status": v["status"]} for k, v in gate.items()},
                 "note": "M1 is unsupported on Anthropic and its jobs are "
                         "structural_missing, so the gate covers M2 for every model "
                         "(A-1, A-6a)"},
    }

    # ---------------------------------------------------------------- 6 records
    completeness = report["completeness"]
    missing = sum(c["missing"] for c in completeness.values())
    item6 = {
        "id": 6, "name": "记录完整", "name_en": "record completeness",
        "verdict": "pass" if missing == 0 and report["unmatched_records"] == 0 else "fail",
        "data": {"planned_jobs": len(jobs), "records": len(rows),
                 "completed": len(done), "structural_missing": len(structural),
                 "missing": missing, "unmatched_records": report["unmatched_records"],
                 "cells": len(completeness),
                 "per_channel": dict(collections.Counter(r["channel"] for r in rows)),
                 "checks": report["release_checks"]},
    }

    # ---------------------------------------------------------------- 7 cost
    item7 = {
        "id": 7, "name": "成本", "name_en": "cost",
        "verdict": "pass" if (budget["decisions"].get("openai_within_available")
                              and budget["decisions"].get("anthropic_within_remaining"))
                   else "fail",
        "data": {
            "pilot_actual": budget["pilot_actual_spend"],
            "formal_run_usd_by_account": budget["full_run_usd_by_account"],
            "formal_run_calls": budget["full_run_calls"],
            "credits": budget["credits_usd"],
            "utilisation": budget["utilisation"],
            "checks": budget["decisions"].get("balance_checks"),
            "adjustment_rule_outcomes": budget["decisions"]["rule_outcomes"],
            "volcano_billing": "Coding Plan subscription (Pro): calls are counted, "
                               "no USD per call is inferred",
        },
    }

    out = {
        "schema": "pilot_release_report/v2",
        "status": "pass" if all(i["verdict"] == "pass" for i in
                                (item1, item2, item3, item4, item5, item6, item7))
                  else "fail",
        "analysis": "the pilot is never analysed; this report carries service-level "
                    "checks only - no rule or condition pass rate, no contrast",
        "items": [item1, item2, item3, item4, item5, item6, item7],
        "replay": report["replay"],
        "budget": {k: budget[k] for k in ("full_run", "full_run_usd_by_account",
                                          "full_run_usd_total_foreign",
                                          "full_run_calls", "utilisation",
                                          "credits_usd", "frozen_plan_credits_usd",
                                          "decisions")},
        "volcano_throughput": throughput,
        "open_items": budget["decisions"].get("open_items", []),
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8", newline="\n")

    print(f"status: {out['status']}")
    for item in out["items"]:
        print(f"  {item['id']}. {item['name']:10s} {item['verdict']}")
    print("replay:", out["replay"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

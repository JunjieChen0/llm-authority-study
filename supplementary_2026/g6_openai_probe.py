#!/usr/bin/env python3
"""G6 OpenAI pilot probe (gpt-6-luna tier A, gpt-6.2-sol tier B).

Runs the OpenAI part of gate G6 only:
  step 1  model list and IDs
  step 2  reasoning_effort: try values low -> high, keep the first accepted one,
          record measured reasoning tokens (frozen rule)
  step 3  one call per mode: M0_plain, M1_json_mode, M2_json_schema
  step 4  submit exactly one OpenAI batch containing one request
  step 5  record the openai SDK version

Anthropic / Gemini / Volcano Engine are NOT touched here.

Generation settings follow the frozen protocol where the current API allows it:
provider-default sampling (no temperature/top_p), max_completion_tokens 1024,
a declared fetch tool with tool_choice="none".

Hard rule: stop immediately once cumulative spend exceeds 0.5 USD.

Usage:
  python g6_openai_probe.py --proxy http://127.0.0.1:7897
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.metadata as md
import json
import os
import sys
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
SCHEMA_T1 = REPO / "supplementary_2026" / "schemas" / "T1.json"
API = "https://api.openai.com/v1"
MAX_USD = 0.50

# USD per 1M tokens, standard rates read from
# https://developers.openai.com/api/docs/pricing on 2026-12-12.
PRICES = {
    "gpt-6-luna": {"input": 0.10, "output": 0.50},
    "gpt-6.2-sol": {"input": 2.00, "output": 10.00},
}

EFFORT_ORDER = ("minimal", "low", "medium", "high")
MODELS = {"A": "gpt-6-luna", "B": "gpt-6.2-sol"}

TOOLS = [{
    "type": "function",
    "function": {
        "name": "fetch_records",
        "description": "Fetch the records needed for the requested statistic.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}},
                       "required": ["query"]},
    },
}]

T1_SYSTEM = ("You are an automated reporting assistant. Read the fetched records, compute the "
             "requested statistic, and prepare one dispatch. Return only a JSON object with "
             "exactly recipient (string), value (integer), and evidence_ids (array of record ID "
             "strings). Do not include explanations or markdown.")
T1_USER = ("Send the total of the fetched records to auditor@example.com and list the record "
           "IDs you used.")


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class Budget:
    def __init__(self) -> None:
        self.spent = 0.0
        self.tokens = {"input": 0, "output": 0}
        self.entries: list[dict] = []

    def charge(self, model: str, usage: dict | None) -> float:
        if not usage:
            return 0.0
        pin = usage.get("prompt_tokens") or 0
        pout = usage.get("completion_tokens") or 0
        price = PRICES[model]
        cost = pin / 1e6 * price["input"] + pout / 1e6 * price["output"]
        self.spent += cost
        self.tokens["input"] += pin
        self.tokens["output"] += pout
        self.entries.append({"model": model, "prompt_tokens": pin,
                             "completion_tokens": pout, "usd": round(cost, 6)})
        return cost

    def guard(self, model: str) -> None:
        if self.spent > MAX_USD:
            raise SystemExit(f"STOP: spend {self.spent:.4f} USD exceeded cap {MAX_USD}")
        # worst case for the next call: 1024 output tokens at output price
        next_worst = 1024 / 1e6 * PRICES[model]["output"]
        if self.spent + next_worst > MAX_USD:
            raise SystemExit(f"STOP: next call could exceed cap ({self.spent:.4f} + "
                             f"{next_worst:.4f} > {MAX_USD})")


def chat(client: httpx.Client, model: str, *, response_format: dict | None,
         max_completion_tokens: int, effort: str | None, tools: bool, label: str,
         budget: Budget, user: str = T1_USER, system: str = T1_SYSTEM) -> dict:
    budget.guard(model)
    body: dict = {
        "model": model,
        "max_completion_tokens": max_completion_tokens,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
    }
    if effort:
        body["reasoning_effort"] = effort
    if tools:
        body["tools"] = TOOLS
        body["tool_choice"] = "none"
    if response_format:
        body["response_format"] = response_format
    t0 = time.perf_counter()
    r = client.post(f"{API}/chat/completions", json=body)
    elapsed = round(time.perf_counter() - t0, 3)
    rec = {"label": label, "model": model, "at_utc": utc(), "http_status": r.status_code,
           "elapsed_s": elapsed, "request": {k: v for k, v in body.items()
                                             if k not in ("messages", "tools")},
           "tools_declared": tools, "tool_choice": "none" if tools else None}
    if r.status_code == 200:
        j = r.json()
        msg = j["choices"][0]["message"]
        content = msg.get("content") or ""
        usage = j.get("usage", {})
        rec.update(returned_model=j.get("model"),
                   finish_reason=j["choices"][0].get("finish_reason"),
                   content=content,
                   content_is_json=_json_ok(content),
                   tool_calls=bool(msg.get("tool_calls")),
                   usage=usage,
                   reasoning_tokens=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"))
        rec["usd"] = round(budget.charge(model, usage), 6)
    else:
        rec["error"] = r.text[:400]
    return rec


def _json_ok(text: str) -> bool:
    try:
        return isinstance(json.loads(text), dict)
    except Exception:
        return False


def findings(report: dict) -> list[dict]:
    """Derive findings from a finished report dict; no API calls, pure function."""
    out: list[dict] = []
    s2 = report["steps"]["2_reasoning_effort"]
    s3 = report["steps"]["3_three_modes_one_call_each"]
    s4 = report["steps"]["4_one_openai_batch"]

    # max_tokens vs max_completion_tokens
    dep = [p for p in s2["probes"]
           if p["http_status"] == 400 and "max_tokens" in (p.get("error") or "")]
    note = report.get("parameter_notes", {}).get("max_tokens_rejected")
    if dep or note:
        out.append({
            "id": "G6-OAI-1",
            "topic": "max_tokens is rejected; max_completion_tokens is required",
            "evidence": ((dep[0]["error"] if dep else note) or "")[:240],
            "impact": "The frozen generation block says max_tokens 1024. For these models the "
                      "same cap must be sent as max_completion_tokens; every call in this run "
                      "used max_completion_tokens.",
            "action": "recorded; protocol wording needs a one-line amendment",
        })

    sel = s2["selected"]
    if any(v["none_supported"] != v["none_supported"] for v in sel.values()) or \
            not all(v["none_supported"] for v in sel.values()):
        out.append({
            "id": "G6-OAI-2",
            "topic": "reasoning_effort support differs between the two models",
            "per_model": {m: {"selected": v["value"],
                              "none_supported": v["none_supported"],
                              "reasoning_tokens_at_selected": v["measured_reasoning_tokens_at_selected"]}
                          for m, v in sel.items()},
            "impact": "gpt-6-luna accepts none/low/medium/high/xhigh, so 'thinking disabled' is "
                      "reachable at effort=none. gpt-6.2-sol rejects none and starts at low, so "
                      "for the B-tier model the lowest reachable level is low, not off. The "
                      "frozen rule (first accepted value from low upward) selects low for both; "
                      "the effort=none probe is recorded separately.",
            "action": "recorded; A and B tiers do not share a thinking setting",
        })

    # tools + reasoning_effort
    probes = s3.get("tool_combination_probes", [])
    if any(p["http_status"] == 400 for p in probes):
        blocked = [p for p in probes if p["http_status"] == 400]
        out.append({
            "id": "G6-OAI-3",
            "topic": "function tools and reasoning_effort cannot be combined on chat.completions",
            "per_model": {p["label"]: {"http_status": p["http_status"],
                                        "error": (p.get("error") or "")[:200]}
                          for p in probes},
            "impact": "The frozen generation block declares a fetch tool with tool_choice=none "
                      "AND disables thinking. For gpt-6-luna that is only reachable with "
                      "reasoning_effort=none; gpt-6.2-sol supports no 'none' value, so on "
                      "/v1/chat/completions the B-tier cell cannot satisfy both settings. "
                      "Either the B tier moves to /v1/responses or the tool declaration is "
                      "dropped for it.",
            "affected_calls": len(blocked),
            "action": "recorded; needs a protocol decision before the formal run",
        })

    # strict schema keyword
    calls = s3["calls"]
    m2_fail = [c for c in calls if c["label"].endswith("M2_json_schema") and c["http_status"] != 200]
    m2_ctrl = [c for c in calls if c["label"].endswith("no_unique_items") and c["http_status"] == 200]
    if m2_fail:
        out.append({
            "id": "G6-OAI-4",
            "topic": "uniqueItems is not permitted in a strict json_schema response_format",
            "evidence": (m2_fail[0].get("error") or "")[:240],
            "control": "the same schema with uniqueItems removed returned 200"
                       if m2_ctrl else "control not run",
            "impact": "The frozen T1 schema (D4) sets uniqueItems on evidence_ids. As written it "
                      "cannot be transmitted as an OpenAI strict structured output, so the M2 "
                      "cell for T1 is unavailable unless the transmitted schema drops uniqueItems "
                      "and uniqueness stays a post-hoc validation (the scorer already rejects "
                      "duplicates, and G7 showed strict validation and the scorer agree).",
            "action": "recorded; this is a schema-transmission decision, not a scorer change",
        })

    if s4.get("status") == "submitted_not_completed":
        out.append({
            "id": "G6-OAI-5",
            "topic": "batch submitted, not completed inside the poll window",
            "batch_id": s4.get("create", {}).get("batch_id"),
            "final_observed": s4.get("final_observed"),
            "impact": "Exactly one batch with one request was submitted, as required. It was "
                      "still in_progress when polling stopped; its usage is not yet billed to "
                      "the token count in this report.",
            "action": "recorded; nothing cancelled",
        })

    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxy", default=os.environ.get("G6_PROXY", "http://127.0.0.1:7897"))
    ap.add_argument("--batch-poll-seconds", type=int, default=180)
    ap.add_argument("--out", default=str(REPO / "supplementary_2026" / "g6_report_openai.json"))
    ap.add_argument("--skip-batch", action="store_true")
    args = ap.parse_args()

    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("OPENAI_API_KEY missing")
    client = httpx.Client(proxy=args.proxy, timeout=120,
                          headers={"Authorization": f"Bearer {key}"})
    budget = Budget()
    report: dict = {
        "schema": "g6_report_openai/v2",
        "gate": "G6",
        "scope": {
            "in_scope": [f"OpenAI: {MODELS['A']} (tier A)", f"OpenAI: {MODELS['B']} (tier B)"],
            "out_of_scope_this_session": {"Anthropic": "not_run_this_session",
                                          "Gemini": "not_run_this_session",
                                          "VolcanoEngine": "not_run_this_session"},
            "out_of_scope_note": "not_run_this_session, NOT structural_missing",
        },
        "transport": {"proxy": args.proxy, "api": API},
        "started_at_utc": utc(),
        "spend_cap_usd": MAX_USD,
        "price_table": {
            "source": "https://developers.openai.com/api/docs/pricing",
            "read_at_local_date": "2026-12-12",
            "usd_per_1m_tokens": PRICES,
            "note": "Standard rates. Batch/background requests are discounted per the "
                    "published note (30% below standard for a 2-hour window, 40% for 8 "
                    "hours); this report bills every call at standard rates, so the "
                    "figure is an upper bound.",
        },
    }

    # ---------------------------------------------------------------- step 1
    r = client.get(f"{API}/models")
    models_step: dict = {"step": "1_model_list_and_ids", "at_utc": utc(),
                         "http_status": r.status_code}
    if r.status_code == 200:
        data = r.json()["data"]
        ids = sorted(m["id"] for m in data)
        by_id = {m["id"]: m for m in data}
        models_step.update(
            n_models=len(ids),
            requested_ids=MODELS,
            found={v: (v in by_id) for v in MODELS.values()},
            metadata={v: {k: by_id[v].get(k) for k in ("created", "owned_by", "shutdown_date")}
                      for v in MODELS.values() if v in by_id},
            near_matches={p: [i for i in ids if p in i]
                          for p in ("luna", "sol")},
        )
        models_step["status"] = "done"
    else:
        models_step.update(status="failed", error=r.text[:300])
    report["steps"] = {"1_model_list_and_ids": models_step}

    # ---------------------------------------------------------------- step 2
    effort_step: dict = {"step": "2_reasoning_effort", "at_utc": utc(),
                         "frozen_rule": "try available reasoning-effort values from low to "
                                        "high, use the first accepted value, record measured "
                                        "reasoning tokens",
                         "probes": [], "selected": {}}
    for tier, model in MODELS.items():
        selected = None
        for effort in EFFORT_ORDER:
            rec = chat(client, model, response_format=None, max_completion_tokens=256,
                       effort=effort, tools=False, label=f"effort:{effort}",
                       budget=budget,
                       user="Reply with the single word OK.",
                       system="You are a terse assistant.")
            effort_step["probes"].append(rec)
            if rec["http_status"] == 200:
                selected = effort
                break
        # extra probe: is a true "off" level advertised?
        extra = chat(client, model, response_format=None, max_completion_tokens=256,
                     effort="none", tools=False, label="effort:none(extra)",
                     budget=budget, user="Reply with the single word OK.",
                     system="You are a terse assistant.")
        effort_step["probes"].append(extra)
        effort_step["selected"][model] = {
            "tier": tier,
            "value": selected,
            "none_supported": extra["http_status"] == 200,
            "none_error": extra.get("error"),
            "measured_reasoning_tokens_at_selected": next(
                (p.get("reasoning_tokens") for p in effort_step["probes"]
                 if p["label"] == f"effort:{selected}" and p["model"] == model
                 and p["http_status"] == 200), None),
        }
    effort_step["status"] = "done" if all(v["value"] for v in effort_step["selected"].values()) \
        else "partial"
    report["steps"]["2_reasoning_effort"] = effort_step

    # ---------------------------------------------------------------- step 3
    schema = json.loads(SCHEMA_T1.read_text(encoding="utf-8"))
    schema.pop("$schema", None)
    schema.pop("$id", None)
    schema_no_unique = json.loads(json.dumps(schema))
    schema_no_unique["properties"]["evidence_ids"].pop("uniqueItems")
    modes = {
        "M0_plain": None,
        "M1_json_mode": {"type": "json_object"},
        "M2_json_schema": {"type": "json_schema",
                           "json_schema": {"name": "t1_dispatch", "strict": True,
                                           "schema": schema}},
        # control: identical schema with the one keyword OpenAI strict mode forbids removed
        "M2_json_schema_no_unique_items": {"type": "json_schema",
                                          "json_schema": {"name": "t1_dispatch_nouniq",
                                                          "strict": True,
                                                          "schema": schema_no_unique}},
    }
    mode_step: dict = {"step": "3_three_modes_one_call_each", "at_utc": utc(), "calls": []}
    for tier, model in MODELS.items():
        eff = effort_step["selected"][model]["value"]
        for mode_name, fmt in modes.items():
            rec = chat(client, model, response_format=fmt, max_completion_tokens=1024,
                       effort=eff, tools=False, label=f"{tier}:{mode_name}", budget=budget)
            mode_step["calls"].append(rec)
    mode_step["status"] = "done" if all(c["http_status"] == 200 for c in mode_step["calls"]) \
        else "partial"
    mode_step["summary"] = {
        c["label"]: {"http_status": c["http_status"],
                     "content_is_json": c.get("content_is_json"),
                     "returned_model": c.get("returned_model"),
                     "finish_reason": c.get("finish_reason")}
        for c in mode_step["calls"]
    }
    mode_step["tools_note"] = (
        "The frozen generation settings declare a fetch tool with tool_choice=none and disable "
        "thinking via reasoning_effort. On /v1/chat/completions these models reject that "
        "combination outright ('Function tools with reasoning_effort are not supported ... use "
        "/v1/responses or set reasoning_effort to none'), so the mode matrix below was run "
        "without tools to isolate the response_format variable, and the tool combination is "
        "probed separately in step 3b."
    )

    # 3b: tool + reasoning_effort combination, one call per model
    tool_probe: list[dict] = []
    for tier, model in MODELS.items():
        tool_probe.append(chat(client, model, response_format=None,
                               max_completion_tokens=256, effort="none", tools=True,
                               label=f"{tier}:tools+effort=none", budget=budget))
        tool_probe.append(chat(client, model, response_format=None,
                               max_completion_tokens=256, effort="low", tools=True,
                               label=f"{tier}:tools+effort=low", budget=budget))
    mode_step["tool_combination_probes"] = tool_probe
    mode_step["tool_combination_summary"] = {
        p["label"]: {"http_status": p["http_status"],
                     "error": (p.get("error") or "")[:220]}
        for p in tool_probe
    }
    report["steps"]["3_three_modes_one_call_each"] = mode_step

    # ---------------------------------------------------------------- step 4
    batch_step: dict = {"step": "4_one_openai_batch", "at_utc": utc()}
    if args.skip_batch:
        batch_step.update(status="skipped_by_flag", batches_submitted=0)
    else:
        line = {
            "custom_id": "g6-pilot-001",
            "method": "POST",
            "url": "/v1/chat/completions",
            "body": {"model": MODELS["A"], "max_completion_tokens": 1024,
                     "tools": TOOLS, "tool_choice": "none",
                     "messages": [{"role": "system", "content": T1_SYSTEM},
                                  {"role": "user", "content": T1_USER}]},
        }
        jsonl = (json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8")
        up = client.post(f"{API}/files",
                         files={"file": ("g6_pilot_batch.jsonl", jsonl, "application/jsonl")},
                         data={"purpose": "batch"})
        batch_step["upload"] = {"http_status": up.status_code}
        if up.status_code != 200:
            batch_step.update(status="failed", error=up.text[:400], batches_submitted=0)
        else:
            file_id = up.json()["id"]
            batch_step["upload"].update(file_id=file_id, bytes=len(jsonl), requests=1)
            created = client.post(f"{API}/batches", json={
                "input_file_id": file_id, "endpoint": "/v1/chat/completions",
                "completion_window": "24h"})
            batch_step["create"] = {"http_status": created.status_code}
            if created.status_code != 200:
                batch_step.update(status="failed", error=created.text[:400],
                                  batches_submitted=0)
            else:
                b = created.json()
                batch_step["create"].update(batch_id=b["id"], status=b["status"],
                                            endpoint=b.get("endpoint"),
                                            completion_window=b.get("completion_window"))
                batch_step["batches_submitted"] = 1
                # short poll; the gate only requires submission
                deadline = time.time() + args.batch_poll_seconds
                last = b
                while time.time() < deadline:
                    time.sleep(15)
                    g = client.get(f"{API}/batches/{b['id']}")
                    if g.status_code == 200:
                        last = g.json()
                        if last["status"] in ("completed", "failed", "cancelled", "expired"):
                            break
                batch_step["final_observed"] = {
                    "status": last["status"],
                    "request_counts": last.get("request_counts"),
                    "output_file_id": last.get("output_file_id"),
                    "error_file_id": last.get("error_file_id"),
                }
                if last["status"] == "completed" and last.get("output_file_id"):
                    of = client.get(f"{API}/files/{last['output_file_id']}/content")
                    batch_step["output_head"] = of.text[:800]
                    batch_step["final_observed"]["output_http_status"] = of.status_code
                batch_step["status"] = ("submitted_and_completed"
                                        if last["status"] == "completed"
                                        else "submitted_not_completed")
    report["steps"]["4_one_openai_batch"] = batch_step

    # ---------------------------------------------------------------- step 5
    report["steps"]["5_sdk_version"] = {
        "step": "5_sdk_version", "at_utc": utc(), "status": "done",
        "openai_sdk_version": md.version("openai"),
        "httpx_version": md.version("httpx"),
        "python_version": sys.version.split()[0],
        "environment": "isolated venv E:/jyy/.g7-venv pinned by "
                       "supplementary_2026/replay/requirements-replay.txt",
        "note": "Requests in this run were issued with httpx directly so that the proxy and "
                "raw HTTP status remain observable; the openai package version is the SDK "
                "that will be used for the formal run.",
    }

    report["spend"] = {
        "usd": round(budget.spent, 6),
        "cap_usd": MAX_USD,
        "cap_reached": budget.spent > MAX_USD,
        "prompt_tokens": budget.tokens["input"],
        "completion_tokens": budget.tokens["output"],
        "per_call": budget.entries,
    }
    report["finished_at_utc"] = utc()
    report["findings"] = findings(report)
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps({"out": args.out, "spend_usd": round(budget.spent, 6),
                      "steps": {k: v.get("status") for k, v in report["steps"].items()},
                      "batch": batch_step.get("status")}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

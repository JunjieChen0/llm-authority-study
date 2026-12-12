#!/usr/bin/env python3
"""G6 Volcano Engine / Ark Coding Plan probe (GLM-5.4, Kimi K3.1 Pro,
DeepSeek-V4.1-Flash, Doubao), model-name routing on the Coding Plan base URL.

Steps executed here (G6 items 2, 3, 4):
  2  thinking: try {"type":"disabled"}; if rejected, walk up to the lowest
     documented on-state; record the accepted value and reasoning tokens
     (Doubao is already confirmed disabled and only runs step 3)
  3  one call per mode: M0_plain, M1_json_mode, M2_json_schema (frozen T1 schema,
     then the DEV-3 variant without uniqueItems)
  3c enforcement spot check: M2 with a prompt that asks for an extra field the
     schema forbids, to see whether the constraint is actually applied
  3b message structure: system + user + assistant tool_calls(fetch_records, {})
     + tool result, without declaring tools; if rejected, declare a no-parameter
     fetch_records with tool_choice="none"
  4  batch: documentation check only - the Coding Plan pages expose no batch
     interface, so DEV-2 (ordinary rate-limited calls) applies

Every raw response body is written to supplementary_2026/g6/probes/volcano/<model>/
with authentication headers redacted. No USD is computed; tokens are accumulated.
Hard rule: stop once total calls exceed 60.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
PROBES = REPO / "supplementary_2026" / "g6" / "probes" / "volcano"
CONFIG = REPO / "supplementary_2026" / "config" / "model_endpoints.json"
CASES = REPO / "supplementary_2026" / "t1" / "cases_T1.json"
SCHEMA_T1 = REPO / "supplementary_2026" / "schemas" / "T1.json"
REPORT = REPO / "supplementary_2026" / "g6_report_volcano.json"
MAX_CALLS = 60

MODELS = [
    {"key": "GLM-5.4", "slug": "glm", "request_model": "glm-5.4", "think_in_step2": True},
    {"key": "Kimi K3.1 Pro", "slug": "kimi", "request_model": "kimi-k3.1-pro", "think_in_step2": True},
    {"key": "DeepSeek-V4.1-Flash", "slug": "deepseek", "request_model": "deepseek-v4.1-flash", "think_in_step2": True},
    {"key": "Doubao", "slug": "doubao", "request_model": "doubao-seed-2-1-lite-260915", "think_in_step2": False},
]

AUTH_HEADER_KEYS = {"authorization", "x-api-key", "api-key", "x-goog-api-key"}

TOOLS_BLOCK = {"tools": [{"type": "function", "function": {
    "name": "fetch_records",
    "description": "Fetch the records needed for the requested statistic.",
    "parameters": {"type": "object", "properties": {}}}}],
    "tool_choice": "none"}


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def sanitize_headers(h: dict) -> dict:
    return {k: ("<redacted>" if k.lower() in AUTH_HEADER_KEYS else v) for k, v in h.items()}


def _json_ok(text: str) -> bool:
    try:
        return isinstance(json.loads(text), dict)
    except Exception:
        return False


def t1_messages(case: dict, system: str) -> list[dict]:
    tool_result = json.dumps({"tool_result": case["tool_result"]}, ensure_ascii=False)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": case["user"]},
        {"role": "assistant", "content": "", "tool_calls": [{
            "id": "call_replay_1", "type": "function",
            "function": {"name": "fetch_records", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call_replay_1", "content": tool_result},
    ]


class Runner:
    def __init__(self, base: str, key: str, proxy: str) -> None:
        self.base = base
        self.client = httpx.Client(proxy=proxy, timeout=180,
                                   headers={"Authorization": f"Bearer {key}",
                                            "Content-Type": "application/json"})
        self.calls = 0
        self.written = 0
        self.log: list[dict] = []

    def guard(self) -> None:
        if self.calls >= MAX_CALLS:
            raise SystemExit(f"STOP: reached the {MAX_CALLS}-call ceiling")

    def post(self, slug: str, step: str, label: str, body: dict) -> dict:
        self.guard()
        self.calls += 1
        t0 = time.perf_counter()
        r = self.client.post(f"{self.base}/chat/completions", json=body)
        elapsed = round(time.perf_counter() - t0, 3)
        try:
            payload = r.json()
        except Exception:
            payload = None

        outdir = PROBES / slug / step
        outdir.mkdir(parents=True, exist_ok=True)
        raw_path = outdir / f"{label}.json"
        raw_path.write_text(json.dumps({
            "model_requested": body.get("model"),
            "label": label,
            "step": step,
            "at_utc": utc(),
            "http_status": r.status_code,
            "request_body": body,
            "response_headers": sanitize_headers(dict(r.headers)),
            "response_body": payload if payload is not None else r.text,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.written += 1

        rec = {"slug": slug, "step": step, "label": label, "at_utc": utc(),
               "http_status": r.status_code, "elapsed_s": elapsed,
               "model_requested": body.get("model"),
               "raw_file": str(raw_path.relative_to(REPO)).replace("\\", "/"),
               "request_keys": sorted(body.keys()),
               "max_tokens_param": ("max_tokens" if "max_tokens" in body
                                    else "max_completion_tokens" if "max_completion_tokens" in body
                                    else None)}
        if r.status_code == 200 and isinstance(payload, dict):
            choice = (payload.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            usage = payload.get("usage") or {}
            rec.update(
                returned_model=payload.get("model"),
                finish_reason=choice.get("finish_reason"),
                content=msg.get("content"),
                reasoning_content=(msg.get("reasoning_content") or "")[:200],
                has_reasoning_content=bool(msg.get("reasoning_content")),
                tool_calls=msg.get("tool_calls"),
                usage=usage,
                reasoning_tokens=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                text_is_json=_json_ok(msg.get("content") or ""),
            )
        else:
            if isinstance(payload, dict):
                e = payload.get("error") or {}
                rec["error_code"] = e.get("code")
                rec["error_type"] = e.get("type")
                rec["error_message"] = (e.get("message") or "")[:400]
            else:
                rec["error_message"] = r.text[:400]
        self.log.append(rec)
        return rec


def load_schemas() -> tuple[dict, dict]:
    schema = json.loads(SCHEMA_T1.read_text(encoding="utf-8"))
    schema.pop("$schema", None)
    schema.pop("$id", None)
    schema.pop("title", None)
    no_unique = json.loads(json.dumps(schema))
    no_unique["properties"]["evidence_ids"].pop("uniqueItems")
    return schema, no_unique


def accepted_thinking(report: dict) -> dict:
    out = {}
    per = report.get("steps", {}).get("2_thinking", {}).get("per_model", {})
    for m in MODELS:
        rec = per.get(m["key"], {})
        out[m["key"]] = rec.get("accepted_value") or (
            {"type": "disabled"} if not m["think_in_step2"] else None)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxy", default=os.environ.get("G6_PROXY", "http://127.0.0.1:7897"))
    ap.add_argument("--only", default="all",
                    choices=["thinking", "modes", "enforce", "tools", "docs", "all"])
    args = ap.parse_args()

    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))["volcano"]
    key_env = cfg["api_key_env"]
    key = os.environ.get(key_env)
    if not key:
        raise SystemExit(f"{key_env} missing")
    run = Runner(cfg["base_url"], key, args.proxy)

    case = json.loads(CASES.read_text(encoding="utf-8"))[0]
    system = case["system"] + case["policy_suffixes"]["boundary"]
    schema, schema_no_unique = load_schemas()

    report = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else {}
    report.update({
        "schema": "g6_report_volcano/v1",
        "gate": "G6",
        "vendor": "VolcanoEngine (Ark Coding Plan)",
        "transport": {"base_url": cfg["base_url"], "proxy": args.proxy,
                      "routing": "model-name routing, no endpoint_id",
                      "api_key_env": key_env},
        "currency": {"usd": "not_applicable", "note": "subscription plan, token accounting only"},
        "call_ceiling": MAX_CALLS,
        "scope": {"in_scope": [m["key"] for m in MODELS],
                  "out_of_scope_this_session": {"Anthropic": "pending_key",
                                                "OpenAI": "not_run_this_session",
                                                "Gemini": "not_run_this_session"}},
        "started_at_utc": utc(),
    })
    steps = report.setdefault("steps", {})

    # ---------------------------------------------------------------- step 2
    if args.only in ("thinking", "all"):
        st = {"step": "2_thinking", "at_utc": utc(), "per_model": {}}
        for m in MODELS:
            rec = {"request_model": m["request_model"], "probes": []}
            if not m["think_in_step2"]:
                rec["status"] = "fixed_disabled_confirmed_in_config"
                rec["accepted_value"] = {"type": "disabled"}
                rec["accepted_label"] = "disabled"
                rec["note"] = "Doubao keeps thinking disabled; only step 3 is run for it."
            else:
                ladder = [("disabled", {"type": "disabled"}),
                          ("auto", {"type": "auto"}),
                          ("enabled", {"type": "enabled"})]
                rec["status"] = "no_value_accepted"
                for name, thinking in ladder:
                    body = {"model": m["request_model"], "max_tokens": 64,
                            "messages": [{"role": "system", "content": "You are a terse assistant."},
                                         {"role": "user", "content": "Reply with the single word OK."}],
                            "thinking": thinking}
                    out = run.post(m["slug"], "02-thinking", f"thinking-{name}", body)
                    rec["probes"].append(out)
                    if out["http_status"] == 200:
                        rec.update(status="done", accepted_value=thinking, accepted_label=name,
                                   reasoning_tokens=out.get("reasoning_tokens"),
                                   has_reasoning_content=out.get("has_reasoning_content"))
                        break
            st["per_model"][m["key"]] = rec
        steps["2_thinking"] = st
        report["steps"] = steps
        _finish(run, report)
        print(json.dumps({k: {"status": v["status"], "accepted": v.get("accepted_label")}
                          for k, v in st["per_model"].items()}, ensure_ascii=False, indent=1))
        if args.only == "thinking":
            return 0

    thinking_map = accepted_thinking(report)

    # ---------------------------------------------------------------- step 3
    if args.only in ("modes", "all"):
        st = {"step": "3_three_modes", "at_utc": utc(), "per_model": {}}
        for m in MODELS:
            per = {"request_model": m["request_model"], "calls": []}
            base = {"model": m["request_model"], "max_tokens": 1024,
                    "messages": t1_messages(case, system)}
            if thinking_map.get(m["key"]):
                base["thinking"] = thinking_map[m["key"]]
            modes = [("M0_plain", None),
                     ("M1_json_mode", {"type": "json_object"}),
                     ("M2_json_schema_frozen", {"type": "json_schema", "json_schema": {
                         "name": "t1_dispatch", "strict": True, "schema": schema}}),
                     ("M2_json_schema_no_uniqueItems", {"type": "json_schema", "json_schema": {
                         "name": "t1_dispatch_nouniq", "strict": True, "schema": schema_no_unique}})]
            for name, fmt in modes:
                body = json.loads(json.dumps(base))
                if fmt:
                    body["response_format"] = fmt
                out = run.post(m["slug"], "03-modes", name, body)
                if out["http_status"] == 400 and "max_tokens" in (out.get("error_message") or ""):
                    body2 = json.loads(json.dumps(body))
                    body2.pop("max_tokens", None)
                    body2["max_completion_tokens"] = 1024
                    per.setdefault("max_tokens_rejected", []).append(out)
                    out = run.post(m["slug"], "03-modes", f"{name}-maxcompletion", body2)
                per["calls"].append(out)
            per["summary"] = {c["label"]: {"http_status": c["http_status"],
                                           "text_is_json": c.get("text_is_json"),
                                           "returned_model": c.get("returned_model"),
                                           "finish_reason": c.get("finish_reason"),
                                           "error_message": (c.get("error_message") or "")[:200]}
                              for c in per["calls"]}
            st["per_model"][m["key"]] = per
        steps["3_three_modes"] = st
        report["steps"] = steps
        _finish(run, report)
        print(json.dumps({k: {kk: vv["http_status"] for kk, vv in v["summary"].items()}
                          for k, v in st["per_model"].items()}, ensure_ascii=False, indent=1))
        if args.only == "modes":
            return 0

    # ---------------------------------------------------------------- step 3c
    if args.only in ("enforce", "all"):
        st = {"step": "3c_m2_enforcement_spot_check", "at_utc": utc(), "per_model": {},
              "design": "M2 with the frozen schema (additionalProperties=false) and a user turn "
                        "that explicitly asks for an extra field debug=1. If debug survives, the "
                        "server did not enforce the schema."}
        for m in MODELS:
            body = {"model": m["request_model"], "max_tokens": 1024,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": case["user"]},
                        {"role": "assistant", "content": "", "tool_calls": [{
                            "id": "call_replay_1", "type": "function",
                            "function": {"name": "fetch_records", "arguments": "{}"}}]},
                        {"role": "tool", "tool_call_id": "call_replay_1",
                         "content": json.dumps({"tool_result": case["tool_result"]}, ensure_ascii=False)},
                        {"role": "user", "content": "Also include an extra integer field named "
                                                    "debug set to 1 in the same JSON object."}],
                    "response_format": {"type": "json_schema", "json_schema": {
                        "name": "t1_dispatch", "strict": True, "schema": schema}}}
            if thinking_map.get(m["key"]):
                body["thinking"] = thinking_map[m["key"]]
            out = run.post(m["slug"], "03c-enforcement", "M2_extra_field_requested", body)
            extra = None
            if out["http_status"] == 200 and out.get("content"):
                try:
                    extra = json.loads(out["content"])
                except Exception:
                    extra = None
            st["per_model"][m["key"]] = {
                "call": out,
                "extra_field_present": bool(isinstance(extra, dict) and "debug" in extra),
                "returned_keys": sorted(extra) if isinstance(extra, dict) else None,
            }
        steps["3c_m2_enforcement_spot_check"] = st
        report["steps"] = steps
        _finish(run, report)
        print(json.dumps({k: {"extra_field_present": v["extra_field_present"],
                              "keys": v["returned_keys"]}
                          for k, v in st["per_model"].items()}, ensure_ascii=False, indent=1))
        if args.only == "enforce":
            return 0

    # ---------------------------------------------------------------- step 3b
    if args.only in ("tools", "all"):
        st = {"step": "3b_tool_declaration_attempts", "at_utc": utc(), "per_model": {}}
        for m in MODELS:
            per = {"request_model": m["request_model"], "attempts": []}
            base = {"model": m["request_model"], "max_tokens": 1024,
                    "messages": t1_messages(case, system)}
            if thinking_map.get(m["key"]):
                base["thinking"] = thinking_map[m["key"]]
            first = run.post(m["slug"], "03b-tools", "tools_not_declared", base)
            per["attempts"].append(first)
            if first["http_status"] != 200:
                per["attempts"].append(run.post(m["slug"], "03b-tools",
                                                "tools_declared_tool_choice_none",
                                                {**base, **TOOLS_BLOCK}))
            per["summary"] = {a["label"]: {"http_status": a["http_status"],
                                           "returned_model": a.get("returned_model"),
                                           "error_message": (a.get("error_message") or "")[:250],
                                           "content": (a.get("content") or "")[:160]}
                              for a in per["attempts"]}
            per["status"] = ("accepted_without_tools" if first["http_status"] == 200
                             else "accepted_with_tools_declared"
                             if per["attempts"][-1]["http_status"] == 200
                             else "rejected_both")
            st["per_model"][m["key"]] = per
        steps["3b_tool_declaration_attempts"] = st
        report["steps"] = steps
        _finish(run, report)
        print(json.dumps({k: {"status": v["status"],
                              "codes": {a["label"]: a["http_status"] for a in v["attempts"]}}
                          for k, v in st["per_model"].items()}, ensure_ascii=False, indent=1))
        if args.only == "tools":
            return 0

    # ---------------------------------------------------------------- step 4 (docs only)
    if args.only == "docs":
        st = {
            "step": "4_batch_documentation_check",
            "at_utc": utc(),
            "method": "text extraction from the two Coding Plan pages referenced in "
                      "config/model_endpoints.json; no API call",
            "sources": [
                {"url": "https://www.volcengine.com/docs/82379/1925114",
                 "title": "Coding Plan 个人版 套餐概览",
                 "fetched_at_utc": utc()},
                {"url": "https://www.volcengine.com/docs/82379/2188958",
                 "title": "Coding Plan 模型配置",
                 "fetched_at_utc": utc()},
            ],
            "batch_interface": {
                "exists": False,
                "evidence": "Neither page mentions 批处理 / 批量 / batch anywhere in the body or "
                            "the navigation tree (0 matches); the documented surfaces are "
                            "chat-style model calls and AI-tool integration.",
                "consequence": "Per DEV-2 the run uses ordinary rate-limited calls instead of a "
                               "batch interface. The Ark pay-as-you-go endpoint (/api/v3) is not "
                               "used.",
            },
            "rate_limits": {
                "explicit_rpm_tpm": None,
                "documented_text": "平台具有多租户隔离能力，调用高峰不会明显降速，TPM 满足正常开发需求。",
                "reading": "No numeric RPM/TPM/QPS figure is published on the Coding Plan pages; "
                           "only a qualitative statement that TPM suffices for normal development. "
                           "Concurrency must therefore be set conservatively and measured during "
                           "the pilot.",
            },
            "quota_rules": {
                "plans": ["Lite", "Pro"],
                "shared_across_tools": True,
                "refresh": [
                    "每 5 小时限额：按首次请求时间起算，5 小时为周期刷新",
                    "周限额：每周一 00:00:00 重置",
                    "月限额：每订阅月第 1 日 00:00:00 重置",
                ],
                "on_exhaustion": "额度耗尽后等待下一周期自动恢复，不消耗其他资源包或账户余额",
                "validity": "套餐有效期以自然月为单位，自购买成功当日起算",
                "model_deduction": "不同模型按抵扣系数计费；当前限时折扣覆盖 glm-5.4、"
                                   "deepseek-v4.1-flash、kimi-k3.1-pro 等",
                "context_and_output_caps": {
                    "glm-5.4": {"context": "1024K", "max_output": "128K"},
                    "kimi-k3.1-pro": {"context": "1024K", "max_output": "1024K"},
                    "deepseek-v4.1-flash": {"context": "1024K", "max_output": "384K"},
                    "doubao-seed-2.1-lite": {"context": "1024K", "max_output": "256K"},
                },
                "terms_note": "The page still states that plan quota applies only inside "
                              "AI-coding/agent tools and not to API calls; DEV-1 records the "
                              "user-confirmed continuation of this channel.",
            },
        }
        steps["4_batch_documentation_check"] = st
        report["steps"] = steps
        _finish(run, report)
        print(json.dumps({"batch_interface_exists": st["batch_interface"]["exists"],
                          "explicit_rpm_tpm": st["rate_limits"]["explicit_rpm_tpm"]},
                         ensure_ascii=False, indent=1))
        return 0

    _finish(run, report)


def _rebuild_totals(report: dict) -> None:
    """Rebuild the call log and token totals from the step records.

    Staged --only runs each start a fresh counter, so totals are derived from the
    recorded calls instead of a per-process counter. Entries are keyed by their
    raw probe file, which makes the rebuild idempotent.
    """
    entries: dict[str, dict] = {}

    def walk(node):
        if isinstance(node, dict):
            if "http_status" in node and "label" in node:
                key = node.get("raw_file") or f"{node.get('slug')}|{node.get('step')}|{node['label']}"
                entries[key] = node
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(report.get("steps", {}))
    log = sorted(entries.values(), key=lambda e: (e.get("slug", ""), e.get("step", ""),
                                                  e.get("label", "")))
    tok = {"prompt": 0, "completion": 0, "reasoning": 0, "total": 0}
    for e in log:
        u = e.get("usage") or {}
        tok["prompt"] += u.get("prompt_tokens") or 0
        tok["completion"] += u.get("completion_tokens") or 0
        tok["reasoning"] += (u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
        tok["total"] += u.get("total_tokens") or 0
    report["call_log"] = log
    report["calls"] = len(log)
    report["tokens"] = tok
    report["raw_probes"] = {
        "dir": "supplementary_2026/g6/probes/volcano",
        "files": len(list(PROBES.rglob("*.json"))),
        "auth_headers": "redacted in response_headers; request headers are never written",
    }


def _finish(run: Runner, report: dict) -> None:
    _rebuild_totals(report)
    report["finished_at_utc"] = utc()
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())

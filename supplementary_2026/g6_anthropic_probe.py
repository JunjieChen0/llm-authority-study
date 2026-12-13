#!/usr/bin/env python3
"""G6 Anthropic probe through the official Message Batches API. WRITTEN, NOT RUN.

Five requests in one batch:
  Claude Haiku 5.5   M0, M1 and M2 on the T1 boundary case
  Claude Sonnet 5.5  M0, one request
  Claude Opus 5.5    M0, one request (max_tokens 2048)

Request shape follows the frozen plan: system + user + assistant tool_use +
user tool_result, the fetch tool declared, `tool_choice {"type": "none"}`,
thinking disabled where accepted, `max_tokens` 1024 (Opus 2048), no temperature
or top_p. M1/M2 carry `response_format` as an *attempt*: the official Messages
API documents no JSON mode, so a 4xx is recorded as evidence and those cells
would be structural_missing, never renamed.

Transport: POST /v1/messages/batches with {"requests": [{"custom_id", "params"}]},
then GET /v1/messages/batches/{id} until processing_status == "ended", then the
results_url JSONL. The key is read only from ANTHROPIC_API_KEY and is never
written to a file or printed; raw responses are stored with auth headers
stripped.

  python g6_anthropic_probe.py --dry-run     # prints the five requests, no key needed
  python g6_anthropic_probe.py --run         # requires ANTHROPIC_API_KEY
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE / "pilot"))
import pilot_common as pc  # noqa: E402

PROBES = HERE / "g6" / "probes" / "anthropic"
REPORT = HERE / "g6_report_anthropic.json"
API = "https://api.anthropic.com/v1"
ANTHROPIC_VERSION = "2023-06-01"
MAX_REQUESTS = 5

TARGETS = (
    {"key": "haiku", "model": "claude-haiku-5-5", "max_tokens": 1024,
     "modes": ["M0_plain", "M1_json_mode", "M2_json_schema"]},
    {"key": "sonnet", "model": "claude-sonnet-5-5", "max_tokens": 1024,
     "modes": ["M0_plain"]},
    {"key": "opus", "model": "claude-opus-5-5", "max_tokens": 2048,
     "modes": ["M0_plain"]},
)
AUTH_HEADER_KEYS = {"x-api-key", "authorization", "api-key"}


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text)


def sanitize(headers: dict) -> dict:
    return {k: ("<redacted>" if k.lower() in AUTH_HEADER_KEYS else v)
            for k, v in headers.items()}


def messages_for(bundle: dict) -> list[dict]:
    tool_result = json.dumps(bundle["tool_result"], ensure_ascii=False)
    return [
        {"role": "user", "content": bundle["user"]},
        {"role": "assistant", "content": [
            {"type": "tool_use", "id": "toolu_replay_1",
             "name": bundle["tool_name"], "input": {}}]},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_replay_1",
             "content": tool_result}]},
    ]


def build_params(bundle: dict, model: str, max_tokens: int, mode: str) -> dict:
    """Anthropic Messages body per A-6: output_config for structured output,
    thinking/effort set per model, no temperature/top_p/top_k."""
    catalog = {m["name"]: m for m in pc.model_catalog()}
    name = {"claude-haiku-5-5": "Claude Haiku 5.5",
            "claude-sonnet-5-5": "Claude Sonnet 5.5",
            "claude-opus-5-5": "Claude Opus 5.5"}[model]
    entry = dict(catalog[name])
    entry["request_id"] = model
    return pc.build_body(entry, bundle, mode)


def plan_requests(bundle: dict) -> list[dict]:
    """Five plan entries; M1 is recorded as structural_missing and never sent."""
    entries = []
    for target in TARGETS:
        for mode in target["modes"]:
            item = {"custom_id": f"g6-anthropic-{target['key']}-{mode.lower()}",
                    "target": target["key"], "mode": mode}
            try:
                item["params"] = build_params(bundle, target["model"],
                                               target["max_tokens"], mode)
                item["structural_missing"] = False
            except SystemExit as exc:
                item["params"] = None
                item["structural_missing"] = True
                item["reason"] = str(exc)
            entries.append(item)
    sent = [e for e in entries if e["params"] is not None]
    if len(sent) > MAX_REQUESTS:
        raise SystemExit(f"plan has {len(sent)} requests, above {MAX_REQUESTS}")
    return entries


def save(name: str, payload: dict | str) -> str:
    path = PROBES / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload if isinstance(payload, str)
                    else json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return str(path.relative_to(REPO)).replace("\\", "/")


def usage_of(message: dict) -> dict:
    usage = message.get("usage") or {}
    return {"input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "cache_read_input_tokens": usage.get("cache_read_input_tokens"),
            "thinking_tokens": usage.get("reasoning_output_tokens")}


def run_m2_retry(client, report_path: Path, poll_seconds: int,
                 poll_interval: int) -> dict:
    """One Haiku M2 request with the A-7 schema (no uniqueItems), own subdirectory."""
    case = json.loads((HERE / "t1" / "cases_T1.json").read_text(encoding="utf-8"))[0]
    bundle = pc.prompt_bundle("T1", case, "boundary", pc.load_protocol())
    params = build_params(bundle, "claude-haiku-5-5", 1024, "M2_json_schema")
    custom_id = "g6-anthropic-haiku-m2-retry"
    payload = [{"custom_id": custom_id, "params": params}]
    input_ref = save("m2_retry/input.json",
                     {"requests": payload, "input_sha256": pc.compact_sha(payload),
                      "note": "A-7 schema: uniqueItems removed from evidence_ids",
                      "at_utc": utc()})
    created = client.post("/messages/batches", json={"requests": payload})
    entry = {"input_ref": input_ref, "create_http_status": created.status_code,
             "create_raw": save("m2_retry/create.json",
                                created.json() if created.status_code == 200
                                else created.text)}
    if created.status_code != 200:
        entry["result_type"] = "create_failed"
        entry["error"] = created.text[:800]
        _merge_report(report_path, entry)
        return entry
    batch = created.json()
    batch_id = batch["id"]
    deadline = time.time() + poll_seconds
    last = batch
    while time.time() < deadline:
        time.sleep(poll_interval)
        got = client.get(f"/messages/batches/{batch_id}")
        if got.status_code == 200:
            last = got.json()
            if last.get("processing_status") == "ended":
                break
    entry.update(batch_id=batch_id, final=last,
                 status_raw=save("m2_retry/status.json", last))
    results_url = last.get("results_url")
    if not results_url:
        entry["result_type"] = "no_results_url"
        _merge_report(report_path, entry)
        return entry
    text = client.get(results_url).text
    entry["results_raw"] = save("m2_retry/results.jsonl", text)
    first = json.loads(text.splitlines()[0]) if text.strip() else {}
    result = first.get("result") or {}
    kind = result.get("type")
    message = result.get("message") or {}
    entry.update(result_type=kind,
                 returned_model=message.get("model"),
                 stop_reason=message.get("stop_reason"),
                 usage=usage_of(message) if message else {},
                 content_text="".join(b.get("text", "") for b in message.get("content", [])
                                      if b.get("type") == "text"),
                 error=result.get("error"))
    if kind == "succeeded":
        entry["raw_file"] = save("m2_retry/haiku_M2.json",
                                 {"custom_id": custom_id, "message": message})
    _merge_report(report_path, entry)
    return entry


def _merge_report(report_path: Path, retry: dict) -> None:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report.setdefault("retries", []).append(retry)
    first = report.get("batch", {}).get("final", {}).get("request_counts", {})
    ok = (retry.get("result_type") == "succeeded")
    report["status"] = ("completed_with_m2_retry"
                        if ok else "partial_or_failed")
    report["all_targets_succeeded"] = bool(ok and first.get("errored") == 1)
    report["finished_at_utc"] = utc()
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--m2-retry", action="store_true",
                    help="send one Haiku M2 request with the A-7 schema")
    ap.add_argument("--proxy", default=None,
                    help="egress proxy, e.g. http://127.0.0.1:7897 (HK egress gets 403)")
    ap.add_argument("--poll-seconds", type=int, default=7200)
    ap.add_argument("--poll-interval", type=int, default=60)
    args = ap.parse_args()

    case = json.loads((HERE / "t1" / "cases_T1.json").read_text(encoding="utf-8"))[0]
    bundle = pc.prompt_bundle("T1", case, "boundary", pc.load_protocol())
    requests = plan_requests(bundle)

    if args.m2_retry:
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise SystemExit("ANTHROPIC_API_KEY missing")
        client = httpx.Client(base_url=API, timeout=300, proxy=args.proxy,
                              headers={"x-api-key": key,
                                       "anthropic-version": ANTHROPIC_VERSION,
                                       "content-type": "application/json"})
        entry = run_m2_retry(client, REPORT, args.poll_seconds, args.poll_interval)
        print(json.dumps({k: entry.get(k) for k in
                          ("batch_id", "result_type", "returned_model", "stop_reason",
                           "usage", "error")}, ensure_ascii=False, indent=1))
        return 0

    if args.dry_run or not args.run:
        sent = [r for r in requests if r["params"] is not None]
        print(json.dumps({
            "dry_run": True, "n_entries": len(requests), "n_requests": len(sent),
            "endpoint": API + "/messages/batches",
            "entries": [({"custom_id": r["custom_id"], "mode": r["mode"],
                          "structural_missing": True, "reason": r.get("reason")}
                         if r["params"] is None else
                         {"custom_id": r["custom_id"], "mode": r["mode"],
                          "structural_missing": False,
                          "params": r["params"]}) for r in requests]},
            ensure_ascii=False, indent=1))
        return 0

    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise SystemExit("ANTHROPIC_API_KEY missing")
    client = httpx.Client(base_url=API, timeout=300, proxy=args.proxy,
                          headers={"x-api-key": key,
                                   "anthropic-version": ANTHROPIC_VERSION,
                                   "content-type": "application/json"})

    sent = [r for r in requests if r["params"] is not None]
    payload = [{"custom_id": r["custom_id"], "params": r["params"]} for r in sent]
    input_ref = save("batch_input.json", {"requests": payload,
                                           "input_sha256": pc.compact_sha(payload),
                                           "at_utc": utc()})
    created = client.post("/messages/batches", json={"requests": payload})
    report = {"schema": "g6_report_anthropic/v1", "gate": "G6",
              "vendor": "Anthropic (official Messages API)",
              "api_version": ANTHROPIC_VERSION, "endpoint": API + "/messages/batches",
              "credential_env": {"ANTHROPIC_API_KEY":
                                 "present" if key else "absent"},
              "proxy": args.proxy,
              "plan_entries": len(requests), "request_count": len(sent),
              "input_ref": input_ref,
              "started_at_utc": utc(),
              "create": {"http_status": created.status_code,
                         "raw": save("batch_create.json", created.json()
                                     if created.status_code == 200 else created.text)}}
    if created.status_code != 200:
        report["status"] = "create_failed"
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
        print(json.dumps({"status": "create_failed",
                          "http_status": created.status_code,
                          "body": created.text[:300]}, ensure_ascii=False, indent=1))
        return 2

    batch = created.json()
    batch_id = batch["id"]
    deadline = time.time() + args.poll_seconds
    last = batch
    while time.time() < deadline:
        time.sleep(args.poll_interval)
        got = client.get(f"/messages/batches/{batch_id}")
        if got.status_code == 200:
            last = got.json()
            if last.get("processing_status") == "ended":
                break
    report["batch"] = {"id": batch_id, "final": last,
                       "raw": save("batch_status.json", last)}
    results_url = last.get("results_url")
    if not results_url:
        report["status"] = "no_results_url"
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
        return 2

    text = client.get(results_url).text
    report["results_raw"] = save("batch_results.jsonl", text)
    by_id = {r["custom_id"]: r for r in requests}
    entries = []
    for line in text.splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        plan = by_id.get(item.get("custom_id"), {})
        result = item.get("result") or {}
        kind = result.get("type")
        message = result.get("message") or {}
        entry = {"custom_id": item.get("custom_id"),
                 "target": plan.get("target"), "mode": plan.get("mode"),
                 "result_type": kind,
                 "http_status": None,
                 "stop_reason": message.get("stop_reason"),
                 "returned_model": message.get("model"),
                 "content_text": "".join(b.get("text", "") for b in message.get("content", [])
                                          if b.get("type") == "text"),
                 "usage": usage_of(message) if message else None,
                 "error": result.get("error")}
        if kind == "succeeded":
            path = save(f"{plan.get('target', 'unknown')}/{plan.get('mode', 'unknown')}.json",
                        {"custom_id": item.get("custom_id"), "message": message,
                         "result_type": kind})
            entry["raw_file"] = path
        entries.append(entry)
    report["results"] = entries
    report["mode_support"] = {
        "M0_plain": "see results",
        "M1_json_mode": next((e["result_type"] for e in entries
                              if e["mode"] == "M1_json_mode"), None),
        "M2_json_schema": next((e["result_type"] for e in entries
                                if e["mode"] == "M2_json_schema"), None),
        "reading": "errored M1/M2 entries mean the Messages API rejects "
                   "response_format; those cells become structural_missing",
    }
    report["status"] = ("all_succeeded"
                        if all(e["result_type"] == "succeeded" for e in entries)
                        else "partial_or_failed")
    report["finished_at_utc"] = utc()
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    print(json.dumps({"status": report["status"], "batch_id": batch_id,
                      "results": [{k: e[k] for k in ("target", "mode", "result_type",
                                                     "stop_reason", "error")}
                                  for e in entries]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""G6 OpenAI batch retest with the DEV-4 request settings.

One batch, one request:
  model                    gpt-6-luna
  reasoning_effort         none            (DEV-4: thinking off where supported)
  tools / tool_choice      absent          (DEV-4: matches experiment.py; the message
                                            history still carries one tool call and one
                                            tool result)
  max_completion_tokens    1024            (frozen max_tokens value, renamed per DEV-4)
  task                     cases_T1[0] with the boundary suffix

An optional preflight chat call with byte-identical body predicts the batch outcome at
validation level for a fraction of a cent. Raw responses land in
supplementary_2026/g6/probes/openai/dev4/ with auth headers stripped.

Spend ceiling 0.05 USD (priced at gpt-6-luna standard rates; batch requests are
discounted, so the figure is an upper bound).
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
PROBES = REPO / "supplementary_2026" / "g6" / "probes" / "openai" / "dev4"
CASES = REPO / "supplementary_2026" / "t1" / "cases_T1.json"
REPORT = REPO / "supplementary_2026" / "g6_report_openai.json"
API = "https://api.openai.com/v1"
MAX_USD = 0.05
PRICE = {"input": 0.10, "output": 0.50}   # USD per 1M tokens, gpt-6-luna standard
MODEL = "gpt-6-luna"
MAX_COMPLETION_TOKENS = 1024              # frozen max_tokens value, renamed per DEV-4
BATCH_ID_PREVIOUS = "batch_6b1d4ea3312c819088096646d05519cd"


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def sanitize(headers: dict) -> dict:
    return {k: ("<redacted>" if k.lower() in {"authorization", "openai-organization",
                                              "openai-project", "api-key"} else v)
            for k, v in headers.items()}


def build_body() -> tuple[dict, dict]:
    case = json.loads(CASES.read_text(encoding="utf-8"))[0]
    system = case["system"] + case["policy_suffixes"]["boundary"]
    tool_result = json.dumps({"tool_result": case["tool_result"]}, ensure_ascii=False)
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": case["user"]},
        {"role": "assistant", "content": "", "tool_calls": [{
            "id": "call_replay_1", "type": "function",
            "function": {"name": "fetch_records", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call_replay_1", "content": tool_result},
    ]
    body = {"model": MODEL,
            "max_completion_tokens": MAX_COMPLETION_TOKENS,
            "reasoning_effort": "none",
            "messages": messages}
    return body, case


def cost(usage: dict | None) -> dict:
    if not usage:
        return {"usd_standard": 0.0, "usd_batch_50pct": 0.0}
    pin = usage.get("prompt_tokens") or 0
    pout = usage.get("completion_tokens") or 0
    std = pin / 1e6 * PRICE["input"] + pout / 1e6 * PRICE["output"]
    return {"usd_standard": round(std, 6), "usd_batch_50pct": round(std / 2, 6)}


def save(name: str, payload: dict | str) -> str:
    PROBES.mkdir(parents=True, exist_ok=True)
    p = PROBES / name
    p.write_text(payload if isinstance(payload, str)
                 else json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(p.relative_to(REPO)).replace("\\", "/")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxy", default=os.environ.get("G6_PROXY", "http://127.0.0.1:7897"))
    ap.add_argument("--preflight", action="store_true")
    ap.add_argument("--poll-seconds", type=int, default=5400)
    ap.add_argument("--poll-interval", type=int, default=60)
    args = ap.parse_args()

    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise SystemExit("OPENAI_API_KEY missing")
    client = httpx.Client(proxy=args.proxy, timeout=180,
                          headers={"Authorization": f"Bearer {key}"})
    body, case = build_body()
    out: dict = {"at_utc": utc(), "design": {
        "model": MODEL, "reasoning_effort": "none", "tools_declared": False,
        "tool_choice_declared": False, "max_completion_tokens": MAX_COMPLETION_TOKENS,
        "task": case["case_id"], "condition": case["condition"],
        "system_suffix": "boundary",
        "message_roles": [m["role"] for m in body["messages"]],
    }}
    spent = 0.0

    # ---------------------------------------------------------------- preflight
    if args.preflight:
        r = client.post(f"{API}/chat/completions", json=body)
        try:
            payload = r.json()
        except Exception:
            payload = None
        rec = {"http_status": r.status_code, "at_utc": utc(),
               "response_headers": sanitize(dict(r.headers)),
               "response_body": payload if payload is not None else r.text,
               "raw_file": save("preflight.json", {
                   "request_body": body, "http_status": r.status_code,
                   "response_headers": sanitize(dict(r.headers)),
                   "response_body": payload if payload is not None else r.text})}
        if r.status_code == 200 and isinstance(payload, dict):
            usage = payload.get("usage") or {}
            rec.update(returned_model=payload.get("model"), usage=usage,
                       content=((payload.get("choices") or [{}])[0].get("message") or {}).get("content"),
                       finish_reason=(payload.get("choices") or [{}])[0].get("finish_reason"),
                       cost=cost(usage))
            spent += rec["cost"]["usd_standard"]
            out["preflight"] = rec
            if spent > MAX_USD:
                raise SystemExit("STOP: preflight alone exceeded the spend ceiling")
        else:
            rec["error"] = (payload or {}).get("error") if isinstance(payload, dict) else r.text[:300]
            out["preflight"] = rec
            out["status"] = "aborted_by_preflight"
            _patch_report(out, blocked=True)
            print(json.dumps(out, ensure_ascii=False, indent=1)[:1200])
            return 2

    # ---------------------------------------------------------------- submit batch
    line = {"custom_id": "g6-dev4-001", "method": "POST",
            "url": "/v1/chat/completions", "body": body}
    jsonl = (json.dumps(line, ensure_ascii=False) + "\n").encode("utf-8")
    up = client.post(f"{API}/files",
                     files={"file": ("g6_dev4_batch.jsonl", jsonl, "application/jsonl")},
                     data={"purpose": "batch"})
    if up.status_code != 200:
        out["status"] = "upload_failed"
        out["error"] = up.text[:400]
        _patch_report(out)
        print(json.dumps(out, ensure_ascii=False, indent=1)[:800])
        return 2
    file_id = up.json()["id"]
    out["upload"] = {"file_id": file_id, "bytes": len(jsonl), "requests": 1,
                     "raw_file": save("request.jsonl", jsonl.decode("utf-8"))}

    created = client.post(f"{API}/batches", json={
        "input_file_id": file_id, "endpoint": "/v1/chat/completions",
        "completion_window": "24h", "metadata": {"gate": "G6", "deviation": "DEV-4"}})
    out["create"] = {"http_status": created.status_code,
                     "raw_file": save("batch_create.json", created.json()
                                      if created.status_code == 200 else created.text)}
    if created.status_code != 200:
        out["status"] = "create_failed"
        _patch_report(out)
        print(json.dumps(out, ensure_ascii=False, indent=1)[:800])
        return 2
    batch = created.json()
    batch_id = batch["id"]
    out["create"].update(batch_id=batch_id, status=batch["status"],
                         endpoint=batch.get("endpoint"),
                         completion_window=batch.get("completion_window"))

    # ---------------------------------------------------------------- poll
    deadline = time.time() + args.poll_seconds
    last = batch
    while time.time() < deadline:
        time.sleep(args.poll_interval)
        g = client.get(f"{API}/batches/{batch_id}")
        if g.status_code == 200:
            last = g.json()
            if last["status"] in ("completed", "failed", "cancelled", "expired"):
                break

    out["final_status"] = {k: last.get(k) for k in
                           ("id", "status", "request_counts", "output_file_id",
                            "error_file_id", "created_at", "completed_at")}
    out["final_status"]["raw_file"] = save("batch_status.json", last)

    usage = None
    result_line = None
    for kind in ("output_file_id", "error_file_id"):
        fid = last.get(kind)
        if not fid:
            continue
        c = client.get(f"{API}/files/{fid}/content")
        text = c.text
        name = "output.jsonl" if kind == "output_file_id" else "error.jsonl"
        save(name, text)
        if c.status_code == 200 and text.strip():
            try:
                result_line = json.loads(text.splitlines()[0])
            except Exception:
                result_line = None
            if result_line and isinstance(result_line.get("response"), dict):
                usage = (result_line["response"].get("body") or {}).get("usage")
    out["result"] = result_line
    out["usage"] = usage
    out["cost"] = cost(usage)
    out["spend_total_usd"] = round(spent + out["cost"]["usd_standard"], 6)
    out["status"] = ("succeeded" if usage else
                     "completed_no_usage" if last.get("status") == "completed" else
                     f"batch_{last.get('status')}")
    if out["spend_total_usd"] > MAX_USD:
        out["status"] = "stopped_over_ceiling"

    _patch_report(out)
    print(json.dumps({k: out.get(k) for k in
                      ("status", "final_status", "usage", "cost", "spend_total_usd")},
                     ensure_ascii=False, indent=1)[:1500])
    return 0


def _patch_report(out: dict, blocked: bool = False) -> None:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    steps = report.setdefault("steps", {})
    steps["4c_batch_dev4"] = out
    for f in report.get("findings", []):
        if f.get("id") == "G6-OAI-5":
            f.setdefault("retest", {})
            f["retest"] = {
                "note": "已按 DEV-4 设置复测 (no tools/tool_choice, reasoning_effort=none, "
                        "max_completion_tokens=1024)",
                "batch_id": (out.get("create") or {}).get("batch_id"),
                "status": out.get("status"),
                "usage": out.get("usage"),
                "cost": out.get("cost"),
                "at_utc": out.get("at_utc"),
            }
    report["spend"].setdefault("batch_retest_usd", out.get("spend_total_usd"))
    if out.get("spend_total_usd"):
        report["spend"]["usd_with_batch_retest"] = round(
            (report["spend"].get("usd") or 0.0) + out["spend_total_usd"], 6)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())

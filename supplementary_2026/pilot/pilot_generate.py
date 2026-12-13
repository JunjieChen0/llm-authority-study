#!/usr/bin/env python3
"""Generate pilot responses, storing exactly the fields the plan's contract lists.

jobs.jsonl already carries model, payload and request_sha256, so this script never
rebuilds a request: it sends `payload` verbatim and copies the hash into the
response record.

responses.jsonl contract fields:
  job_id, request_sha256, started_at_utc, attempt, status, response,
  batch_id, custom_id, submitted_at_utc, ended_at_utc, result_type,
  requested_model, returned_model, system_fingerprint, response_id, endpoint_id,
  finish_reason, refusal, content_text, tool_calls,
  usage_input, usage_output, usage_reasoning, usage_cached, cost_usd_estimate,
  script_commit, sdk_versions

`response` holds the service JSON verbatim. `batch_id` is the OpenAI batch id or
the Anthropic batch id; `custom_id` is the OpenAI custom_id or the Anthropic batch custom_id.
`endpoint_id` is only used for the Volcano Ark endpoint (not applicable here).
`key_slot` never enters a record: only the account label lives on the job.

Claude runs through the Anthropic Message Batches API (one batch per model, 36
requests). No client is created for --dry-run or --plan-only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx

import pilot_common as pc

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "run"
OPENAI_API = "https://api.openai.com/v1"


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text)


def script_commit() -> str:
    try:
        out = subprocess.run(["git", "-C", str(pc.REPO), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, encoding="utf-8", timeout=10)
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def sdk_versions() -> dict:
    return {"python": sys.version.split()[0], "httpx": httpx.__version__}


def load_jobs(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def normalise(payload: dict, provider: str) -> dict:
    """Pull the contract fields out of an OpenAI or Anthropic response body."""
    out = {"returned_model": payload.get("model"), "response_id": payload.get("id"),
           "system_fingerprint": payload.get("system_fingerprint"), "finish_reason": None,
           "refusal": None, "content_text": None, "tool_calls": None,
           "usage_input": None, "usage_output": None, "usage_reasoning": None,
           "usage_cached": None}
    if provider == "openai":
        choice = (payload.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        usage = payload.get("usage") or {}
        out.update(finish_reason=choice.get("finish_reason"),
                   refusal=message.get("refusal"),
                   content_text=message.get("content"),
                   tool_calls=message.get("tool_calls"),
                   usage_input=usage.get("prompt_tokens"),
                   usage_output=usage.get("completion_tokens"),
                   usage_reasoning=(usage.get("completion_tokens_details") or {}).get(
                       "reasoning_tokens"),
                   usage_cached=(usage.get("prompt_tokens_details") or {}).get(
                       "cached_tokens"))
    else:  # Anthropic Messages
        usage = payload.get("usage") or {}
        out.update(finish_reason=payload.get("stop_reason"),
                   content_text="".join(b.get("text", "") for b in payload.get("content", [])
                                         if b.get("type") == "text"),
                   usage_input=usage.get("input_tokens"),
                   usage_output=usage.get("output_tokens"),
                   usage_reasoning=usage.get("reasoning_output_tokens"),
                   usage_cached=usage.get("cache_read_input_tokens"))
    return out


def cost_estimate(model: dict, extracted: dict) -> float | None:
    price = ((model.get("endpoint_config") or {}).get("price_table") or {}).get(
        "usd_per_1m_tokens")
    if not price:
        return None
    pin = extracted.get("usage_input") or 0
    pout = extracted.get("usage_output") or 0
    cached = extracted.get("usage_cached") or 0
    return round((pin - cached) / 1e6 * price["input"]
                 + cached / 1e6 * price["input"] * 0.5
                 + pout / 1e6 * price["output"], 6)


class Writer:
    def __init__(self, outdir: Path) -> None:
        outdir.mkdir(parents=True, exist_ok=True)
        self.outdir = outdir
        self.responses = outdir / "responses.jsonl"
        self.attempts = outdir / "http_attempts.jsonl"

    def raw(self, provider: str, model: str, key: str, payload: dict) -> str:
        path = self.outdir / "probes" / provider / slug(model) / f"{slug(key)}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        return pc.rel(path)

    def response(self, record: dict) -> None:
        with self.responses.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def attempt(self, record: dict) -> None:
        with self.attempts.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def record(job: dict, *, status: str, attempt: int = 1, response=None,
           batch_id=None, custom_id=None, submitted_at=None, ended_at=None,
           result_type=None, error=None, started_at=None, model: dict | None = None,
           transport: str | None = None) -> dict:
    extracted = normalise(response, model["provider"]) if isinstance(response, dict) \
        else {"returned_model": None, "response_id": None, "system_fingerprint": None,
              "finish_reason": None, "refusal": None, "content_text": None,
              "tool_calls": None, "usage_input": None, "usage_output": None,
              "usage_reasoning": None, "usage_cached": None}
    return {
        "job_id": job["job_id"],
        "request_sha256": job["request_sha256"],
        "started_at_utc": started_at or utc(),
        "attempt": attempt,
        "status": status,
        "response": response if response is not None else (error or None),
        "batch_id": batch_id,
        "custom_id": custom_id,
        "submitted_at_utc": submitted_at,
        "ended_at_utc": ended_at,
        "result_type": result_type,
        "requested_model": job["model"],
        "returned_model": extracted["returned_model"],
        "system_fingerprint": extracted["system_fingerprint"],
        "response_id": extracted["response_id"],
        "endpoint_id": None,
        "finish_reason": extracted["finish_reason"],
        "refusal": extracted["refusal"],
        "content_text": extracted["content_text"],
        "tool_calls": extracted["tool_calls"],
        "usage_input": extracted["usage_input"],
        "usage_output": extracted["usage_output"],
        "usage_reasoning": extracted["usage_reasoning"],
        "usage_cached": extracted["usage_cached"],
        "cost_usd_estimate": (cost_estimate(model, extracted)
                              if model is not None and isinstance(response, dict) else None),
        "script_commit": script_commit(),
        "sdk_versions": sdk_versions(),
        # extra bookkeeping, kept beside the contract fields
        "transport": transport,
        "repeat": job["repeat"],
        "mode": job["mode"],
        "family": job["family"],
        "task_id": job["task_id"],
        "condition": job["condition"],
        "policy": job["policy"],
        "analysis_eligible": False,
    }


# ---------------------------------------------------------------- OpenAI


def openai_direct(jobs, model, client, writer, resume) -> None:
    for job in jobs:
        key = f'{job["job_id"]}'
        if key in resume:
            continue
        for attempt in range(3):
            started = utc()
            t0 = time.perf_counter()
            try:
                r = client.post(f"{OPENAI_API}/chat/completions", json=job["payload"])
            except Exception as exc:
                writer.attempt({"job_id": job["job_id"], "attempt": attempt + 1,
                                "status": "transport_error",
                                "error": f"{type(exc).__name__}: {exc}", "at_utc": utc()})
                time.sleep([5, 12, 25][attempt])
                continue
            payload = r.json() if r.text else None
            ended = utc()
            raw_file = writer.raw(model["provider"], model["name"], job["job_id"], {
                "job_id": job["job_id"], "request_body": job["payload"],
                "http_status": r.status_code, "response_body": payload,
                "request_id": r.headers.get("x-request-id"), "at_utc": ended})
            if r.status_code == 200 and isinstance(payload, dict):
                rec = record(job, status="completed", attempt=attempt + 1,
                             response=payload, started_at=started, ended_at=ended,
                             result_type="succeeded", model=model, transport="openai_direct")
                rec["raw_file"] = raw_file
                rec["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
                writer.response(rec)
                break
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep([5, 12, 25][attempt])
                continue
            rec = record(job, status="http_error", attempt=attempt + 1,
                         response=payload if isinstance(payload, dict) else r.text[:2000],
                         started_at=started, ended_at=ended, result_type="errored",
                         model=model, transport="openai_direct")
            rec["http_status"] = r.status_code
            rec["raw_file"] = raw_file
            writer.response(rec)
            break


def openai_batch(jobs, model, client, writer, design, outdir,
                 poll_seconds, poll_interval) -> None:
    lines = [{"custom_id": j["job_id"], "method": "POST",
              "url": "/v1/chat/completions", "body": j["payload"]} for j in jobs]
    payload = ("\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n").encode()
    batch_label = jobs[0]["batch_label"]
    input_path = outdir / "batch_input" / f"{batch_label}.jsonl"
    input_path.parent.mkdir(parents=True, exist_ok=True)
    input_path.write_bytes(payload)

    up = client.post(f"{OPENAI_API}/files",
                     files={"file": (f"{batch_label}.jsonl", payload,
                                     "application/jsonl")},
                     data={"purpose": "batch"})
    if up.status_code != 200:
        for job in jobs:
            writer.response(record(job, status="upload_failed", model=model,
                                   error={"upload": up.text[:800]},
                                   transport="openai_batch", result_type="errored"))
        return
    file_id = up.json()["id"]
    submitted = utc()
    created = client.post(f"{OPENAI_API}/batches", json={
        "input_file_id": file_id, "endpoint": "/v1/chat/completions",
        "completion_window": "24h",
        "metadata": {"gate": "pilot", "model": model["name"], "label": batch_label}})
    if created.status_code != 200:
        for job in sent:
            writer.response(record(job, status="create_failed", model=model,
                                   error={"create": created.text[:800]},
                                   transport="openai_batch", result_type="errored"))
        return
    batch = created.json()
    batch_id = batch["id"]
    writer.raw(model["provider"], model["name"], f"batch_{batch_id}",
               {"create": batch, "input_file_id": file_id, "request_lines": len(lines),
                "input_sha256": pc.sha256_text(payload.decode()), "at_utc": submitted})

    deadline = time.time() + poll_seconds
    last = batch
    while time.time() < deadline:
        time.sleep(poll_interval)
        got = client.get(f"{OPENAI_API}/batches/{batch_id}")
        if got.status_code == 200:
            last = got.json()
            if last.get("status") in ("completed", "failed", "cancelled", "expired"):
                break
    ended = utc()
    writer.raw(model["provider"], model["name"], f"batch_{batch_id}_final",
               {"final_status": last, "at_utc": ended})

    by_id = {j["job_id"]: j for j in jobs}
    handled = set()
    for kind, name in (("output_file_id", "output.jsonl"),
                       ("error_file_id", "error.jsonl")):
        fid = last.get(kind)
        if not fid:
            continue
        text = client.get(f"{OPENAI_API}/files/{fid}/content").text
        (outdir / "probes" / model["provider"] / slug(model["name"]) / name).write_text(
            text, encoding="utf-8")
        for line in text.splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            job = by_id.get(item.get("custom_id"))
            if job is None:
                continue
            response = item.get("response") or {}
            body = response.get("body") or {}
            ok = response.get("status_code") == 200 and "choices" in body
            rec = record(job, status="completed" if ok else "batch_request_error",
                         response=body if body else response, batch_id=batch_id,
                         custom_id=item.get("custom_id"), submitted_at=submitted,
                         ended_at=ended, result_type="succeeded" if ok else "errored",
                         model=model, transport="openai_batch")
            rec["http_status"] = response.get("status_code")
            rec["raw_file"] = pc.rel(outdir / "probes" / model["provider"]
                                     / slug(model["name"]) / name)
            writer.response(rec)
            handled.add(item.get("custom_id"))

    for job in jobs:
        if job["job_id"] in handled:
            continue
        result = {"expired": "expired", "cancelled": "canceled"}.get(
            last.get("status"), "errored")
        writer.response(record(job, status=f'batch_{last.get("status")}',
                               batch_id=batch_id, custom_id=job["job_id"],
                               submitted_at=submitted, ended_at=ended,
                               result_type=result, model=model,
                               error={"batch_status": last.get("status")},
                               transport="openai_batch"))


# ---------------------------------------------------------------- Volcano


def volcano_direct(jobs, model, client, writer, interval, resume) -> None:
    last_call = 0.0
    cfg = pc.load_json(pc.ENDPOINTS)["volcano"]
    for job in jobs:
        if job["job_id"] in resume:
            continue
        for attempt in range(3):
            wait = interval - (time.monotonic() - last_call)
            if wait > 0:
                time.sleep(wait)
            last_call = time.monotonic()
            started = utc()
            t0 = time.perf_counter()
            try:
                r = client.post("/chat/completions", json=job["payload"])
            except Exception as exc:
                writer.attempt({"job_id": job["job_id"], "attempt": attempt + 1,
                                "status": "transport_error",
                                "error": f"{type(exc).__name__}: {exc}", "at_utc": utc()})
                continue
            payload = r.json() if r.text else None
            ended = utc()
            raw_file = writer.raw(model["provider"], model["name"], job["job_id"], {
                "job_id": job["job_id"], "request_body": job["payload"],
                "http_status": r.status_code, "response_body": payload, "at_utc": ended})
            if r.status_code == 200 and isinstance(payload, dict):
                rec = record(job, status="completed", attempt=attempt + 1,
                             response=payload, started_at=started, ended_at=ended,
                             result_type="succeeded", model=model,
                             transport="volcano_direct")
                rec["endpoint_id"] = cfg.get("endpoint_id")
                rec["raw_file"] = raw_file
                rec["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
                writer.response(rec)
                break
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                continue
            rec = record(job, status="http_error", attempt=attempt + 1,
                         response=payload if isinstance(payload, dict) else r.text[:2000],
                         started_at=started, ended_at=ended, result_type="errored",
                         model=model, transport="volcano_direct")
            rec["http_status"] = r.status_code
            rec["raw_file"] = raw_file
            writer.response(rec)
            break


# ---------------------------------------------------------------- Anthropic batches


def anthropic_batch(jobs, model, outdir: Path, *, plan_only: bool, writer=None,
                    client=None, poll_seconds: int = 7200,
                    poll_interval: int = 60) -> dict:
    """Anthropic Message Batches envelope: {"custom_id", "params"} per line.

    plan_only writes the JSONL and stops. The live path posts to
    /v1/messages/batches, polls processing_status, then reads results_url; the
    credential lives only in the client headers and is never written or printed.
    """
    sent = [j for j in jobs if j["payload"] is not None]
    lines = [{"custom_id": j["job_id"], "params": j["payload"]} for j in sent]
    label = jobs[0]["batch_label"] if jobs else f"pilot-anthropic-{slug(model['name'])}"
    path = outdir / "batch_input" / f"{label}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n",
                    encoding="utf-8")
    manifest = {
        "model": model["name"], "channel": "anthropic_message_batches",
        "api": "POST /v1/messages/batches", "requested_model": model["request_id"],
        "batch_label": label, "jobs": len(jobs), "records": len(lines),
        "structural_missing": len(jobs) - len(lines),
        "record_ids_unique": len({x["custom_id"] for x in lines}) == len(lines),
        "repeats": sorted({j["repeat"] for j in jobs}),
        "analysis_eligible": False,
        "file": pc.rel(path), "sha256": pc.sha256_file(path),
        "bytes": path.stat().st_size,
        "submission": "not attempted" if plan_only else "submitted",
    }
    (outdir / "batch_input" / f"{label}_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if plan_only:
        return manifest

    if not lines:
        manifest["note"] = "no sendable request; all jobs structural_missing"
        return manifest
    submitted = utc()
    created = client.post("/messages/batches", json={"requests": lines})
    if created.status_code != 200:
        for job in sent:
            writer.response(record(job, status="create_failed", model=model,
                                   transport="anthropic_batch",
                                   error={"create": created.text[:800]},
                                   result_type="errored"))
        manifest["error"] = created.text[:800]
        return manifest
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
    ended = utc()
    writer.raw(model["provider"], model["name"], f"batch_{batch_id}",
               {"create": batch, "final": last, "request_lines": len(lines),
                "input_sha256": pc.sha256_text(path.read_text(encoding="utf-8")),
                "at_utc": ended})
    results_url = last.get("results_url")
    if not results_url:
        manifest["error"] = "batch ended without results_url"
        return manifest
    text = client.get(results_url).text
    (outdir / "probes" / model["provider"] / slug(model["name"])
     / f"batch_{batch_id}.jsonl").write_text(text, encoding="utf-8")
    by_id = {j["job_id"]: j for j in sent}
    handled = set()
    for line in text.splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        job = by_id.get(item.get("custom_id"))
        if job is None:
            continue
        result = item.get("result") or {}
        kind = result.get("type")
        payload = result.get("message") if kind == "succeeded" else result.get("error")
        rec = record(job, status="completed" if kind == "succeeded" else f"batch_{kind}",
                     response=payload, batch_id=batch_id, custom_id=job["job_id"],
                     submitted_at=submitted, ended_at=ended, result_type=kind,
                     model=model, transport="anthropic_batch")
        rec["raw_file"] = pc.rel(outdir / "probes" / model["provider"]
                                 / slug(model["name"]) / f"batch_{batch_id}.jsonl")
        writer.response(rec)
        handled.add(job["job_id"])
    for job in jobs:
        if job["job_id"] in handled:
            continue
        writer.response(record(job, status="batch_missing_record", batch_id=batch_id,
                               custom_id=job["job_id"], submitted_at=submitted,
                               ended_at=ended, result_type="errored", model=model,
                               error={"batch": "no result line"}, 
                               transport="anthropic_batch"))
    manifest["batch_id"] = batch_id
    manifest["handled"] = len(handled)
    return manifest


# ---------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", default=str(HERE / "jobs.jsonl"))
    ap.add_argument("--outdir", default=str(DEFAULT_OUT))
    ap.add_argument("--provider", choices=["openai", "volcano", "anthropic", "all"],
                    default="all")
    ap.add_argument("--models", default="", help="comma-separated model names")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--plan-only", action="store_true",
                    help="write batch input files without any client or network call")
    ap.add_argument("--proxy", default=os.environ.get("G6_PROXY", "http://127.0.0.1:7897"))
    ap.add_argument("--poll-seconds", type=int, default=7200)
    ap.add_argument("--poll-interval", type=int, default=60)
    ap.add_argument("--rate-limit-seconds", type=float, default=1.1)
    args = ap.parse_args()

    jobs_path = Path(args.jobs)
    if not jobs_path.exists():
        raise SystemExit(f"{jobs_path} missing; run pilot_prepare.py first")
    jobs = load_jobs(jobs_path)
    if args.limit:
        jobs = jobs[:args.limit]

    names = sorted({j["model"] for j in jobs})
    catalog = {m["name"]: m for m in pc.model_catalog()}
    if args.models:
        wanted = {x.strip() for x in args.models.split(",") if x.strip()}
        names = [n for n in names if n in wanted]
    if args.provider != "all":
        names = [n for n in names if catalog[n]["provider"] == args.provider]
    if not names:
        raise SystemExit("no model selected")

    outdir = Path(args.outdir)

    if args.dry_run:
        summary = []
        for name in names:
            model = catalog[name]
            model_jobs = [j for j in jobs if j["model"] == name]
            summary.append({
                "model": name, "provider": model["provider"],
                "request_id": model["request_id"], "tier": model["tier"],
                "jobs": len(model_jobs),
                "repeats": sorted({j["repeat"] for j in model_jobs}),
                "channel": model_jobs[0]["channel"],
                "batch_label": model_jobs[0]["batch_label"],
                "payload_keys": sorted(model_jobs[0]["payload"] or {}),
                "tool_declaration": ("tools+tool_choice_none"
                                     if "tools" in (model_jobs[0]["payload"] or {})
                                     else "none"),
            })
        print(json.dumps({"dry_run": True, "n_jobs": len(jobs), "models": summary},
                         ensure_ascii=False, indent=1))
        return 0

    if args.plan_only:
        plans = []
        for name in names:
            model = catalog[name]
            model_jobs = [j for j in jobs if j["model"] == name]
            if model["provider"] == "anthropic":
                plans.append(anthropic_batch(model_jobs, model, outdir, plan_only=True))
                continue
            if all(j["channel"].endswith("batch") for j in model_jobs):
                label = model_jobs[0]["batch_label"]
                lines = [{"custom_id": j["job_id"], "method": "POST",
                          "url": "/v1/chat/completions", "body": j["payload"]}
                         for j in model_jobs]
                path = outdir / "batch_input" / f"{label}.jsonl"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("\n".join(json.dumps(x, ensure_ascii=False)
                                          for x in lines) + "\n", encoding="utf-8")
                plans.append({"model": name, "channel": model_jobs[0]["channel"],
                              "records": len(lines), "file": pc.rel(path),
                              "sha256": pc.sha256_file(path)})
            else:
                plans.append({"model": name, "channel": model_jobs[0]["channel"],
                              "records": len(model_jobs), "note": "no batch file"})
        print(json.dumps({"plan_only": True, "plans": plans}, ensure_ascii=False, indent=1))
        return 0

    if any(catalog[n]["provider"] == "openai" for n in names) and not os.environ.get(
            "OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY missing")
    if any(catalog[n]["provider"] == "volcano" for n in names) and not os.environ.get(
            "ARK_AGENT_PLAN_API_KEY"):
        raise SystemExit("ARK_AGENT_PLAN_API_KEY missing")

    writer = Writer(outdir)
    resume = set()
    if writer.responses.exists():
        for line in writer.responses.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                if rec.get("status") == "completed":
                    resume.add(rec["job_id"])

    for name in names:
        model = catalog[name]
        todo = [j for j in jobs if j["model"] == name and j["job_id"] not in resume]
        structural = [j for j in todo if j.get("structural_missing")]
        for job in structural:
            writer.response(record(job, status="structural_missing", model=model,
                                   error={"reason": "mode unsupported by the service"},
                                   transport=model["provider"]))
        todo = [j for j in todo if not j.get("structural_missing")]
        if not todo:
            continue
        if model["provider"] == "anthropic":
            if not os.environ.get("ANTHROPIC_API_KEY"):
                raise SystemExit("ANTHROPIC_API_KEY missing")
            client = httpx.Client(base_url="https://api.anthropic.com/v1",
                                  timeout=300,
                                  headers={"x-api-key":
                                           os.environ["ANTHROPIC_API_KEY"],
                                           "anthropic-version": "2023-06-01",
                                           "content-type": "application/json"})
            anthropic_batch(todo, model, outdir, plan_only=False, writer=writer,
                            client=client, poll_seconds=args.poll_seconds,
                            poll_interval=args.poll_interval)
            continue
        if model["provider"] == "openai":
            client = httpx.Client(proxy=args.proxy, timeout=300,
                                  headers={"Authorization":
                                           f"Bearer {os.environ['OPENAI_API_KEY']}"})
            if all(j["channel"] == "openai_batch" for j in todo):
                openai_batch(todo, model, client, writer, None, outdir,
                             args.poll_seconds, args.poll_interval)
            else:
                openai_direct(todo, model, client, writer, resume)
        else:
            cfg = pc.load_json(pc.ENDPOINTS)["volcano"]
            client = httpx.Client(base_url=cfg["base_url"], proxy=args.proxy, timeout=300,
                                  headers={"Authorization":
                                           f"Bearer {os.environ[cfg['api_key_env']]}",
                                           "Content-Type": "application/json"})
            volcano_direct(todo, model, client, writer, args.rate_limit_seconds, resume)

    counts = {}
    if writer.responses.exists():
        for line in writer.responses.read_text(encoding="utf-8").splitlines():
            if line.strip():
                status = json.loads(line)["status"]
                counts[status] = counts.get(status, 0) + 1
    print(json.dumps({"outdir": pc.rel(outdir), "responses": counts,
                      "responses_file": pc.rel(writer.responses)},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

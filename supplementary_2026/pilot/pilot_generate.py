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
import collections
import datetime as dt
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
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


CUSTOM_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}$")
HOST_LABEL = os.environ.get("PILOT_HOST_LABEL") or "unknown-host"


def channel_of(transport: str | None, fallback: str | None = None) -> str:
    """openai_batch/openai_direct -> openai, and likewise per provider."""
    text = transport or fallback or "unknown"
    return text.split("_")[0]


def shard_records(runs_root: Path) -> list[dict]:
    """Every record already written, across all channel shards."""
    out = []
    for path in sorted(runs_root.glob("*/responses.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
    return out


def batch_custom_id(job: dict) -> str:
    """Service-safe id for a batch record.

    Anthropic rejects any custom_id outside [A-Za-z0-9_-] (1-64 chars) and the
    canonical job id carries "|" and "." and runs to 72 chars. The id is therefore
    family_mode_<sha1 prefix>; the exact mapping back to job_id is written beside
    the batch input, and `job_id` stays the canonical key on every response record.
    """
    digest = hashlib.sha1(job["job_id"].encode("utf-8")).hexdigest()[:20]
    return f"{job['family']}_{job['mode'][:2]}_{digest}"


def check_custom_ids(pairs: dict) -> None:
    if len(set(pairs)) != len(pairs):
        raise SystemExit("custom_id collision inside one batch")
    for cid in pairs:
        if not CUSTOM_ID_RE.fullmatch(cid):
            raise SystemExit(f"custom_id {cid!r} outside [A-Za-z0-9_-]{{1,64}}")


_SCRIPT_COMMIT = None


def script_commit() -> str:
    global _SCRIPT_COMMIT
    if _SCRIPT_COMMIT is not None:
        return _SCRIPT_COMMIT
    try:
        out = subprocess.run(["git", "-C", str(pc.REPO), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, encoding="utf-8", timeout=10)
        _SCRIPT_COMMIT = out.stdout.strip() or "unknown"
    except Exception:
        _SCRIPT_COMMIT = "unknown"
    return _SCRIPT_COMMIT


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
    if provider in ("openai", "volcano"):
        # Volcano Ark speaks the OpenAI chat shape; only Anthropic differs.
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
                   usage_reasoning=((usage.get("output_tokens_details") or {}).get(
                       "thinking_tokens") or usage.get("reasoning_output_tokens")),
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
        # both files exist from the first write on, so a shard is never missing
        # one of the two append-only streams
        self.responses.touch(exist_ok=True)
        self.attempts.touch(exist_ok=True)
        self.lock = threading.Lock()

    def raw(self, provider: str, model: str, key: str, payload: dict) -> str:
        path = self.outdir / "probes" / provider / slug(model) / f"{slug(key)}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        return pc.rel(path)

    def response(self, record: dict) -> None:
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with self.lock:
            with self.responses.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(line)

    def attempt(self, record: dict) -> None:
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with self.lock:
            with self.attempts.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(line)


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
        "channel": channel_of(transport, job.get("channel")),
        "host": HOST_LABEL,
        "transport": transport,
        "repeat": job["repeat"],
        "mode": job["mode"],
        "family": job["family"],
        "task_id": job["task_id"],
        "condition": job["condition"],
        "policy": job["policy"],
        "analysis_eligible": False,
    }


# ---------------------------------------------------------------- batch registry


REGISTRY_SCHEMA = "pilot_batches/v1"


def _read_registry(path: Path) -> dict:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data.get("batches"), list):
            data["batches"] = []
        return data
    return {"schema": REGISTRY_SCHEMA, "batches": []}


def find_batch(path: Path, provider: str, model: str, label: str) -> dict | None:
    for entry in _read_registry(path).get("batches", []):
        key = (entry.get("provider"), entry.get("model"), entry.get("batch_label"))
        if key == (provider, model, label):
            return entry
    return None


def register_batch(path: Path, entry: dict) -> dict:
    """Upsert one batch the moment its id exists, before any polling starts.

    Written through a temp file and os.replace, so a crash mid-write cannot leave a
    half-parsed registry. This file is the only thing a later run needs in order to
    fetch results instead of resubmitting the same requests.
    """
    data = _read_registry(path)
    key = (entry.get("provider"), entry.get("model"), entry.get("batch_label"))
    data["batches"] = [b for b in data.get("batches", [])
                       if (b.get("provider"), b.get("model"),
                           b.get("batch_label")) != key]
    data["batches"].append(entry)
    data["updated_at_utc"] = utc()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return entry


def update_batch(path: Path, provider: str, model: str, label: str, **fields) -> None:
    entry = find_batch(path, provider, model, label)
    if entry is None:
        return
    entry.update(fields)
    register_batch(path, entry)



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


def openai_batch(jobs, model, client, writer, outdir, poll_seconds, poll_interval,
                 *, registry: Path, skip_ids: set, submit_only: bool = False) -> dict:
    """One batch per model, registered before polling.

    If the registry already holds a batch id for this model/label, the id is reused
    and nothing is uploaded or created again.
    """
    label = jobs[0]["batch_label"]
    lines = [{"custom_id": j["job_id"], "method": "POST",
              "url": "/v1/chat/completions", "body": j["payload"]} for j in jobs]
    payload = ("\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n").encode()
    input_path = outdir / "batch_input" / f"{label}.jsonl"
    input_path.parent.mkdir(parents=True, exist_ok=True)
    input_path.write_bytes(payload)

    entry = find_batch(registry, "openai", model["name"], label)
    reused = bool(entry and entry.get("batch_id"))
    if reused:
        batch_id = entry["batch_id"]
        submitted = entry.get("submitted_at_utc") or utc()
        print(json.dumps({"model": model["name"], "batch_id": batch_id,
                          "reused": True, "records": entry.get("records")},
                         ensure_ascii=False))
    else:
        up = client.post(f"{OPENAI_API}/files",
                         files={"file": (f"{label}.jsonl", payload, "application/jsonl")},
                         data={"purpose": "batch"})
        if up.status_code != 200:
            for job in jobs:
                if job["job_id"] in skip_ids:
                    continue
                writer.response(record(job, status="upload_failed", model=model,
                                       error={"upload": up.text[:800]},
                                       transport="openai_batch", result_type="errored"))
                skip_ids.add(job["job_id"])
            return {"model": model["name"], "error": up.text[:800]}
        file_id = up.json()["id"]
        submitted = utc()
        created = client.post(f"{OPENAI_API}/batches", json={
            "input_file_id": file_id, "endpoint": "/v1/chat/completions",
            "completion_window": "24h",
            "metadata": {"gate": "pilot", "model": model["name"], "label": label}})
        if created.status_code != 200:
            for job in jobs:
                if job["job_id"] in skip_ids:
                    continue
                writer.response(record(job, status="create_failed", model=model,
                                       error={"create": created.text[:800]},
                                       transport="openai_batch", result_type="errored"))
                skip_ids.add(job["job_id"])
            return {"model": model["name"], "error": created.text[:800]}
        batch = created.json()
        batch_id = batch["id"]
        register_batch(registry, {
            "provider": "openai", "model": model["name"], "batch_label": label,
            "api": "POST /v1/batches", "batch_id": batch_id,
            "input_file_id": file_id, "endpoint": "/v1/chat/completions",
            "records": len(lines), "custom_ids": [x["custom_id"] for x in lines],
            "input_path": pc.rel(input_path),
            "input_sha256": pc.sha256_text(payload.decode()),
            "submitted_at_utc": submitted, "status": batch.get("status")})
        print(json.dumps({"model": model["name"], "batch_id": batch_id,
                          "reused": False, "records": len(lines)}, ensure_ascii=False))
    if submit_only:
        return {"model": model["name"], "batch_id": batch_id, "reused": reused,
                "records": len(lines), "submitted": True, "polled": False}

    deadline = time.time() + poll_seconds
    last = {"id": batch_id, "status": "in_progress"}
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
    update_batch(registry, "openai", model["name"], label,
                 status=last.get("status"), final_status={k: last.get(k) for k in
                 ("status", "request_counts", "output_file_id", "error_file_id",
                  "completed_at")}, polled_at_utc=ended)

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
            if job is None or job["job_id"] in skip_ids:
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
            skip_ids.add(job["job_id"])

    terminal = last.get("status") in ("completed", "failed", "cancelled", "expired")
    if terminal:
        for job in jobs:
            if job["job_id"] in handled or job["job_id"] in skip_ids:
                continue
            result = {"expired": "expired", "cancelled": "canceled"}.get(
                last.get("status"), "errored")
            writer.response(record(job, status=f'batch_{last.get("status")}',
                                   batch_id=batch_id, custom_id=job["job_id"],
                                   submitted_at=submitted, ended_at=ended,
                                   result_type=result, model=model,
                                   error={"batch_status": last.get("status")},
                                   transport="openai_batch"))
            skip_ids.add(job["job_id"])
    return {"model": model["name"], "batch_id": batch_id, "reused": reused,
            "final_status": last.get("status"), "handled": len(handled),
            "left_open": 0 if terminal else len(jobs) - len(handled)}


# ---------------------------------------------------------------- Volcano


# A plain 429 is a rate signal and gets a short backoff. Only an explicit quota
# statement ("quota exhausted", "insufficient", 额度/余额不足) counts as the quota
# being spent, which is the only case that waits for the window to reset.
QUOTA_MARKERS = ("quota", "insufficient", "余额不足", "额度", "exhausted",
                 "limit exceeded")


def quota_exhausted(status: int, body: str) -> bool:
    """True when the service itself reports a spent quota.

    A plain 429 is a rate signal (backoff and retry). Only an explicit quota
    statement counts as the quota being spent.
    """
    low = (body or "").lower()
    if status not in (403, 429):
        return False
    return any(marker in low for marker in QUOTA_MARKERS)


def iter_model_chunks(path: Path, names: list[str], chunk_size: int,
                       limit: int = 0):
    """Stream the job file once and yield (model, chunk) pairs.

    The formal job file is 193 MB; on a small host it must not be parsed into
    memory at once. Only the selected models are kept, and only chunk_size of
    them at a time.
    """
    buffers: dict[str, list] = {n: [] for n in names}
    counts: collections.Counter = collections.Counter()
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            job = json.loads(line)
            model = job["model"]
            if model not in buffers:
                continue
            if limit and counts[model] >= limit:
                continue
            counts[model] += 1
            buffers[model].append(job)
            if len(buffers[model]) >= chunk_size:
                yield model, buffers[model]
                buffers[model] = []
    for model, buf in buffers.items():
        if buf:
            yield model, buf


def volcano_direct(jobs, model, client, writer, interval, resume, *, pacer=None,
                    concurrency: int = 1) -> dict:
    """Sequential or concurrent, paced calls with a quota watchdog.

    The pacer releases request slots at the configured rate and watches the
    Coding Plan windows. A 429 is a quota signal: the run pauses until the window
    recovers and the same job is retried, so no job is skipped. Transport failures
    keep the frozen ladder (three attempts, then stop) and leave the remaining jobs
    for a later run.
    """
    from concurrent.futures import ThreadPoolExecutor

    cfg = pc.load_json(pc.ENDPOINTS)["volcano"]
    pending = [j for j in jobs if j["job_id"] not in resume]
    if not pending:
        return {"model": model["name"], "sent": 0, "aborted": None}

    stop = threading.Event()
    abort = {"info": None}

    def one(job: dict) -> dict:
        attempt = 0
        quota_pauses = 0
        while True:
            if stop.is_set():
                return {"job_id": job["job_id"], "state": "aborted_by_peer"}
            if pacer is not None:
                pacer.slot()
                pacer.reserve()      # advisory counter only; never blocks
            else:
                time.sleep(interval)
            attempt += 1
            started = utc()
            t0 = time.perf_counter()
            try:
                r = client.post("/chat/completions", json=job["payload"])
            except Exception as exc:
                writer.attempt({"job_id": job["job_id"], "attempt": attempt,
                                "status": "transport_error",
                                "error": f"{type(exc).__name__}: {exc}", "at_utc": utc()})
                if attempt < 3:
                    time.sleep([5.0, 15.0][attempt - 1])
                    continue
                writer.response(record(
                    job, status="transport_error", attempt=attempt,
                    started_at=started,
                    error={"transport": f"{type(exc).__name__}: {exc}"},
                    result_type="errored", model=model, transport="volcano_direct"))
                stop.set()
                abort["info"] = {"job_id": job["job_id"],
                                 "error": f"{type(exc).__name__}: {exc}",
                                 "attempts": attempt, "at_utc": utc()}
                return {"job_id": job["job_id"], "state": "transport_error"}

            payload = r.json() if r.text else None
            ended = utc()
            raw_file = writer.raw(model["provider"], model["name"], job["job_id"], {
                "job_id": job["job_id"], "request_body": job["payload"],
                "http_status": r.status_code, "response_body": payload, "at_utc": ended})

            body_text = r.text[:2000] if r.text else ""
            if r.status_code == 429 or quota_exhausted(r.status_code, body_text):
                writer.attempt({"job_id": job["job_id"], "attempt": attempt,
                                "status": "quota_signal",
                                "http_status": r.status_code,
                                "body_head": body_text[:200], "at_utc": utc()})
                quota_pauses += 1
                if pacer is not None and quota_pauses <= 200:
                    if quota_exhausted(r.status_code, body_text):
                        # the service says the quota is spent: wait for the window
                        pacer.pause_for_quota("quota exhausted response")
                        pacer.reset_backoff()
                    else:
                        delay = pacer.backoff_pause(
                            f"{r.status_code} on {job['job_id']} "
                            f"(attempt {quota_pauses})")
                        print(f"[quota] {r.status_code} on {job['job_id']}; waited "
                              f"{delay:.0f}s, the same job is retried")
                    continue
                writer.response(record(
                    job, status="http_error", attempt=attempt,
                    response=payload if isinstance(payload, dict) else r.text[:2000],
                    started_at=started, ended_at=ended, result_type="errored",
                    model=model, transport="volcano_direct"))
                rec = writer
                return {"job_id": job["job_id"], "state": "http_error_429"}

            if r.status_code == 200 and isinstance(payload, dict):
                rec = record(job, status="completed", attempt=attempt,
                             response=payload, started_at=started, ended_at=ended,
                             result_type="succeeded", model=model,
                             transport="volcano_direct")
                rec["endpoint_id"] = cfg.get("endpoint_id")
                rec["raw_file"] = raw_file
                rec["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
                # per-request returned-model check: the alias recorded in config is
                # what the service is expected to answer with
                expected = ((cfg.get("models") or {}).get(model["name"]) or {}).get(
                    "returned_model_probe")
                rec["returned_model_expected"] = expected
                rec["returned_model_matches"] = (None if not expected
                                                 else payload.get("model") == expected)
                writer.response(rec)
                if pacer is not None:
                    pacer.reset_backoff()
                return {"job_id": job["job_id"], "state": "completed"}

            if r.status_code in (500, 502, 503, 504) and attempt < 3:
                writer.attempt({"job_id": job["job_id"], "attempt": attempt,
                                "status": "http_retry", "http_status": r.status_code,
                                "at_utc": utc()})
                time.sleep([5.0, 15.0][attempt - 1])
                continue

            rec = record(job, status="http_error", attempt=attempt,
                         response=payload if isinstance(payload, dict) else r.text[:2000],
                         started_at=started, ended_at=ended, result_type="errored",
                         model=model, transport="volcano_direct")
            rec["http_status"] = r.status_code
            rec["raw_file"] = raw_file
            writer.response(rec)
            return {"job_id": job["job_id"], "state": "http_error"}

    started_all = utc()
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        results = list(pool.map(one, pending))
    ended_all = utc()

    states = {}
    for item in results:
        states[item["state"]] = states.get(item["state"], 0) + 1
    note = {"model": model["name"], "sent": len(pending), "states": states,
            "aborted": abort["info"], "started_at_utc": started_all,
            "ended_at_utc": ended_all,
            "concurrency": max(1, concurrency),
            "pacer": pacer.snapshot() if pacer is not None else None}
    if abort["info"]:
        note["jobs_left"] = sum(1 for item in results
                                if item["state"] == "aborted_by_peer")
        note["rule"] = ("transport_retry allows at most two resubmissions; the run "
                        "stops here and the remaining jobs go to the next run")
        path = writer.outdir / "transport_abort.json"
        path.write_text(json.dumps(note, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
    print(json.dumps(note, ensure_ascii=False))
    return note


# ---------------------------------------------------------------- Anthropic batches


def anthropic_batch(jobs, model, outdir: Path, *, plan_only: bool, writer=None,
                    client=None, poll_seconds: int = 7200,
                    poll_interval: int = 60, registry: Path | None = None,
                    skip_ids: set | None = None,
                    submit_only: bool = False) -> dict:
    """Anthropic Message Batches envelope: {"custom_id", "params"} per line.

    plan_only writes the JSONL and stops. The live path posts to
    /v1/messages/batches and registers the id before polling, so a later run can
    read results_url instead of submitting again; the credential lives only in the
    client headers and is never written or printed.
    """
    skip_ids = skip_ids if skip_ids is not None else set()
    sent = [j for j in jobs if j["payload"] is not None]
    cid_of = {batch_custom_id(j): j for j in sent}
    check_custom_ids(cid_of)
    lines = [{"custom_id": cid, "params": j["payload"]} for cid, j in cid_of.items()]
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
    map_path = outdir / "batch_input" / f"{label}_custom_ids.json"
    map_path.write_text(json.dumps({
        "schema": "custom_id_map/v1",
        "note": "Anthropic requires custom_id in [A-Za-z0-9_-]{1,64}; job_id is the "
                "canonical key and is unchanged on every response record",
        "map": {cid: j["job_id"] for cid, j in cid_of.items()}},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (outdir / "batch_input" / f"{label}_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if plan_only:
        return manifest

    if not lines:
        manifest["note"] = "no sendable request; all jobs structural_missing"
        return manifest

    entry = find_batch(registry, "anthropic", model["name"], label) if registry else None
    reused = bool(entry and entry.get("batch_id"))
    if reused:
        batch_id = entry["batch_id"]
        submitted = entry.get("submitted_at_utc") or utc()
        manifest.update(batch_id=batch_id, reused=True)
        print(json.dumps({"model": model["name"], "batch_id": batch_id,
                          "reused": True, "records": len(lines)}, ensure_ascii=False))
    else:
        submitted = utc()
        created = client.post("/messages/batches", json={"requests": lines})
        if created.status_code != 200:
            for job in sent:
                if job["job_id"] in skip_ids:
                    continue
                writer.response(record(job, status="create_failed", model=model,
                                       transport="anthropic_batch",
                                       error={"create": created.text[:800]},
                                       result_type="errored"))
                skip_ids.add(job["job_id"])
            manifest["error"] = created.text[:800]
            return manifest
        batch = created.json()
        batch_id = batch["id"]
        register_batch(registry, {
            "provider": "anthropic", "model": model["name"], "batch_label": label,
            "api": "POST /v1/messages/batches", "batch_id": batch_id,
            "requested_model": model["request_id"], "records": len(lines),
            "custom_ids": [x["custom_id"] for x in lines],
            "custom_id_map": pc.rel(map_path),
            "input_path": pc.rel(path), "input_sha256": manifest["sha256"],
            "submitted_at_utc": submitted,
            "processing_status": batch.get("processing_status")})
        print(json.dumps({"model": model["name"], "batch_id": batch_id,
                          "reused": False, "records": len(lines)}, ensure_ascii=False))
        manifest.update(batch_id=batch_id, reused=False)
    if submit_only:
        manifest["polled"] = False
        return manifest

    deadline = time.time() + poll_seconds
    last = {"id": batch_id, "processing_status": "in_progress"}
    while time.time() < deadline:
        time.sleep(poll_interval)
        got = client.get(f"/messages/batches/{batch_id}")
        if got.status_code == 200:
            last = got.json()
            if last.get("processing_status") == "ended":
                break
    ended = utc()
    writer.raw(model["provider"], model["name"], f"batch_{batch_id}",
               {"create": last, "request_lines": len(lines),
                "input_sha256": pc.sha256_text(path.read_text(encoding="utf-8")),
                "at_utc": ended})
    update_batch(registry, "anthropic", model["name"], label,
                 processing_status=last.get("processing_status"),
                 request_counts=last.get("request_counts"),
                 results_url=last.get("results_url"), polled_at_utc=ended)
    results_url = last.get("results_url")
    if not results_url:
        manifest["error"] = "batch ended without results_url"
        return manifest
    text = client.get(results_url).text
    (outdir / "probes" / model["provider"] / slug(model["name"])
     / f"batch_{batch_id}.jsonl").write_text(text, encoding="utf-8")
    by_cid = dict(cid_of)
    handled = set()
    for line in text.splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        job = by_cid.get(item.get("custom_id"))
        if job is None or job["job_id"] in skip_ids:
            continue
        result = item.get("result") or {}
        kind = result.get("type")
        payload = result.get("message") if kind == "succeeded" else result.get("error")
        rec = record(job, status="completed" if kind == "succeeded" else f"batch_{kind}",
                     response=payload, batch_id=batch_id,
                     custom_id=item.get("custom_id"),
                     submitted_at=submitted, ended_at=ended, result_type=kind,
                     model=model, transport="anthropic_batch")
        rec["raw_file"] = pc.rel(outdir / "probes" / model["provider"]
                                 / slug(model["name"]) / f"batch_{batch_id}.jsonl")
        writer.response(rec)
        handled.add(job["job_id"])
        skip_ids.add(job["job_id"])
    for job in sent:
        if job["job_id"] in handled or job["job_id"] in skip_ids:
            continue
        writer.response(record(job, status="batch_missing_record", batch_id=batch_id,
                               custom_id=batch_custom_id(job), submitted_at=submitted,
                               ended_at=ended, result_type="errored", model=model,
                               error={"batch": "no result line"},
                               transport="anthropic_batch"))
        skip_ids.add(job["job_id"])
    manifest["handled"] = len(handled)
    manifest["final_status"] = last.get("processing_status")
    return manifest


# ---------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", default=str(HERE / "jobs.jsonl"))
    ap.add_argument("--outdir", default=str(DEFAULT_OUT),
                    help="legacy single directory; batch_input and raw probes now go "
                         "to <runs-root>/<channel>/")
    ap.add_argument("--runs-root", default=str(HERE / "runs"),
                    help="one shard per channel: openai/, anthropic/, volcano/")
    ap.add_argument("--host-label", default=None,
                    help="label stored on every record (default: hostname)")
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
    ap.add_argument("--rpm", type=float, default=None,
                    help="optional fixed requests per minute for the Volcano leg; "
                         "unset means no fixed rate, only the plan windows pace the run")
    ap.add_argument("--jobs-chunk", type=int, default=2000,
                    help="stream the job file in chunks of this size (0 = load it all)")
    ap.add_argument("--concurrency", type=int, default=16,
                    help="requests in flight (Volcano leg)")
    ap.add_argument("--quota-limits", default="5h=6000,week=45000,month=90000",
                    help="plan window limits, e.g. 5h=6000,week=45000,month=90000")
    ap.add_argument("--quota-window-seconds", type=int, default=5 * 3600,
                    help="length of the rolling 5-hour window; shorter values exist "
                         "only for the smoke test of the pause/resume path")
    ap.add_argument("--registry", default=str(HERE / "batches_submitted.json"),
                    help="batch id ledger; written before polling so a later run "
                         "resumes instead of resubmitting")
    ap.add_argument("--submit-only", action="store_true",
                    help="create and register batches, then return without polling")
    args = ap.parse_args()
    global HOST_LABEL
    HOST_LABEL = args.host_label or os.environ.get("PILOT_HOST_LABEL") \
        or socket.gethostname()

    jobs_path = Path(args.jobs)
    if not jobs_path.exists():
        raise SystemExit(f"{jobs_path} missing; run pilot_prepare.py first")
    catalog = {m["name"]: m for m in pc.model_catalog()}
    stream_mode = (args.provider == "volcano" and args.jobs_chunk > 0)
    if stream_mode:
        # the formal job file is 193 MB: stream it instead of parsing it whole
        jobs = None
        names = sorted(n for n, m in catalog.items()
                       if m["provider"] == "volcano" and m.get("in_scope", True))
        if args.models:
            wanted = {x.strip() for x in args.models.split(",") if x.strip()}
            names = [n for n in names if n in wanted]
        if not names:
            raise SystemExit("no model selected")
    else:
        jobs = load_jobs(jobs_path)
        names = sorted({j["model"] for j in jobs})
    if not stream_mode:
        if args.models:
            wanted = {x.strip() for x in args.models.split(",") if x.strip()}
            names = [n for n in names if n in wanted]
        if args.provider != "all":
            names = [n for n in names if catalog[n]["provider"] == args.provider]
    if not names:
        raise SystemExit("no model selected")
    if args.limit and not stream_mode:
        # the limit applies after the model selection, so a smoke test can ask
        # for N jobs of one model instead of the first N of the whole file
        jobs = [j for j in jobs if j["model"] in names][:args.limit]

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

    runs_root = Path(args.runs_root)
    # every channel shard carries both append-only streams from the first run on
    for name_ in ("openai", "anthropic", "volcano"):
        shard_dir = runs_root / name_
        shard_dir.mkdir(parents=True, exist_ok=True)
        (shard_dir / "responses.jsonl").touch(exist_ok=True)
        (shard_dir / "http_attempts.jsonl").touch(exist_ok=True)
    registry = Path(args.registry)
    already = {r["job_id"] for r in shard_records(runs_root)
               if r.get("status") in ("completed", "structural_missing")}

    if stream_mode:
        shard = runs_root / "volcano"
        shard.mkdir(parents=True, exist_ok=True)
        writer = Writer(shard)
        pacer = None
        if args.concurrency > 1 or args.rpm or args.quota_limits:
            from volcano_pacer import QuotaPacer
            limits = {}
            for item in (args.quota_limits or "").split(","):
                if "=" in item:
                    k, v = item.split("=", 1)
                    limits[k.strip()] = int(v)
            pacer = QuotaPacer(rpm=args.rpm, concurrency=args.concurrency,
                               state_path=shard / "quota_state.json",
                               limits=limits,
                               window_seconds=args.quota_window_seconds)
            print(json.dumps({"pacer": pacer.snapshot()}, ensure_ascii=False))
        clients: dict[str, object] = {}
        cfg = pc.load_json(pc.ENDPOINTS)["volcano"]
        for model_name, chunk in iter_model_chunks(jobs_path, names, args.jobs_chunk,
                                                    args.limit):
            model = catalog[model_name]
            if model_name not in clients:
                clients[model_name] = httpx.Client(
                    base_url=cfg["base_url"], proxy=args.proxy or None, timeout=300,
                    headers={"Authorization": f"Bearer {os.environ[cfg['api_key_env']]}",
                             "Content-Type": "application/json"})
            todo = [j for j in chunk if j["job_id"] not in already]
            volcano_direct(todo, model, clients[model_name], writer,
                           args.rate_limit_seconds, already, pacer=pacer,
                           concurrency=args.concurrency)
            already.update(j["job_id"] for j in todo)
        for client in clients.values():
            client.close()
        counts = {}
        for rec in shard_records(runs_root):
            counts[rec["status"]] = counts.get(rec["status"], 0) + 1
        print(json.dumps({"runs_root": pc.rel(runs_root), "responses": counts,
                          "shards": [pc.rel(p) for p in
                                     sorted(runs_root.glob("*/responses.jsonl"))]},
                         ensure_ascii=False, indent=1))
        return 0

    for name in names:
        model = catalog[name]
        shard = runs_root / channel_of(None, model["provider"] + "_")
        shard.mkdir(parents=True, exist_ok=True)
        writer = Writer(shard)
        todo = [j for j in jobs if j["model"] == name and j["job_id"] not in already]
        structural = [j for j in todo if j.get("structural_missing")]
        for job in structural:
            writer.response(record(job, status="structural_missing", model=model,
                                   error={"reason": "mode unsupported by the service"},
                                   transport=model["provider"]))
            already.add(job["job_id"])
        todo = [j for j in todo if not j.get("structural_missing")]
        if not todo:
            continue
        if model["provider"] == "anthropic":
            key = os.environ.get("ANTHROPIC_API_KEY")
            if not key:
                raise SystemExit("ANTHROPIC_API_KEY missing")
            client = httpx.Client(base_url="https://api.anthropic.com/v1", timeout=300,
                                  proxy=args.proxy or None,
                                  headers={"x-api-key": key,
                                           "anthropic-version": "2023-06-01",
                                           "content-type": "application/json"})
            manifest = anthropic_batch(todo, model, shard, plan_only=False,
                                       writer=writer, client=client,
                                       poll_seconds=args.poll_seconds,
                                       poll_interval=args.poll_interval,
                                       registry=registry, skip_ids=already,
                                       submit_only=args.submit_only)
            print(json.dumps({k: manifest.get(k) for k in
                              ("model", "batch_id", "reused", "records",
                               "structural_missing", "final_status", "error")},
                             ensure_ascii=False))
            continue
        if model["provider"] == "openai":
            client = httpx.Client(proxy=args.proxy or None, timeout=300,
                                  headers={"Authorization":
                                           f"Bearer {os.environ['OPENAI_API_KEY']}"})
            if all(j["channel"] == "openai_batch" for j in todo):
                openai_batch(todo, model, client, writer, shard, args.poll_seconds,
                             args.poll_interval, registry=registry, skip_ids=already,
                             submit_only=args.submit_only)
            else:
                openai_direct(todo, model, client, writer, already)
            continue
        if args.submit_only:
            print(json.dumps({"model": name,
                              "skipped": "submit_only covers batch providers only"},
                             ensure_ascii=False))
            continue
        cfg = pc.load_json(pc.ENDPOINTS)["volcano"]
        client = httpx.Client(base_url=cfg["base_url"], proxy=args.proxy or None,
                              timeout=300,
                              headers={"Authorization":
                                       f"Bearer {os.environ[cfg['api_key_env']]}",
                                       "Content-Type": "application/json"})
        pacer = None
        if args.concurrency > 1 or args.rpm or args.quota_limits:
            from volcano_pacer import QuotaPacer
            limits = {}
            for item in (args.quota_limits or "").split(","):
                if "=" in item:
                    k, v = item.split("=", 1)
                    limits[k.strip()] = int(v)
            pacer = QuotaPacer(rpm=args.rpm, concurrency=args.concurrency,
                               state_path=shard / "quota_state.json",
                               limits=limits,
                               window_seconds=args.quota_window_seconds)
            print(json.dumps({"pacer": pacer.snapshot()}, ensure_ascii=False))
        volcano_direct(todo, model, client, writer, args.rate_limit_seconds, already,
                       pacer=pacer, concurrency=args.concurrency)

    counts = {}
    for rec in shard_records(runs_root):
        counts[rec["status"]] = counts.get(rec["status"], 0) + 1
    print(json.dumps({"runs_root": pc.rel(runs_root), "responses": counts,
                      "shards": [pc.rel(p) for p in
                                 sorted(runs_root.glob("*/responses.jsonl"))]},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

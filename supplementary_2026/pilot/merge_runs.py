"""Merge the per-channel shards into the single file the scorer reads.

Shards are append-only and may hold more than one record per job_id (a retried
job). The merged file is rebuilt from scratch every run: for each job_id the last
record among the shards wins, ordered by job_id, so `pilot/responses.jsonl` is a
deterministic function of (shards, job list) and never drifts by accretion.

Usage:
    python merge_runs.py [--runs-root runs] [--extra-runs-root other_runs]...
                         [--out responses.jsonl] [--manifest responses_merge.json]

Extra roots are read before the primary root. The primary shard therefore stays
authoritative for any job_id it already holds (for example, seeded duplicates in
a tail shard), while records present only in an extra root are still merged.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rel_path(path: Path) -> str:
    """Repo-relative path when the file is inside the repo, else the given path.

    The runs root may be given as a relative path, so the manifest must not
    assume every shard lives under the repository.
    """
    try:
        return str(path.resolve().relative_to(HERE.parent.parent)).replace(chr(92), "/")
    except ValueError:
        return str(path).replace(chr(92), "/")


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


DERIVED = ("finish_reason", "content_text", "tool_calls", "usage_input",
           "usage_output", "usage_reasoning")


def fill_derived(rec: dict) -> int:
    """Fill the columns an OpenAI-shaped body carries, when they are null.

    Volcano records written before `normalise()` treated that provider as
    Anthropic carry nulls there although the raw body has the values. The shard
    stays append-only; the derived file gets the values, and the manifest counts
    how many records needed this.
    """
    body = rec.get("response")
    if not isinstance(body, dict) or not body.get("choices"):
        return 0
    choice = body["choices"][0] or {}
    message = choice.get("message") or {}
    usage = body.get("usage") or {}
    filled = 0
    wanted = {
        "finish_reason": choice.get("finish_reason"),
        "content_text": message.get("content"),
        "tool_calls": message.get("tool_calls"),
        "usage_input": usage.get("prompt_tokens"),
        "usage_output": usage.get("completion_tokens"),
        "usage_reasoning": (usage.get("completion_tokens_details") or {}).get(
            "reasoning_tokens"),
    }
    for key, value in wanted.items():
        # Volcano records written under the old branch carry "" for content_text,
        # not null, so an empty string counts as missing here too.
        missing = rec.get(key) is None or rec.get(key) == ""
        if missing and value is not None:
            rec[key] = value
            filled += 1
    if rec.get("returned_model") is None and body.get("model"):
        rec["returned_model"] = body["model"]
    return filled


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-root", default=str(HERE / "runs"))
    ap.add_argument("--extra-runs-root", action="append", default=[])
    ap.add_argument("--out", default=str(HERE / "responses.jsonl"))
    ap.add_argument("--manifest", default=str(HERE / "responses_merge.json"))
    args = ap.parse_args()

    runs_root = Path(args.runs_root)
    extra_roots = [Path(x) for x in args.extra_runs_root]
    shards: list[tuple[str, Path]] = []
    seen_keys: set[str] = set()
    for root in [*extra_roots, runs_root]:
        for shard in sorted(root.glob("*/responses.jsonl")):
            key = shard.parent.name if root == runs_root else f"{root.name}/{shard.parent.name}"
            if key in seen_keys:
                raise SystemExit(f"duplicate shard key {key!r}; cannot merge unambiguously")
            seen_keys.add(key)
            shards.append((key, shard))

    merged: dict[str, dict] = {}
    per_shard = {}
    dupes = collections.Counter()
    derived = collections.Counter()
    for key, shard in shards:
        rows = load_jsonl(shard)
        for rec in rows:
            n = fill_derived(rec)
            if n:
                derived[key] += 1
        per_shard[key] = {
            "file": rel_path(shard),
            "records": len(rows),
            "sha256": hashlib.sha256(shard.read_bytes()).hexdigest(),
            "statuses": dict(collections.Counter(r["status"] for r in rows)),
        }
        for rec in rows:
            if rec["job_id"] in merged:
                dupes[key] += 1
            merged[rec["job_id"]] = rec

    out = Path(args.out)
    lines = [json.dumps(merged[k], ensure_ascii=False) for k in sorted(merged)]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    manifest = {
        "schema": "pilot_responses_merge/v1",
        "runs_root": rel_path(runs_root),
        "extra_runs_roots": [rel_path(r) for r in extra_roots],
        "shards": per_shard,
        "shard_read_order": [key for key, _ in shards],
        "n_shard_files": len(shards),
        "n_records_in_shards": sum(v["records"] for v in per_shard.values()),
        "n_jobs_merged": len(merged),
        "superseded_records": dict(dupes),
        "derived_from_raw_body": dict(derived),
        "derived_columns": list(DERIVED),
        "rule": ("last record per job_id wins; extra roots read before primary; "
                 "output ordered by job_id"),
        "out": rel_path(out),
        "out_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        "out_lines": len(lines),
    }
    Path(args.manifest).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8", newline="\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

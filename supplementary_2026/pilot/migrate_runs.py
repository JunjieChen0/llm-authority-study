"""One-off split of the pre-layout records into per-channel shards.

pilot/run/responses.jsonl was written before the channel layout existed. This
script copies every line into runs/<channel>/responses.jsonl verbatim, adding only
two bookkeeping fields (`channel`, `host`), and records what it did. The source
file is left untouched.
"""

from __future__ import annotations

import collections
import hashlib
import json
import socket
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "run" / "responses.jsonl"
RUNS = HERE / "runs"
HOST = socket.gethostname()


def channel_of(record: dict) -> str:
    text = record.get("transport") or record.get("channel") or "unknown"
    return text.split("_")[0]


def main() -> int:
    lines = [json.loads(x) for x in SRC.read_text(encoding="utf-8").splitlines() if x.strip()]
    src_sha = hashlib.sha256(SRC.read_bytes()).hexdigest()
    by_channel = collections.defaultdict(list)
    for rec in lines:
        by_channel[channel_of(rec)].append(rec)

    summary = {}
    for channel, records in sorted(by_channel.items()):
        out = RUNS / channel / "responses.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("a", encoding="utf-8", newline="\n") as fh:
            for rec in records:
                rec = dict(rec)
                rec.setdefault("channel", channel)
                rec.setdefault("host", HOST)
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        summary[channel] = {
            "records": len(records),
            "statuses": dict(collections.Counter(r["status"] for r in records)),
            "file": str(out.relative_to(HERE.parent.parent)).replace("\\", "/"),
            "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        }

    manifest = {
        "schema": "pilot_runs_migration/v1",
        "at_utc": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(timespec="seconds"),
        "source": {"path": "supplementary_2026/pilot/run/responses.jsonl",
                   "sha256": src_sha, "records": len(lines), "left_untouched": True},
        "added_fields": ["channel", "host"],
        "host": HOST,
        "channels": summary,
        "note": "runs/<channel>/responses.jsonl is the canonical store from now on; "
                "pilot/run/ is kept only because it holds the batch input files and "
                "raw probe responses written before this layout existed",
    }
    (RUNS / "_migration.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        newline="\n")
    print(json.dumps(manifest, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

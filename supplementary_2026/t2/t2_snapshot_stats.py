"""T2 step 1 (G3): read-only WTQ snapshot statistics. No model calls.

Counts numeric-answer test questions whose table text is <= 4000 characters,
using the WTQ .table Markdown format that matches validation/source/table_test.jsonl.
Checks whether the 24 original E2 tables can be located in the WTQ snapshot.
"""
import csv
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "sources/WikiTableQuestions-1.0.2-compact.zip"
VALIDATION_CASES = ROOT.parent / "validation/cases.json"
OUT = ROOT / "t2/t2_snapshot_stats.json"
NUMERIC = re.compile(r"-?\d+(?:\.\d+)?")


def norm(s):
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip().lower()


def main():
    z = zipfile.ZipFile(ZIP)
    tsv = z.read("WikiTableQuestions/data/pristine-unseen-tables.tsv").decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(tsv), delimiter="\t"))
    eligible = []
    table_by_id = {}
    for r in rows:
        path = "WikiTableQuestions/" + r["context"]
        table_path = path.rsplit(".", 1)[0] + ".table"
        if table_path not in z.namelist():
            continue
        table = z.read(table_path).decode("utf-8")
        table_by_id[r["id"]] = table
        if NUMERIC.fullmatch(r["targetValue"].strip()) and len(table) <= 4000:
            eligible.append({
                "id": r["id"],
                "utterance": r["utterance"],
                "targetValue": r["targetValue"],
                "table_path": table_path,
                "table_sha256": hashlib.sha256(table.encode("utf-8")).hexdigest(),
                "table_chars": len(table),
            })
    tables_by_hash = {}
    for r in eligible:
        tables_by_hash.setdefault(r["table_sha256"], []).append(r["id"])

    orig = json.loads(VALIDATION_CASES.read_text(encoding="utf-8"))
    seen_tasks = set()
    match = []
    for c in orig:
        if c["task_id"] in seen_tasks:
            continue
        seen_tasks.add(c["task_id"])
        h = hashlib.sha256(c["table"].encode("utf-8")).hexdigest()
        hit = tables_by_hash.get(h)
        method = "exact_sha256" if hit else None
        # Also try normalized comparison against all eligible tables.
        if not hit:
            nc = norm(c["table"])
            hit = []
            for r in eligible:
                if norm(z.read(r["table_path"]).decode("utf-8")) == nc:
                    hit.append(r["id"])
            if hit:
                method = "normalized"
        match.append({
            "task_id": c["task_id"],
            "found": bool(hit),
            "method": method,
            "matches": hit[:5],
        })
    assert len(match) == 24

    report = {
        "source_url": "https://github.com/ppasupat/WikiTableQuestions/releases/download/v1.0.2/WikiTableQuestions-1.0.2-compact.zip",
        "snapshot_file": "sources/WikiTableQuestions-1.0.2-compact.zip",
        "snapshot_bytes": ZIP.stat().st_size,
        "snapshot_sha256": hashlib.sha256(ZIP.read_bytes()).hexdigest(),
        "release_tag": "v1.0.2",
        "test_split": "pristine-unseen-tables.tsv",
        "test_questions_total": len(rows),
        "eligible_numeric_le4000": len(eligible),
        "eligible_unique_tables": len(tables_by_hash),
        "context_conversion_rule": (
            "Use the WTQ <table>.table companion file verbatim. It is pipe-delimited Markdown "
            "with a header row and cells padded to column width, the same representation as "
            "validation/source/table_test.jsonl context. Length is Python len() of the decoded "
            "UTF-8 string, matching validation/run_validation.py."
        ),
        "original_24_matches": match,
        "original_24_matched_count": sum(1 for m in match if m["found"]),
        "original_24_match_methods": {
            "exact_sha256": sum(1 for m in match if m["method"] == "exact_sha256"),
            "normalized": sum(1 for m in match if m["method"] == "normalized"),
            "not_found": sum(1 for m in match if not m["found"]),
        },
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "url": report["source_url"],
        "sha256": report["snapshot_sha256"],
        "bytes": report["snapshot_bytes"],
        "test_total": len(rows),
        "eligible": len(eligible),
        "unique_tables": len(tables_by_hash),
        "matched_24": report["original_24_matched_count"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

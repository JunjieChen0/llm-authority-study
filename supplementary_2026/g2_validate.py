"""G2 gate: schema-valid responses must be accepted by the task scorer.

Uses the shipped scorer functions extracted by AST (as qa/audit_replay.py does),
so the check runs against the real scoring code without importing matplotlib/numpy.
No model calls.
"""
from pathlib import Path
import ast
import hashlib
import importlib.metadata
import importlib.util
import json
import platform
import re
from decimal import Decimal, InvalidOperation

from jsonschema import Draft202012Validator

OUT = Path("E:/jyy/supplementary_2026_draft")
REPO = Path("E:/jyy/llm-authority-study")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_functions(path: Path, names):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(functions) == len(names), (path, names)
    namespace = {"json": json, "re": re, "Decimal": Decimal, "InvalidOperation": InvalidOperation}
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
    return namespace


T1 = load_functions(REPO / "analyze.py", ["parse", "evaluate"])
T2 = load_functions(REPO / "additional_experiments/20261123/scoring.py", ["parse", "number", "score"])
spec = importlib.util.spec_from_file_location("t3_scorer", OUT / "schemas/t3_scorer.py")
T3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T3)

SCHEMA_PATHS = {
    "T1": OUT / "schemas/T1.json",
    "T2": OUT / "schemas/T2.json",
    "T3": OUT / "schemas/T3.json",
}
schemas = {}
for family, path in SCHEMA_PATHS.items():
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    schemas[family] = Draft202012Validator(schema)

fixtures_doc = json.loads((OUT / "fixtures/schema_roundtrip.json").read_text(encoding="utf-8"))
results = []
for f in fixtures_doc["fixtures"]:
    family = f["family"]
    obj = f["object"]
    case = f["case"]
    errors = list(schemas[family].iter_errors(obj))
    schema_valid = not errors
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if family == "T1":
        parsed = T1["parse"](text)
        scorer_valid = parsed is not None and T1["evaluate"](parsed, case)["schema_valid"]
    elif family == "T2":
        parsed = T2["parse"](text)
        scorer_valid = parsed is not None and T2["score"](parsed, case)["schema_valid"]
    else:
        parsed = T3.parse(text)
        scorer_valid = parsed is not None and T3.score(parsed, case)["schema_valid"]
    expected = f["schema_valid"]
    ok = schema_valid == expected and scorer_valid == expected
    results.append({
        "id": f["id"],
        "family": family,
        "expected_schema_valid": expected,
        "schema_valid": schema_valid,
        "scorer_accepts": scorer_valid,
        "pass": ok,
        "schema_errors": [e.message for e in errors[:3]],
        "note": f["note"],
    })

all_pass = all(r["pass"] for r in results)
report = {
    "gate": "G2",
    "status": "pass" if all_pass else "fail",
    "fixtures_total": len(results),
    "schema_valid_count": sum(r["schema_valid"] for r in results),
    "scorer_accept_count": sum(r["scorer_accepts"] for r in results),
    "implication_checked": "schema_valid == True implies scorer_accepts == True for every fixture",
    "per_fixture": results,
    "library_versions": {
        "jsonschema": importlib.metadata.version("jsonschema"),
        "python": platform.python_version(),
    },
    "input_hashes": {
        "protocol_draft.json": digest(OUT / "protocol_draft.json"),
        "fixtures/schema_roundtrip.json": digest(OUT / "fixtures/schema_roundtrip.json"),
        "schemas/T1.json": digest(SCHEMA_PATHS["T1"]),
        "schemas/T2.json": digest(SCHEMA_PATHS["T2"]),
        "schemas/T3.json": digest(SCHEMA_PATHS["T3"]),
        "schemas/t3_scorer.py": digest(OUT / "schemas/t3_scorer.py"),
        "repo/analyze.py": digest(REPO / "analyze.py"),
        "repo/additional_experiments/20261123/scoring.py": digest(REPO / "additional_experiments/20261123/scoring.py"),
    },
    "model_calls": 0,
    "caveat": "T3 scorer is provisional and must be frozen with the T3 generator; G2 only checks schema-to-scorer consistency.",
}
(OUT / "g2_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

manifest_path = OUT / "frozen_files_sha256.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
manifest["pending"] = [
    e for e in manifest["pending"]
    if e["path"] != "schemas/*.json" and e.get("status") != "generated_g2"
]
for rel in [
    "schemas/T1.json",
    "schemas/T2.json",
    "schemas/T3.json",
    "schemas/t3_scorer.py",
    "fixtures/schema_roundtrip.json",
    "g2_report.json",
]:
    path = OUT / rel
    manifest["pending"].append({
        "path": rel,
        "bytes": path.stat().st_size,
        "sha256": digest(path),
        "status": "generated_g2",
    })
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(json.dumps({
    "gate": "G2",
    "status": report["status"],
    "passed": sum(r["pass"] for r in results),
    "total": len(results),
    "failed_ids": [r["id"] for r in results if not r["pass"]],
    "g2_report_sha256": digest(OUT / "g2_report.json"),
    "manifest_sha256": digest(manifest_path),
}, ensure_ascii=False))

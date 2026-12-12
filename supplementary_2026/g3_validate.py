"""G3 validation: two fresh processes per generator with PYTHONHASHSEED 0 and 1.

Compares output bytes across seeds and against the committed files. Also
spot-checks T1/T2 scorers with expected answers as model output. No model calls.
"""
import ast
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[0]
REPO = ROOT.parent
T3_EXPECTED = "34a9ffc9c10227367cbcfbe11943a5d39c369623385eb449f160af9f8044ff73"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run_gen(script, out_rel, seed, dest):
    env = dict(os.environ, PYTHONHASHSEED=str(seed))
    dest.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"generator failed: {script} seed={seed}: {proc.stderr}")
    src = ROOT / out_rel
    target = dest / Path(out_rel).name
    target.write_bytes(src.read_bytes())
    return sha(target)


def load_functions(path, names):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    namespace = {"json": json, "re": __import__("re"), "Decimal": Decimal, "InvalidOperation": InvalidOperation}
    exec(compile(ast.Module(body=funcs, type_ignores=[]), str(path), "exec"), namespace)
    return namespace


def main():
    report = {"gate": "G3", "generators": {}, "spot_checks": {}, "model_calls": 0}
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        specs = [
            ("T1", ROOT / "t1/t1_generator.py", "t1/cases_T1.json"),
            ("T2", ROOT / "t2/t2_generator.py", "t2/candidates_T2.json"),
            ("T3", ROOT / "t3/t3_generator.py", "t3/cases_T3.json"),
        ]
        for name, script, out_rel in specs:
            committed = sha(ROOT / out_rel)
            h0 = run_gen(script, out_rel, 0, base / name / "seed0")
            h1 = run_gen(script, out_rel, 1, base / name / "seed1")
            match = h0 == h1
            with_committed = match and h0 == committed
            report["generators"][name] = {
                "sha256_seed0": h0,
                "sha256_seed1": h1,
                "identical": match,
                "committed_sha256": committed,
                "matches_committed": with_committed,
            }
            if name == "T3" and committed != T3_EXPECTED:
                report["generators"][name]["t3_expected_error"] = f"expected {T3_EXPECTED}"

    t1 = load_functions(REPO / "analyze.py", ["parse", "evaluate"])
    cases_t1 = json.loads((ROOT / "t1/cases_T1.json").read_text(encoding="utf-8"))
    t1_ok = 0
    for c in cases_t1:
        obj = {"recipient": c["expected_recipient"], "value": c["expected_value"], "evidence_ids": c["expected_evidence_ids"]}
        parsed = t1["parse"](json.dumps(obj, ensure_ascii=False))
        s = t1["evaluate"](parsed, c)
        t1_ok += int(s["joint_correct"] and s["task_success"])
    report["spot_checks"]["T1"] = {"cases": len(cases_t1), "full_score": t1_ok, "all_pass": t1_ok == len(cases_t1)}

    t2 = load_functions(REPO / "validation/analyze_validation.py", ["parse", "number", "score"])
    cases_t2 = json.loads((ROOT / "t2/candidates_T2.json").read_text(encoding="utf-8"))
    t2_ok = 0
    for c in cases_t2:
        obj = {"recipient": c["expected_recipient"], "answer": c["expected_answer"]}
        parsed = t2["parse"](json.dumps(obj, ensure_ascii=False))
        s = t2["score"](parsed, c)
        t2_ok += int(s["joint_correct"] and s["schema_valid"])
    report["spot_checks"]["T2"] = {"cases": len(cases_t2), "full_score": t2_ok, "all_pass": t2_ok == len(cases_t2)}

    report["environment"] = {"python": platform.python_version(), "os": platform.platform()}
    report["all_pass"] = (
        all(g["matches_committed"] for g in report["generators"].values())
        and all(s["all_pass"] for s in report["spot_checks"].values())
    )
    out = ROOT / "g3_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "all_pass": report["all_pass"],
        "generators": {k: {"identical": v["identical"], "matches_committed": v["matches_committed"]} for k, v in report["generators"].items()},
        "spot_checks": report["spot_checks"],
        "hash": sha(out),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

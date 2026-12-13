"""Build supplementary_2026/protocol.json - the frozen protocol for the formal run.

The pre-registration stays untouched: protocol_draft.json is read-only input and
keeps its hash. This file composes the document the formal run is executed
against:

  * the frozen design, prompts, schemas, acceptance rules, analysis and gates
    from protocol_draft.json,
  * the amendments A-1 to A-10 that were decided before the pilot produced any
    response (plus the two interface corrections that followed it),
  * the pilot outcome: release checks, measured token means and the recomputed
    budget, all taken from the pilot artefacts,
  * the endpoint and plan configuration the run uses,
  * a hash manifest of every file that defines the freeze.

Run:  python supplementary_2026/build_protocol.py
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DRAFT = HERE / "protocol_draft.json"
OUT = HERE / "protocol.json"

FREEZE_FILES = [
    ("supplementary_2026/protocol_draft.json", "pre-registration, read-only input"),
    ("supplementary_2026/drafts/amendments_draft.md", "amendments A-1 to A-10"),
    ("supplementary_2026/config/model_endpoints.json", "endpoints, prices, plan"),
    ("supplementary_2026/pilot/jobs.jsonl", "pilot job list (hash recorded in the design)"),
    ("supplementary_2026/pilot/pilot_design.json", "pilot design and its hashes"),
    ("supplementary_2026/pilot/pilot_generate.py", "generation driver"),
    ("supplementary_2026/pilot/volcano_pacer.py", "Volcano rate and quota pacer"),
    ("supplementary_2026/pilot/pilot_score.py", "replay scorer"),
    ("supplementary_2026/pilot/merge_runs.py", "channel shard merge"),
    ("supplementary_2026/pilot/release_report.py", "release table builder"),
    ("supplementary_2026/pilot/budget_recompute.py", "budget recomputation"),
    ("supplementary_2026/t3/cases_T3.json", "T3 task bank (204 cases)"),
    ("supplementary_2026/t3/t3_generator.py", "T3 generator"),
    ("supplementary_2026/t3/t3_prompts_candidate.json", "approved T3 prompt text"),
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True,
                          text=True, encoding="utf-8", timeout=30).stdout.strip()


def amendments() -> list[dict]:
    text = (HERE / "drafts" / "amendments_draft.md").read_text(encoding="utf-8")
    out = []
    pattern = re.compile(r"^## (A-\d+) \(([^)]+)\): (.+)$", re.M)
    matches = list(pattern.finditer(text))
    for i, m in enumerate(matches):
        body = text[m.end():matches[i + 1].start() if i + 1 < len(matches)
                     else text.index("## Pending interface amendments")].strip()
        out.append({"id": m.group(1), "date": m.group(2), "title": m.group(3).strip(),
                    "text": body})
    return out


def main() -> int:
    draft = json.loads(DRAFT.read_text(encoding="utf-8"))
    design = json.loads((HERE / "pilot" / "pilot_design.json").read_text(encoding="utf-8"))
    report = json.loads((HERE / "pilot" / "pilot_report.json").read_text(encoding="utf-8"))
    release = json.loads((HERE / "pilot" / "release_report.json").read_text(encoding="utf-8"))
    budget = json.loads((HERE / "pilot" / "budget_recompute.json").read_text(encoding="utf-8"))
    cfg = json.loads((REPO / "supplementary_2026" / "config"
                      / "model_endpoints.json").read_text(encoding="utf-8"))

    protocol = {
        "protocol_id": "supplementary_2026_acceptance_rules_v1.1_frozen",
        "supersedes": "supplementary_2026_acceptance_rules_v1.0_frozen "
                      "(protocol_draft.json, tag prereg-2026-12-12)",
        "status": "frozen",
        "frozen_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "head_at_build": git("rev-parse", "HEAD"),
        "head_at_build_note": "the commit that carries this file; the freeze tag points "
                              "at that commit",
        "baseline_repository": draft["baseline_repository"],
        "scope_statement": draft["scope_statement"],
        "decisions": draft["decisions"],
        "design": draft["design"],
        "prompts": draft["prompts"],
        "schemas": draft["schemas"],
        "acceptance_rules": draft["acceptance_rules"],
        "analysis": draft["analysis"],
        "gates": draft["gates"],
        "unresolved_at_freeze": draft["unresolved_at_freeze"],
        "amendments": amendments(),
        "pilot": {
            "purpose": "the pilot is never analysed; it establishes the service "
                       "layer only (request/batch, version, thinking tokens, "
                       "truncation, structured output, record completeness, cost)",
            "design": design["design"],
            "jobs": {"path": design["design"]["jobs"]["path"],
                     "sha256": design["design"]["jobs"]["sha256"],
                     "n_jobs": 324},
            "release_checks": report["release_checks"],
            "release_items": [{"id": i["id"], "name": i["name"], "verdict": i["verdict"]}
                              for i in release["items"]],
            "replay": report["replay"],
            "measured_token_means": budget["measured"],
        },
        "budget": {
            "adjustment_rules": draft["budget"]["adjustment_rules"],
            "credits_usd": budget["credits_usd"],
            "pilot_actual_spend": budget["pilot_actual_spend"],
            "formal_run_usd_by_account": budget["full_run_usd_by_account"],
            "formal_run_usd_total_foreign": budget["full_run_usd_total_foreign"],
            "formal_run_calls": budget["full_run_calls"],
            "utilisation": budget["utilisation"],
            "rule_outcomes": budget["decisions"]["rule_outcomes"],
            "balance_checks": budget["decisions"]["balance_checks"],
        },
        "execution": {
            "volcano": {
                "plan": (cfg["volcano"]["coding_plan"] or {}).get("plan"),
                "channel": "Coding Plan subscription channel, /api/coding/v3",
                "concurrency": 16,
                "fixed_rate": None,
                "pause_triggers": ["HTTP 429", "explicit quota-exhausted response"],
                "quota_counters": "advisory only (the plan charges by price)",
                "host": "Alibaba Cloud, /root/exp",
            },
            "openai": {"channel": "official Batch API",
                       "settings": "DEV-4 (max_completion_tokens, reasoning_effort)"},
            "anthropic": {"channel": "official Message Batches API",
                          "settings": "A-6a/A-6b/A-7/A-9"},
        },
        "hash_manifest": {
            "self": "this file is the manifest subject; it is written once at the "
                    "freeze and its own hash is the file hash carried by the freeze tag",
            "files": [{"path": rel, "role": role,
                       "sha256": sha256(REPO / rel) if (REPO / rel).exists() else None}
                      for rel, role in FREEZE_FILES],
            "note": "protocol.json hashes itself once written; re-run build_protocol.py "
                    "and compare the manifest of the tagged file",
        },
    }

    OUT.write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(json.dumps({"out": str(OUT.relative_to(REPO)).replace("\\", "/"),
                      "amendments": [a["id"] for a in protocol["amendments"]],
                      "sha256": sha256(OUT)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

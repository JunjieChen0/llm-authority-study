"""Formal-set scope rules (A-2/A-5): tasks 0-99 per family are formal, 100-101 reserved.

No formal jobs.jsonl exists yet, so the rule lives here and is asserted by the
offline test: every formal job triple must be built from tasks 000-099, and no
reserved task (>=100) may appear in it.
"""

from __future__ import annotations

import json
from pathlib import Path

SUPP = Path(__file__).resolve().parents[1]
FAMILIES = ("T1", "T2", "T3")
FORMAL_PER_FAMILY = 100


def _index(task_id: str) -> int:
    return int(task_id.rsplit("-", 1)[1])


def task_ids(family: str) -> list[str]:
    path = {"T1": SUPP / "t1" / "cases_T1.json",
            "T2": SUPP / "t2" / "candidates_T2.json",
            "T3": SUPP / "t3" / "cases_T3.json"}[family]
    cases = json.loads(path.read_text(encoding="utf-8"))
    return sorted({c.get("task_id") or c["case_id"] for c in cases})


def formal_ids(family: str) -> list[str]:
    return [t for t in task_ids(family) if _index(t) < FORMAL_PER_FAMILY]


def reserved_ids(family: str) -> list[str]:
    return [t for t in task_ids(family) if _index(t) >= FORMAL_PER_FAMILY]


def formal_jobs(policies: list[str], modes: list[str]) -> list[tuple[str, str, str]]:
    """(family, task_id, policy, mode) tuples a formal run may contain."""
    return [(f, t, p, m) for f in FAMILIES for t in formal_ids(f)
            for p in policies for m in modes]


def check_no_reserved(jobs: list[dict]) -> list[dict]:
    """Return the pilot jobs whose task is inside the formal range (must be empty)."""
    formal = {(f, t) for f in FAMILIES for t in formal_ids(f)}
    return [j for j in jobs if (j["family"], j["task_id"]) in formal]

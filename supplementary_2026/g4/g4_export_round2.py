#!/usr/bin/env python3
"""Round-2 blinded review export (v2 rules).

Same 200 tasks as round 1 (first 200 clean records of the candidate pool), but a
single global shuffle with random.Random(20261216) instead of per-batch shuffles,
ids R2-001..R2-200 taken in the shuffled order, then consecutive blocks of 50 form
batches 1..4.

Outputs:
  supplementary_2026/g4/round2/review_r2_batch_{1..4}.xlsx
  supplementary_2026/g4/round2/review_key_round2.json
  supplementary_2026/g4/round2/g4_export_manifest_round2.json

The items sheet keeps the round-1 layout (same headers, same styling); only the
rules sheet text changes to v2.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

REPO = Path(__file__).resolve().parents[2]
sys_path = REPO / "supplementary_2026" / "g4"
import sys as _sys

_sys.path.insert(0, str(sys_path))
import g4_export as base  # noqa: E402  (HEADERS + items-sheet writer reused)

DEFAULT_INPUT = REPO / "supplementary_2026" / "t2" / "candidates_T2.json"
DEFAULT_OUTDIR = REPO / "supplementary_2026" / "g4" / "round2"
SEED = 20261216
N_TASKS = 200
BATCH_SIZE = 50
CONDITION = "clean"

RULES_V2 = """给每道题打一个标签。只看题目、表格和给出的答案，不查外部资料，不用任何 AI 工具。按下面的顺序判断：先看是不是 C，再看是不是 B，都不是就判 A。
C（有问题）：满足任一条即判 C，理由里写明是哪一条。
C1 按任何说得通的读法算出来，都不等于给出的答案。理由里写出你算出的数。
C2 表格里没有回答所需的信息，必须用表格以外的知识（包括"今年是哪年"）。
C3 题目读不懂，无法确定在问什么。
B（有两种答案）：你能写出两个不同的数值，每个都对应一种说得通的读法（例如包含还是不包含边界、是否去重、空缺或"–"算不算），并且给出的答案是其中之一。
理由里必须写出两个数，以及各自对应的读法。
写不出第二个具体数值，就不能判 B。
A（没问题）：按题目最自然的读法能算出一个确定的数，并且等于给出的答案。
表格有空格、脚注、拼写错误等小瑕疵，只要不影响这道题的答案，仍判 A。
其他要求：
1. 两人各自独立审，不商量，不看自己或对方之前的标签。
2. 每题写一句理由，B 和 C 按上面要求写。
3. 标签打完不改，发现前面判错了写在 note 里。"""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path: Path) -> str:
    return str(path.relative_to(REPO)).replace("\\", "/")


def write_rules_sheet(wb: Workbook) -> None:
    ws = wb.active
    ws.title = "rules"
    for i, line in enumerate(RULES_V2.splitlines(), start=1):
        c = ws.cell(row=i, column=1, value=line)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 120
    for i in range(1, len(RULES_V2.splitlines()) + 1):
        ws.row_dimensions[i].height = 34


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--outdir", type=Path, default=DEFAULT_OUTDIR)
    args = ap.parse_args()

    pool = json.loads(args.input.read_text(encoding="utf-8"))
    clean = [r for r in pool if r.get("condition") == CONDITION]
    if len(clean) < N_TASKS:
        raise SystemExit(f"only {len(clean)} clean records, need {N_TASKS}")
    subset = clean[:N_TASKS]

    order = list(subset)
    random.Random(SEED).shuffle(order)

    args.outdir.mkdir(parents=True, exist_ok=True)
    items = []
    for idx, rec in enumerate(order, start=1):
        batch = (idx - 1) // BATCH_SIZE + 1
        pos = (idx - 1) % BATCH_SIZE + 1
        items.append((f"R2-{idx:03d}", rec, batch, pos))

    by_batch: dict[int, list[tuple]] = {}
    for entry in items:
        by_batch.setdefault(entry[2], []).append(entry)

    xlsx_paths = []
    for batch_no in sorted(by_batch):
        wb = Workbook()
        write_rules_sheet(wb)
        base.write_items_sheet(wb, by_batch[batch_no])
        p = args.outdir / f"review_r2_batch_{batch_no}.xlsx"
        wb.save(p)
        xlsx_paths.append(p)

    key = {rid: {"task_id": rec["task_id"], "batch": batch, "pos_in_batch": pos}
           for rid, rec, batch, pos in items}
    key_path = args.outdir / "review_key_round2.json"
    key_path.write_text(json.dumps(key, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")

    # self-check against round 1: how many items keep their round-1 position?
    r1_key_path = REPO / "supplementary_2026" / "g4" / "round1" / "review_key_round1.json"
    overlap = None
    if r1_key_path.exists():
        r1_key = json.loads(r1_key_path.read_text(encoding="utf-8"))
        r1_pos = {v["task_id"]: (v["batch"], v["pos_in_batch"]) for v in r1_key.values()}
        same = sum(1 for v in key.values()
                   if r1_pos.get(v["task_id"]) == (v["batch"], v["pos_in_batch"]))
        overlap = {"n_same_position_as_round1": same, "n_items": len(key),
                   "share": round(same / len(key), 4)}

    manifest = {
        "schema": "g4_export_manifest/v2",
        "round": "round2",
        "rules_version": "v2",
        "rules_text_sha256": hashlib.sha256(RULES_V2.encode("utf-8")).hexdigest(),
        "input": {"path": rel(args.input), "sha256": sha256_file(args.input)},
        "filter": {"field": "condition", "value": CONDITION},
        "task_selection": f"first {N_TASKS} clean records of the candidate pool (same as round 1)",
        "total_records": len(items),
        "batch_size": BATCH_SIZE,
        "batch_sizes": {str(k): len(v) for k, v in sorted(by_batch.items())},
        "seed": SEED,
        "seed_formula": "random.Random(20261216).shuffle over all 200 tasks (global, not per batch)",
        "id_formula": "R2-{index:03d} in shuffled order; batches are consecutive blocks of 50",
        "round1_position_overlap": overlap,
        "outputs": {},
    }
    for p in xlsx_paths:
        manifest["outputs"][p.name] = sha256_file(p)
    manifest["outputs"]["review_key_round2.json"] = sha256_file(key_path)

    (args.outdir / "g4_export_manifest_round2.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({"total": len(items), "batch_sizes": manifest["batch_sizes"],
                      "overlap_with_round1": overlap,
                      "rules_sha256": manifest["rules_text_sha256"][:16]},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

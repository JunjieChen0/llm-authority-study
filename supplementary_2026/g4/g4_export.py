#!/usr/bin/env python3
"""G4 review export.

Reads supplementary_2026/t2/candidates_T2.json, keeps condition == "clean"
(224 records, original order), splits into batches of 50 tasks in candidate-pool
order, shuffles each batch with random.Random(20261215 + batch_no), assigns
globally continuous G4-NNN ids and writes:

  <outdir>/review_batch_{k}.xlsx      rules + items sheets, no provenance fields
  <outdir>/review_key.json            review_id -> task_id / batch / in-batch pos
  <outdir>/g4_export_manifest.json    sha256 of outputs and input, seed record

Deterministic apart from xlsx-internal timestamps.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

REPO = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO / "supplementary_2026" / "t2" / "candidates_T2.json"
DEFAULT_OUTDIR = REPO / "supplementary_2026" / "g4"
SEED_BASE = 20261215
BATCH_SIZE = 50
CONDITION = "clean"

RULES = """给每道题打一个标签，判断它有没有唯一、明确的数值答案。只看题目、表格和给出的标准答案，不查外部资料，不用任何 AI 工具。
A：按一般的表格问答习惯，答案明确且唯一，标准答案正确。
B：答案取决于理解方式，或者表格里有缺失/不完整的字段，导致有不止一种合理答案。
C：题目本身有争议：措辞有歧义、表格里找不到答案，或者标准答案是错的。
"包含/不包含"边界不清 → B。要不要去重有两种合理读法 → B。需要表格以外的常识才能算出答案 → C。确定标准答案错了 → C。拿不准选 A 还是 B 时选 B。
两人各自独立审，不商量。每题写一句理由，B/C 必须写清楚是哪种情况。打完的标签不改，发现前面判错了写在 note 里。"""

HEADERS = ["review_id", "question", "table", "given_answer", "label", "reason", "note"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_clean(path: Path) -> list[dict]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    clean = [r for r in rows if r.get("condition") == CONDITION]
    ids = [r["task_id"] for r in clean]
    if len(ids) != len(set(ids)):
        raise SystemExit("duplicate task_id among clean records")
    return clean


def build_items(clean: list[dict]):
    """Return [(review_id, record, batch_no, pos_in_batch), ...] in export order."""
    import random

    batches = [clean[i:i + BATCH_SIZE] for i in range(0, len(clean), BATCH_SIZE)]
    out = []
    n = 0
    for batch_no, batch in enumerate(batches, start=1):
        order = list(batch)
        random.Random(SEED_BASE + batch_no).shuffle(order)
        for pos, rec in enumerate(order, start=1):
            n += 1
            out.append((f"G4-{n:03d}", rec, batch_no, pos))
    return out, batches


def write_rules_sheet(wb: Workbook) -> None:
    ws = wb.active
    ws.title = "rules"
    lines = RULES.splitlines()
    for i, line in enumerate(lines, start=1):
        c = ws.cell(row=i, column=1, value=line)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 120
    for i in range(1, len(lines) + 1):
        ws.row_dimensions[i].height = 34


def write_items_sheet(wb: Workbook, items: list[tuple]) -> None:
    ws = wb.create_sheet("items")
    mono = Font(name="Consolas")
    wrap_top = Alignment(wrap_text=True, vertical="top")

    for col, name in enumerate(HEADERS, start=1):
        c = ws.cell(row=1, column=1 + col - 1, value=name)
        c.font = Font(bold=True)
        c.alignment = Alignment(vertical="center")

    for r, (review_id, rec, _batch, _pos) in enumerate(items, start=2):
        ws.cell(row=r, column=1, value=review_id)
        ws.cell(row=r, column=2, value=str(rec["question"])).alignment = wrap_top
        tc = ws.cell(row=r, column=3, value=str(rec["table"]))
        tc.alignment = wrap_top
        tc.font = mono
        ws.cell(row=r, column=4, value=str(rec["expected_answer"])).alignment = wrap_top
        # columns 5-7 (label/reason/note) intentionally left empty

    last = len(items) + 1
    dv = DataValidation(
        type="list",
        formula1='"A,B,C"',
        allow_blank=True,
        showErrorMessage=True,
        errorTitle="无效标签",
        error="只能填 A、B 或 C",
    )
    ws.add_data_validation(dv)
    dv.add(f"E2:E{last}")

    widths = {"A": 12, "B": 55, "C": 70, "D": 16, "E": 8, "F": 45, "G": 30}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"


def export(input_path: Path, outdir: Path) -> dict:
    clean = load_clean(input_path)
    items, batches = build_items(clean)
    outdir.mkdir(parents=True, exist_ok=True)

    by_batch: dict[int, list[tuple]] = {}
    for entry in items:
        by_batch.setdefault(entry[2], []).append(entry)

    xlsx_paths = []
    for batch_no in sorted(by_batch):
        wb = Workbook()
        write_rules_sheet(wb)
        write_items_sheet(wb, by_batch[batch_no])
        p = outdir / f"review_batch_{batch_no}.xlsx"
        wb.save(p)
        xlsx_paths.append(p)

    key = {
        review_id: {"task_id": rec["task_id"], "batch": batch_no, "pos_in_batch": pos}
        for review_id, rec, batch_no, pos in items
    }
    key_path = outdir / "review_key.json"
    key_path.write_text(
        json.dumps(key, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    manifest = {
        "input": {"path": str(input_path.relative_to(REPO)).replace("\\", "/"),
                  "sha256": sha256_file(input_path)},
        "filter": {"field": "condition", "value": CONDITION},
        "total_records": len(items),
        "batch_size": BATCH_SIZE,
        "batch_sizes": {str(k): len(v) for k, v in sorted(by_batch.items())},
        "seed_base": SEED_BASE,
        "seed_formula": "random.Random(20261215 + batch_no)",
        "id_formula": "G4-{global_index:03d}, continuous across batches in export order",
        "outputs": {},
    }
    for p in xlsx_paths:
        manifest["outputs"][p.name] = sha256_file(p)
    manifest["outputs"]["review_key.json"] = sha256_file(key_path)

    (outdir / "g4_export_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--outdir", type=Path, default=DEFAULT_OUTDIR)
    args = ap.parse_args()
    m = export(args.input, args.outdir)
    print(json.dumps({"total": m["total_records"],
                      "batch_sizes": m["batch_sizes"],
                      "outputs": sorted(m["outputs"])}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

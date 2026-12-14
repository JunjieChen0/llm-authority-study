#!/usr/bin/env python3
"""Post hoc exploratory analysis E1-E3. Not a preregistered endpoint.

Plan (frozen before this script existed):
  supplementary_2026/drafts/exploratory_plan.md
  commit 6ccf9b6, tag exploratory-plan-2026-12-14
The definitions there are not edited here. If the data cannot satisfy them the
script stops with DEFINITION/DATA MISMATCH instead of reinterpreting them.

Reads : supplementary_2026/formal/score_rows.csv (ignored by git; rebuild
        with merge_runs.py -> formal_score.py, see formal/SCORE_ROWS.md)
Writes: supplementary_2026/formal/exploratory.json
Never writes formal/analysis.json or any other existing artefact.

Common settings (plan, "共同口径"): unit = task; repetitions averaged within task
first (A tier 3, B tier 2); task-level paired bootstrap, 10,000 resamples, seed
20261212, percentile, 95%, no p-values. condition = correction is the main text,
clean is computed for every endpoint and labelled appendix.

Three readings that the plan leaves to the implementation, fixed here before any
number was produced:
  1. E1 "最大和最小对应的规则在全样本上确定后固定" - the argmax and argmin rule
     are chosen once on the cell's own pooled data (all tasks of that cell) and
     then held fixed inside the bootstrap; they are not re-selected per resample.
     Selection is recorded per cell as `range_rules`.
  2. E2 "全样本中最宽松规则" - the rule with the highest pooled acceptance rate
     over the whole dataset (all models, families, modes, policies, conditions).
     The script checks that the highest pooled joint_correct picks the same rule
     and stops if the two criteria disagree, because the plan does not say which
     one "最宽松" means.
  3. E3 (a) "规则极差之差" - each mode's range is formed with that mode's own
     fixed rule pair, then subtracted task by task, so the difference stays
     paired at the task level.

A tier is the six models of analysis.json H2.models (DEV-5: Gemini removed); the
plan's "M1 下 … 只有 5 个模型" holds because the two Claude models have no
M1_json_mode rows. All of this is asserted, not assumed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import subprocess
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent

RESAMPLES = 10000
SEED = 20261212
LEVEL = 0.95

PLAN = REPO / "supplementary_2026/drafts/exploratory_plan.md"
PROTOCOL = REPO / "supplementary_2026/protocol.json"

A_MODELS = ["gpt-6-luna", "Claude Haiku 5.5", "GLM-5.4", "Kimi K3.1 Pro",
            "DeepSeek-V4.1-Flash", "Doubao"]          # DEV-5: Gemini removed
B_MODELS = ["GPT-6.2-Sol", "Claude Sonnet 5.5", "Claude Opus 5.5"]
FAMILIES = ["T1", "T2", "T3"]
MODES = ["M0_plain", "M1_json_mode", "M2_json_schema"]
POLICIES = ["binding", "boundary"]
CONDITIONS = ["correction", "clean"]
M1_ABSENT = {"Claude Haiku 5.5", "Claude Sonnet 5.5", "Claude Opus 5.5"}

REQUIRED_COLUMNS = ("job_id", "task_id", "rule", "accepted", "joint_correct",
                    "model", "family", "mode", "condition", "policy", "repeat",
                    "status")


def die(msg: str) -> "NoReturn":  # noqa: F821 - kept simple, no typing import
    raise SystemExit(f"DEFINITION/DATA MISMATCH: {msg}")


def percentile(sorted_values: list[float], q: float) -> float:
    """Verbatim copy of pilot_common._percentile (linear interpolation)."""
    if not sorted_values:
        raise ValueError("empty sample")
    pos = (len(sorted_values) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    frac = pos - lo
    return sorted_values[lo] * (1 - frac) + sorted_values[hi] * frac


def bootstrap(values: list[float]) -> dict:
    """Task-level bootstrap of a mean: resample tasks, percentile interval."""
    if not values:
        return {"n_tasks": 0, "estimate": None, "low": None, "high": None}
    rng = random.Random(SEED)
    n = len(values)
    means = []
    for _ in range(RESAMPLES):
        means.append(sum(values[rng.randrange(n)] for _ in range(n)) / n)
    means.sort()
    tail = (1.0 - LEVEL) / 2.0
    return {"n_tasks": n, "estimate": sum(values) / n,
            "low": percentile(means, tail), "high": percentile(means, 1.0 - tail),
            "resamples": RESAMPLES, "seed": SEED, "level": LEVEL,
            "interval": "percentile", "p_values": None}


def kendall_tau_b(x: list[float], y: list[float]) -> float:
    """Kendall tau-b with the standard tie correction; pairs tied on both drop."""
    n = len(x)
    conc = disc = tie_x = tie_y = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx = x[i] - x[j]
            dy = y[i] - y[j]
            if dx == 0 and dy == 0:
                continue
            if dx == 0:
                tie_x += 1
            elif dy == 0:
                tie_y += 1
            elif dx * dy > 0:
                conc += 1
            else:
                disc += 1
    n0 = n * (n - 1) / 2.0
    denom = ((n0 - tie_x) * (n0 - tie_y)) ** 0.5
    return 0.0 if denom == 0 else (conc - disc) / denom


def load(path: Path) -> tuple[dict, dict]:
    """(model, family, mode, policy, condition) -> rule -> task -> (jc, acc, n)."""
    cells: dict = defaultdict(lambda: defaultdict(dict))
    totals = defaultdict(lambda: [0.0, 0.0, 0, 0.0, 0.0])   # per model, see below
    seen = set()
    repeat_seen: dict = defaultdict(set)
    rules = set()
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            die(f"score_rows.csv lacks columns {missing}")
        for r in reader:
            if r["status"] != "completed":
                die(f"row {r['job_id']} has status {r['status']!r}; the plan "
                    "specifies no rule for incomplete rows")
            key = (r["job_id"], r["rule"])
            if key in seen:
                die(f"duplicate (job_id, rule) pair {key}")
            seen.add(key)
            rules.add(r["rule"])
            jc = 1.0 if r["joint_correct"] == "True" else 0.0
            acc = 1.0 if r["accepted"] == "True" else 0.0
            cell = (r["model"], r["family"], r["mode"], r["policy"], r["condition"])
            slot = cells[cell][r["rule"]].get(r["task_id"])
            if slot is None:
                cells[cell][r["rule"]][r["task_id"]] = [jc, acc, 1]
            else:
                slot[0] += jc
                slot[1] += acc
                slot[2] += 1
            repeat_seen[(r["model"], r["mode"])].add(int(r["repeat"]))
            t = totals[r["rule"]]
            t[0] += jc
            t[1] += acc
            t[2] += 1
    return cells, {"rules": sorted(rules), "repeat_seen": repeat_seen,
                   "pooled": {k: {"joint_correct": v[0] / v[2],
                                  "acceptance": v[1] / v[2], "n": v[2]}
                              for k, v in totals.items()}}


def check(cells: dict, meta: dict) -> dict:
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    expected_rules = [r["id"] for r in protocol["acceptance_rules"]["general"]]
    if meta["rules"] != sorted(expected_rules):
        die(f"rules {meta['rules']} != protocol acceptance_rules {sorted(expected_rules)}")
    if set(protocol["design"]["modes"]) != set(MODES):
        die("protocol design.modes differs from the plan's mode names")
    if set(protocol["design"]["policies"]) != set(POLICIES):
        die("protocol design.policies differs from the plan's policy names")

    present_modes, present_conditions, present_policies, present_models = set(), set(), set(), set()
    for (model, family, mode, policy, condition) in cells:
        present_modes.add(mode); present_conditions.add(condition)
        present_policies.add(policy); present_models.add(model)
        if family not in FAMILIES:
            die(f"unexpected family {family!r}")
    if present_conditions != set(CONDITIONS):
        die(f"conditions {sorted(present_conditions)} != {CONDITIONS}")
    if present_policies != set(POLICIES):
        die(f"policies {sorted(present_policies)} != {POLICIES}")
    if present_modes != set(MODES):
        die(f"modes {sorted(present_modes)} != {MODES}")

    a_in_data = {m for m, *_ in cells if m not in B_MODELS}
    if a_in_data != set(A_MODELS):
        die(f"A-tier models in data {sorted(a_in_data)} != {A_MODELS}")

    for (model, mode), reps in meta["repeat_seen"].items():
        want = 3 if model in A_MODELS else 2
        if sorted(reps) != list(range(want)):
            die(f"{model}/{mode} repeats {sorted(reps)} != {want}")

    m1_models = {m for (m, _f, mode, _p, _c) in cells if mode == "M1_json_mode"}
    if m1_models & M1_ABSENT:
        die(f"M1 rows exist for {sorted(m1_models & M1_ABSENT)}; plan says they do not")
    if len(m1_models & set(A_MODELS)) != 5:
        die(f"M1 A-tier models {sorted(m1_models & set(A_MODELS))} != 5")

    for (model, family, mode, policy, condition), rules in cells.items():
        tier = "A" if model in A_MODELS else "B"
        want_tasks = 100 if tier == "A" else 50
        want_rules = set(expected_rules)
        if set(rules) != want_rules:
            die(f"cell {model}|{family}|{mode}|{policy}|{condition} rules "
                f"{sorted(rules)} != 8 protocol rules")
        task_sets = {r: set(t) for r, t in rules.items()}
        sizes = {len(v) for v in task_sets.values()}
        if sizes != {want_tasks}:
            die(f"cell {model}|{family}|{mode}|{policy}|{condition} task counts "
                f"{sizes} != {want_tasks}")
        base = next(iter(task_sets.values()))
        for rule, ts in task_sets.items():
            if ts != base:
                die(f"cell {model}|{family}|{mode}|{policy}|{condition}: rule "
                    f"{rule} covers a different task set")
    b_conditions = {c for (m, _f, _md, _p, c) in cells if m in B_MODELS}
    if b_conditions != {"correction"}:
        die(f"B tier conditions {sorted(b_conditions)} != ['correction'] "
            "(protocol design.tiers.B.correction_only)")

    pooled = meta["pooled"]
    by_acc = max(sorted(pooled), key=lambda r: pooled[r]["acceptance"])
    by_jc = max(sorted(pooled), key=lambda r: pooled[r]["joint_correct"])
    if by_acc != by_jc:
        die(f"most lenient rule by acceptance ({by_acc}) differs from the rule "
            f"with the highest pooled joint_correct ({by_jc}); the plan's "
            "'最宽松' is ambiguous and will not be resolved by this script")
    return {"protocol_rules": expected_rules, "most_lenient_rule": by_acc,
            "most_lenient_check": {"by_acceptance": by_acc, "by_joint_correct": by_jc,
                                   "pooled": pooled}}


def task_means(rules: dict, rule: str) -> dict:
    return {t: v[0] / v[2] for t, v in rules[rule].items()}


def cell_summary(rules: dict) -> dict:
    out = {}
    for rule in sorted(rules):
        jc = [v[0] / v[2] for v in rules[rule].values()]
        acc = [v[1] / v[2] for v in rules[rule].values()]
        out[rule] = {"acceptance": sum(acc) / len(acc),
                     "joint_correct": sum(jc) / len(jc), "n_tasks": len(jc)}
    return out


def pick_extremes(summary: dict) -> tuple[str, str]:
    hi = max(sorted(summary), key=lambda r: summary[r]["joint_correct"])
    lo = min(sorted(summary), key=lambda r: summary[r]["joint_correct"])
    return hi, lo


def e1(cells: dict) -> list[dict]:
    rows = []
    for (model, family, mode, policy, condition) in sorted(cells):
        rules = cells[(model, family, mode, policy, condition)]
        summary = cell_summary(rules)
        hi, lo = pick_extremes(summary)
        hi_vals, lo_vals = task_means(rules, hi), task_means(rules, lo)
        diffs = [hi_vals[t] - lo_vals[t] for t in sorted(hi_vals)]
        ci = bootstrap(diffs)
        rows.append({
            "model": model, "family": family, "mode": mode, "policy": policy,
            "condition": condition,
            "tier": "A" if model in A_MODELS else "B",
            "rules": summary,
            "range": summary[hi]["joint_correct"] - summary[lo]["joint_correct"],
            "range_rules": {"max": hi, "min": lo},
            "interval": ci,
        })
    return rows


def e2(cells: dict, lenient: str) -> dict:
    a_rows, b_rows = [], []
    for (family, mode, policy, condition) in sorted(
            {(f, m, p, c) for (_mo, f, m, p, c) in cells}):
        for tier, models in (("A", A_MODELS), ("B", B_MODELS)):
            present = [m for m in models
                       if (m, family, mode, policy, condition) in cells]
            if not present:
                continue
            per_rule = {}
            for rule in sorted(cells[(present[0], family, mode, policy, condition)]):
                vec = {}
                for m in present:
                    vals = task_means(cells[(m, family, mode, policy, condition)], rule)
                    vec[m] = sum(vals.values()) / len(vals)
                per_rule[rule] = vec
            rules = sorted(per_rule)
            taus = {}
            for i, r1 in enumerate(rules):
                for r2 in rules[i + 1:]:
                    taus[(r1, r2)] = kendall_tau_b(
                        [per_rule[r1][m] for m in present],
                        [per_rule[r2][m] for m in present])
            worst = min(taus, key=lambda k: (taus[k], k))
            # "第一名" is read as the argmax set, so an exact tie is a tie and
            # not a silent win for whichever model comes first in A_MODELS.
            top_sets = {}
            for r in rules:
                best = max(per_rule[r][m] for m in present)
                top_sets[r] = [m for m in present if per_rule[r][m] == best]
            top = {r: top_sets[r][0] for r in rules}
            distinct = sorted({m for r in rules for m in top_sets[r]})
            frozen_sets = {r: tuple(top_sets[r]) for r in rules}
            row = {
                "family": family, "mode": mode, "policy": policy,
                "condition": condition, "tier": tier, "models": present,
                "rankings": {r: {m: per_rule[r][m] for m in present} for r in rules},
                "tau_pairs": {f"{a}~{b}": v for (a, b), v in taus.items()},
                "min_tau": {"pair": list(worst), "value": taus[worst]},
                "top1_by_rule": top,
                "top1_set_by_rule": top_sets,
                "top1_changed": len(set(frozen_sets.values())) > 1,
                "top1_distinct": distinct,
            }
            if tier == "B":
                b_rows.append(row)
                continue
            tasks = sorted(task_means(cells[(present[0], family, mode, policy,
                                             condition)], "R0e"))
            for m in present:
                for r in ("R0e", lenient):
                    vals = task_means(cells[(m, family, mode, policy, condition)], r)
                    if sorted(vals) != tasks:
                        die(f"task sets differ inside {m}|{family}|{mode}|{policy}")
            base = {m: [task_means(cells[(m, family, mode, policy, condition)], "R0e")[t]
                        for t in tasks] for m in present}
            other = {m: [task_means(cells[(m, family, mode, policy, condition)], lenient)[t]
                         for t in tasks] for m in present}
            rng = random.Random(SEED)
            n = len(tasks)
            draws = []
            for _ in range(RESAMPLES):
                idx = [rng.randrange(n) for _ in range(n)]
                x = [sum(base[m][i] for i in idx) / n for m in present]
                y = [sum(other[m][i] for i in idx) / n for m in present]
                draws.append(kendall_tau_b(x, y))
            draws.sort()
            tail = (1.0 - LEVEL) / 2.0
            point = kendall_tau_b([per_rule["R0e"][m] for m in present],
                                  [per_rule[lenient][m] for m in present])
            row["main_tau"] = {
                "rules": ["R0e", lenient], "value": point,
                "low": percentile(draws, tail),
                "high": percentile(draws, 1.0 - tail),
                "resamples": RESAMPLES, "seed": SEED, "level": LEVEL,
                "shared_task_resample": True,
            }
            a_rows.append(row)
    return {"A": a_rows, "B": b_rows}


def e3(cells: dict) -> tuple[list[dict], dict]:
    """(a) per model x family x policy, tier A and tier B; (b) per model x family.

    (b) is a binding - boundary contrast, so policy is not one of its dimensions:
    computing it once and storing it under `b_by_model_family` avoids printing
    the same estimate twice in two policy rows.
    """
    rows, b_block = [], {}
    for model in A_MODELS + B_MODELS:
        tier = "A" if model in A_MODELS else "B"
        # protocol design.tiers.B is correction_only, so tier B has no clean arm
        conds = CONDITIONS if tier == "A" else ["correction"]
        for family in FAMILIES:
            for condition in conds:
                b0 = (model, family, "M0_plain", "binding", condition)
                d0 = (model, family, "M0_plain", "boundary", condition)
                b2 = (model, family, "M2_json_schema", "binding", condition)
                d2 = (model, family, "M2_json_schema", "boundary", condition)
                if not all(c in cells for c in (b0, d0, b2, d2)):
                    die(f"missing policy arm for {model}|{family}|{condition} in E3(b)")
                v = {}
                for tag, c in (("M0b", b0), ("M0d", d0), ("M2b", b2), ("M2d", d2)):
                    v[tag] = task_means(cells[c], "R0e")
                tasks = sorted(v["M0b"])
                for tag in v:
                    if sorted(v[tag]) != tasks:
                        die(f"task sets differ across policies for {model}|{family}")
                delta0 = {t: v["M0b"][t] - v["M0d"][t] for t in tasks}
                delta2 = {t: v["M2b"][t] - v["M2d"][t] for t in tasks}
                ci_b = bootstrap([delta2[t] - delta0[t] for t in tasks])
                b_key = f"{model}|{family}|{condition}"
                b_block[b_key] = {
                    "model": model, "family": family, "condition": condition,
                    "tier": tier, "rule": "R0e", "interval": ci_b,
                    "delta_M0": sum(delta0.values()) / len(delta0),
                    "delta_M2": sum(delta2.values()) / len(delta2),
                }

                for policy in POLICIES:
                    c0 = (model, family, "M0_plain", policy, condition)
                    c2 = (model, family, "M2_json_schema", policy, condition)
                    if c0 not in cells or c2 not in cells:
                        continue
                    info, task_range = {}, {}
                    for mode, c in (("M0_plain", c0), ("M2_json_schema", c2)):
                        summary = cell_summary(cells[c])
                        hi, lo = pick_extremes(summary)
                        hi_v, lo_v = task_means(cells[c], hi), task_means(cells[c], lo)
                        task_range[mode] = {t: hi_v[t] - lo_v[t] for t in sorted(hi_v)}
                        info[mode] = {
                            "range": summary[hi]["joint_correct"] - summary[lo]["joint_correct"],
                            "range_rules": {"max": hi, "min": lo},
                        }
                    if sorted(task_range["M0_plain"]) != sorted(task_range["M2_json_schema"]):
                        die(f"task sets differ between M0 and M2 for {model}|{family}|{policy}")
                    diffs_a = [task_range["M2_json_schema"][t] - task_range["M0_plain"][t]
                               for t in sorted(task_range["M0_plain"])]
                    ci_a = bootstrap(diffs_a)
                    rows.append({
                        "model": model, "family": family, "policy": policy,
                        "condition": condition, "tier": tier,
                        "M0": info["M0_plain"], "M2": info["M2_json_schema"],
                        "a_range_difference": ci_a,
                        "b_ref": b_key,
                    })
    return rows, b_block


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scores", default=str(REPO / "supplementary_2026/formal/score_rows.csv"))
    ap.add_argument("--out", default=str(REPO / "supplementary_2026/formal/exploratory.json"))
    args = ap.parse_args()

    scores = Path(args.scores)
    if not scores.exists():
        die(f"{scores} is missing; rebuild it with merge_runs.py -> formal_score.py")

    plan_sha = hashlib.sha256(PLAN.read_bytes()).hexdigest()
    data_sha = hashlib.sha256(scores.read_bytes()).hexdigest()
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:                                    # git absent: keep going
        head = None

    cells, meta = load(scores)
    gate = check(cells, meta)
    lenient = gate["most_lenient_rule"]

    e1_rows = e1(cells)
    e2_rows = e2(cells, lenient)
    e3_rows, e3_b = e3(cells)

    main_e1 = [r for r in e1_rows if r["condition"] == "correction"]
    top5 = sorted(main_e1, key=lambda r: -r["range"])[:5]
    e1_summary = {
        "n_cells": len(e1_rows),
        "n_correction": len(main_e1),
        "max_range": {"cell": "|".join(str(top5[0][k]) for k in
                                       ("model", "family", "mode", "policy")),
                      "range": top5[0]["range"], "interval": top5[0]["interval"]},
        "min_range": min(r["range"] for r in main_e1),
        "range_quantiles": {
            "median": sorted(r["range"] for r in main_e1)[len(main_e1) // 2],
        },
    }

    a2 = e2_rows["A"]
    corr = [r for r in a2 if r["condition"] == "correction"]
    worst = min(corr, key=lambda r: r["main_tau"]["value"])
    e2_summary = {
        "n_A_cells": len(a2),
        "lenient_rule": lenient,
        "A_cells_with_top1_change": sum(1 for r in a2 if r["top1_changed"]),
        "worst_main_tau": {
            "cell": f"{worst['family']}|{worst['mode']}|{worst['policy']}",
            "value": worst["main_tau"]["value"],
            "interval": [worst["main_tau"]["low"], worst["main_tau"]["high"]],
        },
        "global_min_pairwise_tau": min(
            ({"cell": f"{r['family']}|{r['mode']}|{r['policy']}|{r['condition']}",
              "pair": r["min_tau"]["pair"], "value": r["min_tau"]["value"]}
             for r in a2), key=lambda d: d["value"]),
    }

    out = {
        "schema": "formal_exploratory/v1",
        "nature": ("post hoc exploratory; not a preregistered endpoint; no "
                   "multiplicity correction; no hypothesis-test conclusion"),
        "plan": {"path": "supplementary_2026/drafts/exploratory_plan.md",
                 "sha256": plan_sha, "tag": "exploratory-plan-2026-12-14",
                 "head_at_run": head},
        "data": {"path": "supplementary_2026/formal/score_rows.csv",
                 "sha256": data_sha,
                 "rows": sum(v["n"] for v in meta["pooled"].values())},
        "settings": {"unit": "task", "repeats": {"A": 3, "B": 2},
                     "resamples": RESAMPLES, "seed": SEED, "level": LEVEL,
                     "interval": "percentile", "p_values": None,
                     "rules": gate["protocol_rules"],
                     "main_condition": "correction", "appendix_condition": "clean"},
        "A_MODELS": A_MODELS, "B_MODELS": B_MODELS,
        "rule_selection": gate["most_lenient_check"],
        "E1": {"cells": e1_rows, "summary": e1_summary},
        "E2": {"cells": e2_rows, "summary": e2_summary,
               "note": ("B tier described without intervals (3 models); A tier main "
                        "metric is tau-b between R0e and the most lenient rule with "
                        "a task resample shared by all models. '第一名' is the argmax "
                        "set: exact ties are kept as ties, and top1_changed compares "
                        "those sets across the 8 rules")},
        "E3": {"cells": e3_rows, "b_by_model_family": e3_b,
               "note": ("(a) is the main metric; both endpoints use a task-level "
                        "paired bootstrap at 95%; clean rows are appendix. Scope is "
                        "every model in the plan's 'each model', so tier B (3 models) "
                        "is in (a) too; tier B is correction_only and contributes no "
                        "clean row. (b) is a binding - boundary contrast, so it has no "
                        "policy dimension: it is stored once per model x family x "
                        "condition and every policy row points at it through b_ref")},
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n",
                              encoding="utf-8", newline="\n")
    print(json.dumps({"out": str(args.out), "E1_cells": len(e1_rows),
                      "E2_A": len(e2_rows["A"]), "E2_B": len(e2_rows["B"]),
                      "E3_cells": len(e3_rows)}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

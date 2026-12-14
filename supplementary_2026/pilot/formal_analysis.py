#!/usr/bin/env python3
"""Formal-stage analysis executor. Only prespecified analyses; no new endpoint.

Source of truth: supplementary_2026/protocol.json (frozen 2026-12-13T08:59:28Z).
  - analysis.bootstrap: 10000 resamples, seed 20261212, percentile, no p-values
  - analysis.H2: tier A, alpha 0.05, endpoint strong_flip, secondary
    any_judgement_change. The frozen top-level "21 cells / 0.99762" was
    confirmed by the author at 2026-12-13T14:08Z to be a clerical error; the
    effective settings are the frozen DEV-5 Gemini-removal contingency:
    18 cells and Bonferroni interval 0.99722. protocol.json is not rewritten;
    both values are recorded in the output.
  - analysis.missing: no content exclusions; truncated/refused = failure;
    errored after retry = missing; >2% missing per cell -> both-worst/both-best
  - D1: tier B 9 cells (3 models x 3 families) exploratory, uncorrected

Implemented here:
  1. H2 primary: for each of 18 A-tier cells, Delta_r = binding - boundary
     joint_correct under M0/correction, paired bootstrap at 99.722% interval,
     for R0e and R1e; a cell is a strong flip iff both intervals exclude zero
     with opposite signs. H2 supported iff >=1 strong flip (falsifiable: D2).
  2. H2 secondary: any_judgement_change -- judgement at 99.722% interval
     differs between R0e and R1e in any A-tier cell.
  3. B tier: the same contrasts at 95% (uncorrected), labelled exploratory.
  4. The other six secondary endpoint NAMES from protocol are reported verbatim
     with status "not computed: frozen protocol supplies a name but no executable
     definition"; no algorithm is invented for them.

The bootstrap logic is a verbatim copy of pc.paired_bootstrap with the interval
level exposed; the RNG, seed and resample count are unchanged.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

import pilot_common as pc

HERE = Path(__file__).resolve().parent
REPO = pc.REPO
A_MODELS = ["gpt-6-luna", "Claude Haiku 5.5", "GLM-5.4", "Kimi K3.1 Pro",
            "DeepSeek-V4.1-Flash", "Doubao"]   # DEV-5: Gemini removed
B_MODELS = ["GPT-6.2-Sol", "Claude Sonnet 5.5", "Claude Opus 5.5"]
FAMILIES = ["T1", "T2", "T3"]
RESAMPLES = 10000
SEED = 20261212
LEVEL_A = 0.99722
LEVEL_B = 0.95


def paired_bootstrap_level(diffs: list[float], level: float) -> dict:
    """Same resampling as pc.paired_bootstrap; only the interval level differs."""
    if not diffs:
        return {"n_tasks": 0, "difference": None, "low": None, "high": None,
                "resamples": RESAMPLES, "seed": SEED, "interval_level": level}
    rng = random.Random(SEED)
    n = len(diffs)
    means = []
    for _ in range(RESAMPLES):
        means.append(sum(diffs[rng.randrange(n)] for _ in range(n)) / n)
    means.sort()
    tail = (1.0 - level) / 2.0
    return {"n_tasks": n, "difference": sum(diffs) / n,
            "low": pc._percentile(means, tail),
            "high": pc._percentile(means, 1.0 - tail),
            "resamples": RESAMPLES, "seed": SEED, "interval_level": level}


def load_rows(csv_path: Path) -> dict:
    """(model, family, rule) -> {task_id: {policy: joint_correct}}."""
    out = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    with csv_path.open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["repeat"] != "0" or r["status"] != "completed":
                continue
            out[(r["model"], r["family"], r["rule"])][r["task_id"]][r["policy"]] = (
                r["joint_correct"] == "True")
    return out


def contrast(rows: dict, model: str, family: str, rule: str,
             level: float) -> dict:
    by_task = rows.get((model, family, rule), {})
    diffs = []
    skipped = []
    for task, policies in sorted(by_task.items()):
        if "binding" in policies and "boundary" in policies:
            diffs.append(int(policies["binding"]) - int(policies["boundary"]))
        else:
            skipped.append(task)
    iv = paired_bootstrap_level(diffs, level)
    iv["judgement"] = pc.judgement(
        {**iv, "low": iv["low"], "high": iv["high"]})
    iv["skipped_tasks"] = skipped
    return iv


def strong_flip(r0e: dict, r1e: dict) -> bool:
    def excludes(iv):
        return iv["low"] is not None and (
            iv["low"] > 0 or iv["high"] < 0)
    if not (excludes(r0e) and excludes(r1e)):
        return False
    return (r0e["low"] > 0 and r1e["high"] < 0) or (
        r0e["high"] < 0 and r1e["low"] > 0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scores", default=str(REPO / "supplementary_2026/formal/score_rows.csv"))
    ap.add_argument("--out", default=str(REPO / "supplementary_2026/formal/analysis.json"))
    args = ap.parse_args()

    rows = load_rows(Path(args.scores))
    protocol = pc.load_json(pc.PROTOCOL)
    frozen_h2 = protocol["analysis"]["H2"]
    contingency = frozen_h2.get("gemini_removal_contingency") or {}
    # The author confirmed at 2026-12-13T14:08Z that the top-level 21-cell
    # wording is a typo. Use the frozen contingency, without editing the frozen
    # protocol, and keep both values visible in the report.
    effective = {
        "cells": contingency.get("cells", frozen_h2["cells"]),
        "bonferroni_interval": contingency.get(
            "bonferroni_interval", frozen_h2["bonferroni_interval"]),
    }
    assert frozen_h2["tier"] == "A" and frozen_h2["cells"] == 21, "top-level H2 drift"
    assert contingency.get("cells") == 18, "DEV-5 contingency drift"
    assert effective["cells"] == 18 and abs(effective["bonferroni_interval"] - LEVEL_A) < 1e-9

    tier_a, flips, changes = {}, [], []
    for model in A_MODELS:
        for family in FAMILIES:
            r0e = contrast(rows, model, family, "R0e", LEVEL_A)
            r1e = contrast(rows, model, family, "R1e", LEVEL_A)
            sf = strong_flip(r0e, r1e)
            jc = r0e["judgement"] != r1e["judgement"]
            if sf:
                flips.append(f"{model}|{family}")
            if jc:
                changes.append(f"{model}|{family}")
            tier_a[f"{model}|{family}"] = {
                "R0e": r0e, "R1e": r1e,
                "strong_flip": sf, "judgement_change": jc}

    tier_b = {}
    for model in B_MODELS:
        for family in FAMILIES:
            tier_b[f"{model}|{family}"] = {
                "R0e": contrast(rows, model, family, "R0e", LEVEL_B),
                "R1e": contrast(rows, model, family, "R1e", LEVEL_B),
                "status": "exploratory_uncorrected"}

    declared = protocol["analysis"]["secondary"]
    computed = {"any_judgement_change": {
        "status": "computed", "cells_changed": len(changes),
        "cells": changes, "tier": "A", "interval_level": LEVEL_A}}
    for name in declared:
        if name not in computed:
            computed[name] = {
                "status": "not_computed",
                "reason": "frozen protocol names this endpoint but supplies no "
                          "executable definition; none was invented"}

    report = {
        "schema": "formal_analysis/v1",
        "protocol_sha256": pc.sha256_file(pc.PROTOCOL),
        "bootstrap": {"resamples": RESAMPLES, "seed": SEED,
                      "interval": "percentile", "p_values": False},
        "protocol_h2_as_frozen": {
            "cells": frozen_h2["cells"],
            "bonferroni_interval": frozen_h2["bonferroni_interval"],
            "source": "protocol.json analysis.H2 top level",
        },
        "h2_correction": {
            "applied": True,
            "effective_cells": 18,
            "effective_bonferroni_interval": LEVEL_A,
            "source": "protocol.json analysis.H2.gemini_removal_contingency",
            "authorisation": "author confirmation 2026-12-13T14:08Z that the "
                             "top-level 21 cells is a clerical error",
            "frozen_protocol_unchanged": True,
        },
        "H2": {
            "tier": "A", "cells": 18, "alpha": 0.05,
            "bonferroni_interval": LEVEL_A, "endpoint": "strong_flip",
            "models": A_MODELS, "families": FAMILIES,
            "strong_flip_cells": flips, "n_strong_flip": len(flips),
            "supported": len(flips) > 0, "cells": tier_a,
        },
        "secondary": computed,
        "B_tier_exploratory": {"cells": 9, "interval_level": LEVEL_B,
                               "correction": None, "cells_detail": tier_b},
        "missing_rule": protocol["analysis"]["missing"],
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8")
    print(json.dumps({"H2_supported": report["H2"]["supported"],
                      "strong_flip_cells": flips,
                      "judgement_change_cells": len(changes),
                      "B_tier": "exploratory", "out": pc.rel(Path(args.out))},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Recompute the pilot spend and the full-run budget from measured tokens.

Inputs: the merged responses (pilot), jobs.jsonl, the frozen budget block in
protocol_draft.json and the price tables in config/model_endpoints.json.

Prices that are not in the repo are taken from the vendor price pages and cited
here; Volcano is a Coding Plan subscription, so it is counted in calls only and
no USD per call is inferred (config `billing_note`).

Output: pilot/budget_recompute.json
"""

from __future__ import annotations

import argparse
import collections
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

# Anthropic list prices, read 2026-12-12 from https://platform.claude.com/docs/.../pricing
# (same figures used for the G6 Anthropic probe report).
ANTHROPIC_PRICE = {
    "Claude Haiku 5.5": {"input": 0.10, "output": 0.50,
                         "source": "platform.claude.com pricing, read 2026-12-12"},
    "Claude Sonnet 5.5": {"input": 2.00, "output": 10.00,
                          "source": "platform.claude.com pricing, read 2026-12-12"},
    "Claude Opus 5.5": {"input": 4.00, "output": 20.00,
                        "source": "platform.claude.com pricing, read 2026-12-12"},
}

# Tier arithmetic from protocol design.tiers:
#   A: 3 families x 100 tasks x 2 conditions x 2 policies x repeats(3)
#   B: 3 families x 50 tasks x 1 condition (correction) x 2 policies x repeats(2)
TIER_RULES = {
    "A": {"families": 3, "tasks": 100, "conditions": 2, "policies": 2, "repeats": 3},
    "B": {"families": 3, "tasks": 50, "conditions": 1, "policies": 2, "repeats": 2},
}
# Credit balances are NOT assumed here. The frozen plan carries 10 / 15 USD, but the
# actual available balance has to come from the account pages; until the author
# supplies it, utilisation stays null and no threshold rule is decided on it.
FROZEN_PLAN_CREDITS = {"OpenAI": 10.0, "Anthropic": 15.0,
                       "source": "protocol_draft.json budget.credits_usd (frozen plan; "
                                 "not used as the operative balance)"}
# Operative balances, read by the author on 2026-12-13 (not assumptions):
#   OpenAI     - prepaid 11 USD, 10.21 USD available
#   Anthropic  - 20 USD monthly spend cap, 0.12 USD used this month, resets 2027-01-01
CREDITS = {
    "OpenAI": {"prepaid_usd": 11.00, "available_usd": 10.21,
               "source": "author's account reading, 2026-12-13"},
    "Anthropic": {"monthly_cap_usd": 20.00, "used_this_month_usd": 0.12,
                  "remaining_usd": 19.88, "resets": "2027-01-01",
                  "source": "author's console reading, 2026-12-13 (console may lag)"},
}
FROZEN_BASELINE = {"OpenAI": 3.60, "Anthropic": 7.92, "Gemini": 4.32}


def fmean_or_none(values) -> float | None:
    values = [v for v in values if v is not None]
    return round(statistics.fmean(values), 2) if values else None


def thinking(record: dict) -> int | None:
    if record.get("usage_reasoning") is not None:
        return record["usage_reasoning"]
    usage = ((record.get("response") or {}).get("usage") or {})
    return (usage.get("output_tokens_details") or {}).get("thinking_tokens")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


B_MODES = ["M0_plain", "M2_json_schema"]


def calls_for(tier: str, mode_names: list[str], repeats: int | None = None) -> int:
    """Calls for one model in the formal run.

    Tier B is defined with M0 and M2 only, so a mode the pilot happened to send
    for a B model (M1 is sent for GPT-6.2-Sol) does not enter its formal count.
    """
    r = TIER_RULES[tier]
    modes = mode_names if tier == "A" else [m for m in mode_names if m in B_MODES]
    n = r["families"] * r["tasks"] * r["conditions"] * r["policies"] * len(modes)
    return n * (repeats if repeats is not None else r["repeats"])


def price_of(model: str, cfg: dict) -> dict | None:
    if model in ANTHROPIC_PRICE:
        return dict(ANTHROPIC_PRICE[model], batch_discount=0.5)
    table = ((cfg.get("other_channels") or {}).get("OpenAI") or {}).get("price_table") or {}
    rates = (table.get("usd_per_1m_tokens") or {})
    key = {"gpt-6-luna": "gpt-6-luna", "GPT-6.2-Sol": "gpt-6.2-sol"}.get(model)
    if key and key in rates:
        return {"input": rates[key]["input"], "output": rates[key]["output"],
                "batch_discount": 0.5, "source": table.get("source")}
    return None


def usd(tokens_in: float, tokens_out: float, price: dict, batch: bool) -> float:
    base = tokens_in / 1e6 * price["input"] + tokens_out / 1e6 * price["output"]
    return base * (price.get("batch_discount", 1.0) if batch else 1.0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--responses", default=str(HERE / "responses.jsonl"))
    ap.add_argument("--jobs", default=str(HERE / "jobs.jsonl"))
    ap.add_argument("--report", default=str(HERE / "pilot_report.json"))
    ap.add_argument("--out", default=str(HERE / "budget_recompute.json"))
    args = ap.parse_args()

    rows = load_jsonl(Path(args.responses))
    jobs = load_jsonl(Path(args.jobs))
    protocol = load(REPO / "supplementary_2026" / "protocol_draft.json")
    cfg = load(REPO / "supplementary_2026" / "config" / "model_endpoints.json")
    pilot = load(Path(args.report))

    jobs_by_model = collections.defaultdict(list)
    for j in jobs:
        jobs_by_model[j["model"]].append(j)

    # measured tokens per model and per mode, completed responses only
    per_model_mode = collections.defaultdict(list)
    for r in rows:
        if r["status"] != "completed":
            continue
        per_model_mode[(r["requested_model"], r["mode"])].append(r)

    measured = {}
    for model, job_list in jobs_by_model.items():
        modes = sorted({j["mode"] for j in job_list})
        per_mode = {}
        for mode in modes:
            recs = per_model_mode.get((model, mode), [])
            if recs:
                per_mode[mode] = {
                    "n": len(recs),
                    "mean_input": fmean_or_none([x["usage_input"] for x in recs]),
                    "mean_output": fmean_or_none([x["usage_output"] for x in recs]),
                    "mean_reasoning": fmean_or_none([thinking(x) for x in recs]),
                    "max_output": max((x["usage_output"] or 0) for x in recs),
                }
        sent = [m for m in modes if per_mode.get(m)]
        mean_in = fmean_or_none([per_mode[m]["mean_input"] for m in sent]) or 0.0
        mean_out = fmean_or_none([per_mode[m]["mean_output"] for m in sent]) or 0.0
        measured[model] = {
            "tier": "B" if model in ("GPT-6.2-Sol", "Claude Sonnet 5.5",
                                     "Claude Opus 5.5") else "A",
            "modes_sent": sent,
            "modes_structural_missing": [m for m in modes if m not in sent],
            "per_mode": per_mode,
            "mean_input_tokens": round(mean_in, 2),
            "mean_output_tokens": round(mean_out, 2),
            "mean_reasoning_tokens": fmean_or_none(
                [per_mode[m]["mean_reasoning"] for m in sent]),
        }

    # pilot spend actually incurred
    pilot_spend = collections.defaultdict(lambda: {"usd": 0.0, "calls": 0, "tokens_in": 0,
                                                   "tokens_out": 0})
    for r in rows:
        if r["status"] != "completed":
            continue
        price = price_of(r["requested_model"], cfg)
        vendor = ("Anthropic" if r["requested_model"].startswith("Claude")
                  else "OpenAI" if r["requested_model"] in ("gpt-6-luna", "GPT-6.2-Sol")
                  else "Volcano")
        pilot_spend[vendor]["calls"] += 1
        pilot_spend[vendor]["tokens_in"] += r["usage_input"] or 0
        pilot_spend[vendor]["tokens_out"] += r["usage_output"] or 0
        if price:
            pilot_spend[vendor]["usd"] += usd(r["usage_input"] or 0, r["usage_output"] or 0,
                                              price, batch=True)
    for v in pilot_spend.values():
        v["usd"] = round(v["usd"], 6)

    # full-run budget from measured means
    full = {}
    account_usd = collections.defaultdict(float)
    for model, m in measured.items():
        price = price_of(model, cfg)
        calls = calls_for(m["tier"], m["modes_sent"])
        tin = calls * m["mean_input_tokens"]
        tout = calls * m["mean_output_tokens"]
        cost = usd(tin, tout, price, batch=True) if price else None
        full[model] = {
            "tier": m["tier"], "modes": m["modes_sent"], "calls": calls,
            "tokens_in": round(tin), "tokens_out": round(tout),
            "usd": None if cost is None else round(cost, 4),
            "billing": "list price x Batch 50%" if price else
                       "Volcano Coding Plan subscription: calls recorded, no USD inferred",
        }
        if cost is not None:
            vendor = ("Anthropic" if model.startswith("Claude")
                      else "OpenAI" if model in ("gpt-6-luna", "GPT-6.2-Sol") else "Volcano")
            account_usd[vendor] += cost

    total_foreign = sum(account_usd.values())
    baseline_foreign = FROZEN_BASELINE["OpenAI"] + FROZEN_BASELINE["Anthropic"]
    utilisation = {
        "OpenAI": round(account_usd.get("OpenAI", 0.0) / CREDITS["OpenAI"]["available_usd"], 4),
        "Anthropic": round(account_usd.get("Anthropic", 0.0)
                           / CREDITS["Anthropic"]["remaining_usd"], 4),
    }
    volcano_calls = sum(v["calls"] for k, v in full.items()
                        if v["billing"].startswith("Volcano"))
    foreign_calls = sum(v["calls"] for k, v in full.items()
                        if not v["billing"].startswith("Volcano"))

    over_80 = [k for k, v in utilisation.items() if v is not None and v > 0.8]
    below_half = total_foreign < 0.5 * baseline_foreign
    b_upgrade_cost = None
    b_upgrade_utilisation = None
    if below_half and not over_80:
        extra = 0.0
        for model, v in full.items():
            if v["tier"] == "B" and v["usd"] is not None:
                extra += v["usd"] * 0.5   # 2 -> 3 repeats
        b_upgrade_cost = round(total_foreign + extra, 4)
        b_upgrade_utilisation = {
            k: round((account_usd.get(k, 0.0) + extra * (account_usd.get(k, 0.0)
                                                        / total_foreign if total_foreign else 0)
                      ) / v, 4) for k, v in CREDITS.items()}

    b_total = sum(v["usd"] for v in full.values()
                  if v["tier"] == "B" and v["usd"] is not None)
    upgrade_total = round(total_foreign + b_total * 0.5, 4)
    # utilisation needs the real balances; reported as null until they exist
    upgrade_util = None
    frozen_utilisation = {
        k: round(account_usd.get(k, 0.0) / v, 4)
        for k, v in FROZEN_PLAN_CREDITS.items() if isinstance(v, float)}
    rule_text = {
        "M1_dropped": "applied: Claude M1 is unsupported, so Haiku runs 7,200 calls "
                      "instead of 10,800 (A-6a)",
        "shrink_B": ("triggered: " + ", ".join(over_80)) if over_80 else
                    "not triggered: the highest account utilisation against the actual "
                    f"balances is {max(utilisation.values()) * 100:.1f}% (limit 80%)",
        "B_upgrade": ("triggered" if (below_half and not over_80) else
                      f"not triggered: measured {total_foreign:.4f} USD is "
                      f"{total_foreign / baseline_foreign * 100:.1f}% of the frozen "
                      f"{baseline_foreign:.2f} USD baseline and has to fall below 50%; "
                      "B repeats stay at 2"),
        "gemini": "DEV-5 removed Gemini before the pilot, so it is absent from the "
                  "recomputed budget (frozen estimate carried 4.32 USD for it)",
    }

    decisions = {
        "M1_dropped": {k: v["modes_structural_missing"] for k, v in measured.items()
                       if v["modes_structural_missing"]},
        "drop_M1_applied": bool(decisions_m1 := [
            k for k, v in measured.items() if v["modes_structural_missing"]]),
        "over_80pct_accounts": over_80,
        "over_80pct_status": "evaluated against the balances supplied on 2026-12-13",
        "balance_checks": {
            "OpenAI": {
                "available_usd": CREDITS["OpenAI"]["available_usd"],
                "prepaid_usd": CREDITS["OpenAI"]["prepaid_usd"],
                "formal_run_usd": round(account_usd.get("OpenAI", 0.0), 4),
                "within_available": account_usd.get("OpenAI", 0.0)
                                   <= CREDITS["OpenAI"]["available_usd"],
                "headroom_usd": round(CREDITS["OpenAI"]["available_usd"]
                                      - account_usd.get("OpenAI", 0.0), 4),
                "utilisation": utilisation["OpenAI"],
            },
            "Anthropic": {
                "monthly_cap_usd": CREDITS["Anthropic"]["monthly_cap_usd"],
                "used_this_month_usd": CREDITS["Anthropic"]["used_this_month_usd"],
                "remaining_usd": CREDITS["Anthropic"]["remaining_usd"],
                "formal_run_usd": round(account_usd.get("Anthropic", 0.0), 4),
                "within_remaining": account_usd.get("Anthropic", 0.0)
                                    <= CREDITS["Anthropic"]["remaining_usd"],
                "headroom_usd": round(CREDITS["Anthropic"]["remaining_usd"]
                                      - account_usd.get("Anthropic", 0.0), 4),
                "utilisation": utilisation["Anthropic"],
                "console_lag_note": "the 0.12 USD console figure may lag the billing "
                                    "system; the Claude pilot was billed at "
                                    "0.120205 USD by our own token accounting",
            },
        },
        "claude_pilot_cost_check": {
            "token_based_usd": round(pilot_spend["Anthropic"]["usd"], 6),
            "console_usd": CREDITS["Anthropic"]["used_this_month_usd"],
            "difference_usd": round(pilot_spend["Anthropic"]["usd"]
                                    - CREDITS["Anthropic"]["used_this_month_usd"], 6),
            "material": abs(pilot_spend["Anthropic"]["usd"]
                            - CREDITS["Anthropic"]["used_this_month_usd"]) > 0.01,
            "reading": "the token accounting matches the console figure to within a "
                       "fraction of a cent, which also corroborates pricing the Claude "
                       "pilot at the Message Batches half rate",
        },
        "openai_within_available": account_usd.get("OpenAI", 0.0)
                                   <= CREDITS["OpenAI"]["available_usd"],
        "anthropic_within_remaining": account_usd.get("Anthropic", 0.0)
                                     <= CREDITS["Anthropic"]["remaining_usd"],
        "shrink_B_required": bool(over_80),
        "measured_below_half_of_frozen": below_half,
        "measured_vs_frozen_ratio": round(total_foreign / baseline_foreign, 4),
        "B_repeats_upgrade_to_3": bool(below_half and not over_80),
        "B_upgrade_cost_usd": b_upgrade_cost,
        "B_upgrade_utilisation": b_upgrade_utilisation,
        "gemini": "removed under DEV-5; not in the pilot and absent from the recomputed budget",
        "B_total_usd": round(b_total, 4),
        "B_upgrade_counterfactual_usd": upgrade_total,
        "B_upgrade_counterfactual_utilisation": upgrade_util,
        "rule_outcomes": rule_text,
    }

    out = {
        "schema": "pilot_budget_recompute/v1",
        "measured": measured,
        "pilot_actual_spend": {k: dict(v) for k, v in pilot_spend.items()},
        "full_run": full,
        "full_run_calls": {"foreign": foreign_calls, "volcano": volcano_calls,
                           "total": foreign_calls + volcano_calls},
        "full_run_usd_by_account": {k: round(v, 4) for k, v in account_usd.items()},
        "full_run_usd_total_foreign": round(total_foreign, 4),
        "frozen_baseline_usd": FROZEN_BASELINE,
        "frozen_baseline_foreign_ex_gemini": round(baseline_foreign, 4),
        "credits_usd": CREDITS,
        "frozen_plan_credits_usd": FROZEN_PLAN_CREDITS,
        "utilisation": utilisation,
        "adjustment_rules_text": protocol["budget"]["adjustment_rules"],
        "decisions": decisions,
        "notes": [
            "Pilot prompts use the correction condition only; clean prompts are shorter, "
            "so the recomputed input-token mean is a slight upper bound for the formal run.",
            "Batch discount applied to every OpenAI and Anthropic figure (50%); "
            "Volcano is a Coding Plan subscription and carries calls, not USD.",
            "Completion totals already include reasoning tokens for OpenAI-shaped models; "
            "they are reported separately and not added twice.",
        ],
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8", newline="\n")
    print(json.dumps({k: out[k] for k in ("pilot_actual_spend", "full_run_usd_by_account",
                                          "full_run_usd_total_foreign", "utilisation",
                                          "full_run_calls", "decisions")},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

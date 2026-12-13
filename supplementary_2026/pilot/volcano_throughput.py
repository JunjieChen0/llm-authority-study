"""Volcano throughput assessment from the 144-call Alibaba Cloud run.

Latency is measured, quotas are quoted from the vendor documentation (no numeric
concurrency or RPM limit is published), and the recommendation is derived from the
two together. Writes pilot/volcano_throughput.json.

Sources (read 2026-12-13):
  https://ark.volcengine.com/docs/coding-plan-personal-plan-overview  (updated 2026-12-10)
  https://console.volcengine.com/ark/region:cn-beijing/docs/coding-plan-personal-faq
                                                                     (updated 2026-11-30)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent

QUOTAS = {
    "Lite": {"per_5h": 1200, "per_week": 9000, "per_month": 18000, "monthly_price_cny": 40},
    "Pro": {"per_5h": 6000, "per_week": 45000, "per_month": 90000, "monthly_price_cny": 200},
}
FORMAL_VOLCANO_CALLS = 43200
SAFETY = 0.90          # keep 10% of the window unused
CONCURRENCY = 16       # transport parameter fixed by the author on 2026-12-13


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    k = (len(s) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--responses", default=str(HERE / "runs" / "volcano" / "responses.jsonl"))
    ap.add_argument("--out", default=str(HERE / "volcano_throughput.json"))
    args = ap.parse_args()

    rows = [json.loads(x) for x in
            Path(args.responses).read_text(encoding="utf-8").splitlines() if x.strip()]
    ok = [r for r in rows if r["status"] == "completed" and r.get("elapsed_seconds")]
    lat = [r["elapsed_seconds"] for r in ok]
    starts = sorted(dt.datetime.fromisoformat(r["started_at_utc"]) for r in ok)
    ends = sorted(dt.datetime.fromisoformat(r["ended_at_utc"]) for r in ok)
    span = (ends[-1] - starts[0]).total_seconds()

    per_model = {}
    for r in ok:
        per_model.setdefault(r["requested_model"], []).append(r["elapsed_seconds"])
    per_model_stats = {
        m: {"n": len(v), "median": round(statistics.median(v), 3),
            "p90": round(pct(v, 0.9), 3), "max": round(max(v), 3)}
        for m, v in sorted(per_model.items())
    }

    measured = {
        "calls": len(ok),
        "window_utc": [starts[0].isoformat(), ends[-1].isoformat()],
        "span_seconds": round(span, 1),
        "calls_per_minute_observed": round(len(ok) / (span / 60), 2),
        "latency_seconds": {
            "median": round(statistics.median(lat), 3),
            "p90": round(pct(lat, 0.9), 3),
            "mean": round(statistics.fmean(lat), 3),
            "min": round(min(lat), 3),
            "max": round(max(lat), 3),
        },
        "per_model": per_model_stats,
        "pacing": "sequential, 1.1 s minimum interval (DEV-2); observed rate is "
                  "latency-bound, not interval-bound",
    }

    limits = {
        "published_concurrency": None,
        "published_rpm": None,
        "published_tpm": "qualitative only ('TPM satisfies normal development')",
        "quota_unit": "requests per window, estimated on Doubao Seed 2.0 Lite without "
                      "Agent Team; longer contexts consume the quota faster",
        "windows": {"per_5h": "5 h cycles from the first request",
                    "per_week": "Monday 00:00:00 reset",
                    "per_month": "1st of each subscription month, 00:00:00"},
        "plans": QUOTAS,
        "derived_rpm_ceiling": {p: round(q["per_5h"] / 300, 2) for p, q in QUOTAS.items()},
        "terms": "the plan entitlement applies to supported coding tools only; the docs "
                 "state it cannot be used for API calls and that using the Coding Plan "
                 "base URL/key outside AI tools may be treated as abuse, risking "
                 "suspension or a ban",
        "source": ["https://ark.volcengine.com/docs/coding-plan-personal-plan-overview "
                   "(updated 2026-12-10)",
                   "https://console.volcengine.com/ark/region:cn-beijing/docs/"
                   "coding-plan-personal-faq (updated 2026-11-30)"],
        "read_at": "2026-12-13",
    }

    latency_bound = {CONCURRENCY: round(CONCURRENCY / statistics.fmean(lat) * 60, 1)}
    latency_bound_p90 = round(CONCURRENCY / pct(lat, 0.9) * 60, 1)

    plans = {}
    for name, q in QUOTAS.items():
        rpm_cap = q["per_5h"] / 300
        target = rpm_cap * SAFETY
        minutes = FORMAL_VOLCANO_CALLS / target
        plans[name] = {
            "rpm_ceiling": round(rpm_cap, 2),
            "rpm_target_with_margin": round(target, 2),
            "hours_needed": round(minutes / 60, 1),
            "five_hour_windows_needed": math.ceil(FORMAL_VOLCANO_CALLS / (q["per_5h"] * SAFETY)),
            "fits_weekly_quota": FORMAL_VOLCANO_CALLS <= q["per_week"],
            "weekly_headroom_pct": round(FORMAL_VOLCANO_CALLS / q["per_week"] * 100, 1),
            "fits_monthly_quota": FORMAL_VOLCANO_CALLS <= q["per_month"],
            "feasible": (FORMAL_VOLCANO_CALLS <= q["per_month"]
                         and FORMAL_VOLCANO_CALLS <= q["per_week"]),
        }

    # latency_bound[CONCURRENCY] is requests per minute
    burst_minutes = QUOTAS["Pro"]["per_5h"] / latency_bound[CONCURRENCY]
    recommendation = {
        "concurrency": CONCURRENCY,
        "fixed_rate": None,
        "pacing_rpm": None,
        "latency_bound_rpm_at_that_concurrency": latency_bound[CONCURRENCY],
        "latency_bound_rpm_at_p90": latency_bound_p90,
        "reading": "no fixed rate is set. 16 requests in flight can sustain "
                   f"~{latency_bound[CONCURRENCY]:.0f} rpm on the measured mean, so a "
                   "5-hour window of 6,000 calls is spent in about "
                   f"{burst_minutes:.0f} minutes and the rest of the window is a wait. "
                   "The plan windows, not the client, set the pace: the run is a "
                   "sequence of bursts separated by waits.",
        "formal_run": {
            "calls": FORMAL_VOLCANO_CALLS,
            "five_hour_windows_needed": math.ceil(
                FORMAL_VOLCANO_CALLS / QUOTAS["Pro"]["per_5h"]),
            "active_minutes_per_window": round(burst_minutes, 1),
            "expected_hours_pro": round(
                math.ceil(FORMAL_VOLCANO_CALLS / QUOTAS["Pro"]["per_5h"]) * 5, 1),
            "expected_hours_lite": plans["Lite"]["hours_needed"],
            "note": "Pro is the only plan whose monthly quota covers 43,200 calls; on "
                    "Lite the monthly cap (18,000) makes the formal run impossible",
        },
        "plan": "Pro (confirmed by the author on 2026-12-13 and written to "
                "config volcano.coding_plan)",
        "compliance": "the vendor clarified and the author confirmed that the Coding "
                      "Plan may be used for this formal experiment; the endpoint stays "
                      "the Coding Plan channel (A-8, A-10)",
        "blocking_question": None,
        "terms_risk": "resolved by the vendor clarification and the author's "
                      "confirmation; the pay-as-you-go channel is documented in config "
                      "as a priced reference only",
    }

    out = {"schema": "volcano_throughput/v1", "measured": measured, "limits": limits,
           "recommendation": recommendation}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8", newline="\n")
    print(json.dumps({"measured": measured["latency_seconds"],
                      "observed_rpm": measured["calls_per_minute_observed"],
                      "span_s": measured["span_seconds"],
                      "plans": {k: {kk: v[kk] for kk in
                                    ("rpm_ceiling", "rpm_target_with_margin",
                                     "hours_needed", "feasible")}
                                for k, v in plans.items()},
                      "concurrency": CONCURRENCY,
                      "latency_bound_rpm": latency_bound[CONCURRENCY]},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

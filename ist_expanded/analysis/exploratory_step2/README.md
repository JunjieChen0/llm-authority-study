# Exploratory Step 2 analyses (amendments A-23 to A-27)

All analyses are post hoc and exploratory. No new model calls; frozen responses and the
confirmatory specification are unchanged. Input for every script:
llm-authority-study/supplementary_2026/formal/score_rows.csv (column-projected,
SHA-256 722f4c3722bee828462c72a2096bf489becc2768575a733da72cf88afac20ece).

- step2/                E4 eight-rule policy contrasts and response-level recovery/loss (A-23, A-24)
    python3 step2/step2.py <score_rows.csv> step2/out.json
- step3/history_10k/    Claude exclusion, leave-one-endpoint-out, mode-gap sensitivity (A-25) and
                        paired rule-vs-R0e differences with 10,000 resamples (A-26; superseded for E4
                        intervals, kept as audit record)
    python3 step3/history_10k/step3.py <score_rows.csv> step3/history_10k/out3.json
- step3/final_1M/       E4 paired differences, 1,000,000 resamples, per-cell RNG streams (A-27);
                        the values reported in the paper and Appendix E.7
    python3 step3/final_1M/step3_e4_1m.py <score_rows.csv> step3/final_1M/e4_paired_1M

Intervals are within-tier Bonferroni-adjusted percentile bootstrap intervals (Tier A: 126
comparisons; Tier B: 63); no adjustment across tiers. The range interval used in an earlier
draft is no longer reported.

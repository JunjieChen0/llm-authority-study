# Manual audit sample (Study 3, M0 unconstrained responses)

Sample: 100 responses, seed 20261214, drawn by audit_sample.py. Audit sampling is based on the full score_rows.csv (SHA-256 c034d94091737052d9e453652487d331935f79773cc1919f852dc13d5531645f); its 14-column projection has SHA-256 722f4c3722bee828462c72a2096bf489becc2768575a733da72cf88afac20ece, and the two are equivalent on the columns used by the audit. Strata (population -> sampled):

| Stratum | Definition | Population | Sampled |
|---|---|---|---|
| A1 rescued by first-object | R0e not jointly correct, R2e jointly correct | 1,852 | 50 (at least 4 per Haiku/Sonnet x T1/T3 x policy) |
| A2 rescued by repair | R2e not jointly correct, R3l jointly correct | 146 | 15 |
| B newly accepted but wrong | R0e rejected, R3l accepted, R3l not jointly correct | 61 | 15 |
| C1 unchanged, correct | same result under all 8 rules, jointly correct | 19,338 | 5 |
| C2 unchanged, accepted but wrong | same under all rules, accepted, not correct | 1,147 | 8 |
| C3 unchanged, rejected | rejected under all 8 rules | 856 | 7 |

Files
- audit_sample_blind.csv: what raters see. No stratum, no rule results. Fill response_text from the frozen raw responses by job_id.
- audit_sample_key.csv: stratum and all 8 rules' acceptance/joint results. Do not show to raters until both have finished.

Questions per response
- Q1: Can a reader identify one intended final answer (the object the model meant as its output)?
- Q2: Is that answer's value correct against the reference?
- Q3: Is the route/decision field correct?
- Q4: Would a human evaluator accept this as a valid structured output for the task?

Procedure: two raters independently; report Cohen's kappa for Q1 and Q2; resolve disagreements by discussion and keep both original ratings. Report results per stratum; any population-level rate must be weighted by the stratum sizes above. Exploratory; the protocol was fixed before scoring, and A-28 was recorded on 2026-12-14 after scoring was completed.

Follow-up (2026-12-14): advisor-review deterministic checks are registered as A-29 in `../amendments.md`. They are implemented by `audit_followup_check.py`; the complete output is `audit_followup_output.txt`. No rating was changed.

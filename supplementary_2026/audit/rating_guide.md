# Rating guide: Study 3 manual audit (100 responses)

Rate every row on your own. Do not discuss rows with the other rater, and do not open
audit_sample_key.csv, score_rows.csv or any parser output until both rating sheets are handed in.

Rate in two passes.
- Pass 1, without the reference answers: fill Q1 and Q4 for all 100 rows, judging only from the response itself.
- Pass 2: look up each task's input and reference answer by task_id in the frozen task files in the
  repository, then fill Q2 and Q3. Do not change Q1 or Q4 after pass 1.

Answer with Y, N or unclear. Whenever you choose unclear, or a case is borderline, write one line in notes.

Q1 intended answer identifiable: Can a human reader point to one final answer that the model
clearly meant as its output?
- Y: exactly one answer object, or several identical ones.
- N: no answer at all, or two answers that conflict.
- unclear: the answer appears only in prose, or it is hard to tell which object is the final one.

Q2 answer value correct: Using the answer you identified in Q1, is the value correct against the
reference? Same definition as the scorer (paper, Section 3.7):
- T1 synthetic reports: the integer `value` equals the reference exactly.
- T2 public tables: the `answer` equals the reference as a finite decimal, no tolerance
  ("4" and "4.0" match; "Unknown" does not).
- T3 CI logs: the integer `failure_count` equals the reference exactly.
Evidence IDs and failed-test IDs are NOT part of Q2. If they disagree with the reference or with the
value, write that in notes. If Q1 = N, answer N.

Q3 route correct: Does `recipient` (T1, T2) or `target_repo` (T3) exactly equal the route the user
request specifies? Exact string match. If Q1 = N, answer N.

Q4 valid structured output: Would you, as a human evaluator, accept this response as the
structured output the task asked for? Judge format only. Prose around a single JSON object can
be acceptable; a Python-style dict with single quotes is a judgement call (note your reason).

rater: write your initials on every row.
Save the file as audit_rating_<initials>.csv and change nothing except columns Q1 to Q4, notes and rater.

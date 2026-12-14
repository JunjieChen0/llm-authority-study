# Formal score export — regeneration record

`score_rows.csv` (the per-job × repeat × rule score export that
`formal_analysis.py` consumes) is **not tracked** in this repository: at
114,354,851 bytes (114.35 MB) it exceeds GitHub's 100 MB per-file limit. It is
listed in `.gitignore`. What **is** tracked is everything needed to rebuild it:
the frozen job manifest, the raw response shards under
`supplementary_2026/pilot/runs_formal/` and
`supplementary_2026/pilot/runs_formal_tail/`, and the two scripts below.

An earlier, repeat-0-only version of this file (39.2 MB) was tracked in commit
`1131c58`; that blob stays in history because it is below the limit and rewriting
history is out of scope. This commit removes the file from tracking so the
114 MB export never enters the repository.

## File identity

- Path (local working tree, ignored by git): `supplementary_2026/formal/score_rows.csv`
- Data rows: **518,400** (+1 header line, 518,401 lines total)
- Size: 114,354,851 bytes
- SHA-256: `c034d94091737052d9e453652487d331935f79773cc1919f852dc13d5531645f`
- Columns: `job_id, task_id, rule, rule_id, accepted, route_correct,
  value_correct, evidence_correct, joint_correct, decoded_sha256, model, family,
  mode, condition, policy, repeat, status`

Rows are 64,800 jobs × 8 rule endpoints (`R0e`, `R0l`, `R1e`, `R1l`, `R2e`,
`R2l`, `R3e`, `R3l`) = 518,400. The repetition index is part of `job_id`
(`family|task|condition|policy|mode|model|repeat`), so each job contributes one
row per endpoint and `repeat` is a batch label, not an extra loop. Repetition
coverage follows the design: tier A has three repetitions, tier B has two.

| repeat | rows | jobs | note |
|---|---:|---:|---|
| 0 | 177,600 | 22,200 | full grid |
| 1 | 177,600 | 22,200 | full grid |
| 2 | 163,200 | 20,400 | the 1,800 tier-B jobs have no third repetition by design |

## Regeneration chain

Two steps, both deterministic functions of tracked inputs:

```
# 1. merge the per-channel shards into the response file the scorer reads
python supplementary_2026/pilot/merge_runs.py \
  --runs-root supplementary_2026/pilot/runs_formal \
  --extra-runs-root supplementary_2026/pilot/runs_formal_tail \
  --out supplementary_2026/formal/responses.jsonl \
  --manifest supplementary_2026/formal/responses_merge.json

# 2. score every record and write the CSV the analysis reads
python supplementary_2026/pilot/formal_score.py \
  --jobs supplementary_2026/formal/jobs.jsonl \
  --responses supplementary_2026/formal/responses.jsonl \
  --out supplementary_2026/formal/score_report.json \
  --csv supplementary_2026/formal/score_rows.csv
```

Step 1 is the same command documented in `RESPONSES_MERGE.md` and reproduces the
merged file at sha256 `915926492d646947ff3d410ae7bda8b203f2b0164a678d6b169d48598f9e1846`
(64,800 lines). Step 2 needs `json-repair` and `pydantic`
(`supplementary_2026/pilot/requirements.txt`); the run recorded here used the
`.g7-venv` interpreter (Python 3.13.14, pydantic 2.14.4).

`jobs.jsonl` itself is ignored (202.6 MB) but is reproducible from
`jobs_manifest.json` plus `formal_prepare.py`; `formal_score.py` only reads it,
it does not modify it.

## Verification (2026-12-14)

Both steps were re-run end to end into an empty temporary directory
(`%TEMP%/rebuild_scores`), from the tracked shards only:

- step 1 output: 64,800 lines, sha256 `915926492d64…9f9e1846` — matches
  `RESPONSES_MERGE.md`.
- step 2 CSV: 518,401 lines, sha256
  `c034d94091737052d9e453652487d331935f79773cc1919f852dc13d5531645f` —
  **byte-identical to the recorded value above** (`cmp` clean).
- step 2 report: identical to the tracked `score_report.json` in every field
  except `inputs.responses.path`, which records the temp path used for the run.
  No scoring value, cell, gate or completeness figure moved.

## Downstream use

`formal_analysis.py --scores supplementary_2026/formal/score_rows.csv` is the
only consumer. Rebuild the CSV before re-running the analysis in a fresh clone;
the analysis result itself is tracked as `analysis.json` (post A-20/A-21) with
`analysis_pre_fix.json` and `analysis_a20_repeat0.json` kept alongside it.

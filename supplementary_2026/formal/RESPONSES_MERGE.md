# Formal merged responses — regeneration record

`responses.jsonl` (the merged 64,800-job response file) is **not tracked** in this
repository: at 134.22 MB it exceeds GitHub's 100 MB per-file limit. It is listed
in `.gitignore`. The raw input shards it is built from **are** tracked, under
`supplementary_2026/pilot/runs_formal/` and
`supplementary_2026/pilot/runs_formal_tail/`.

## Merged file identity

- Path (local working tree, ignored by git): `supplementary_2026/formal/responses.jsonl`
- Lines / unique jobs: **64,800**
- SHA-256: `915926492d646947ff3d410ae7bda8b203f2b0164a678d6b169d48598f9e1846`

## Regeneration

From the repository root, with the tracked shards present:

```
python supplementary_2026/pilot/merge_runs.py \
  --runs-root supplementary_2026/pilot/runs_formal \
  --extra-runs-root supplementary_2026/pilot/runs_formal_tail \
  --out supplementary_2026/formal/responses.jsonl \
  --manifest supplementary_2026/formal/responses_merge.json
```

This regenerates the ignored `responses.jsonl` and rewrites the tracked manifest
`responses_merge.json`. Verified by re-running the command into a temporary
directory on 2026-12-14: the output sha256 matched the recorded value above, the
line count was 64,800, and every manifest field — including
`superseded_records`, `extra_runs_roots`, `shard_read_order`,
`derived_from_raw_body`, and the four per-shard sha256 values — compared equal
to the committed manifest.

## Superseded / duplicate handling

`superseded_records: {"volcano": 30000}` in the manifest is intentional. Per
amendment A-15, the tail shard was seeded with 30,000 already-completed rows
copied verbatim from the primary Volcano shard, so that only the 2,400 final
jobs would be re-sent. `merge_runs.py` reads extra roots before the primary root
and applies the "last record per `job_id` wins" rule, so each of those 30,000
`job_id`s resolves to the original primary-shard row. The seed copy sha256 and
its 30,000/30,000 byte-identical comparison against the primary rows are
recorded in A-15 of `supplementary_2026/drafts/amendments_draft.md`.

## Downstream use

`integrity_check.py`, `formal_score.py`, `formal_analysis.py` and
`release_report.py` read `supplementary_2026/formal/responses.jsonl`. Regenerate
it with the command above before running those scripts in a fresh clone.

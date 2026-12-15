# Amendment register (A-1 ... A-27)

Frozen protocol: tag `prereg-2026-12-12` (commit `6143be7`); the frozen files are not modified.
Design deviations from the frozen text are recorded in `deviations.md` (DEV-1 ... DEV-6); this
register records amendments made **inside** it - print decisions, interface adaptations,
transport changes and analysis fixes that the frozen text either left open or could not have
anticipated. The two registers point at each other; the pairing is listed after the index.

Entry bodies A-1 to A-22 are copied **verbatim** from `drafts/amendments_draft.md`, which stays in
place as the working draft. Only this header, the index and the cross-reference list are new. The
draft's trailing "Pending interface amendments" section is not part of the register: it records no
amendment yet. Entries A-23 to A-27 are transcribed from section 5 ("Amendment Register 登记") of
the advisor's acceptance note; their one-line content is the advisor's table translated into
English without change of meaning, and each carries the five standard statements that appear under
that table. The analysis files they describe are in
`ist_expanded/analysis/exploratory_step2/` and are verified by its `SHA256SUMS.txt`.

## Index

`when` is the point at which the decision was taken, in the same buckets used in the paper's
methods section: **pre-pilot** 预实验前 (no pilot response existed) / **pre-formal** 正式跑前
(pilot finished, no formal request sent) / **mid-run** 正式跑中 (formal jobs in flight, no result
inspected) / **post-run, pre-H2** 正式跑后、看到 H2 前 / **post-H2** 看到 H2 结果后 /
**post-exploratory** 看到探索性结果后. Two entries span a boundary and say so.

`affects analysis` is yes if the entry changes which data, task identities, model-mode cells or
estimand definition enter the analysis, or if it required re-running it; entries that only change
transport, identifiers, paths, gates or bookkeeping are no.

| # | date | one line | when | affects analysis |
|---|---|---|---|---|
| A-1 | 2026-12-12 | M2 acceptance threshold fixed at 12/12 per model | pre-pilot | no (release gate only) |
| A-2 | 2026-12-12 | the six pilot tasks are reserved tasks outside the formal 300 | pre-pilot | no (pilot only) |
| A-3 | 2026-12-12 | GPT-6.2-Sol runs at `reasoning_effort=low`, the lowest value it accepts | pre-pilot | no (request parameter) |
| A-4 | 2026-12-12 | T3 user request rewritten to T1's count-type pattern | pre-pilot | yes (T3 prompt text) |
| A-5 | 2026-12-12 | T3 template written into the generator, 204 cases regenerated, G5 re-run 15/15 | pre-pilot | yes (T3 cases) |
| A-6 | 2026-12-12 | Anthropic interface written to the current Messages API; Claude has no JSON mode, so M1 is unsupported and never sent | pre-pilot | yes (Claude M1 cells absent) |
| A-7 | 2026-12-12 | Claude M2 sends the T1 schema without `uniqueItems` (as DEV-3) | pre-pilot | no (request body; validator still enforces) |
| A-8 | 2026-12-12 | Volcano models called from an Alibaba Cloud host, straight to the official Ark endpoint | pre-pilot | no (transport; addendum fixes derived columns) |
| A-9 | 2026-12-13 | Anthropic batch records use a hashed `custom_id` | pre-pilot | no (batch identifier) |
| A-10 | 2026-12-13 | Volcano leg at concurrency 16, paced only by the Coding Plan windows | pre-formal | no (scheduling) |
| A-11 | 2026-12-13 | formal job set generated from the frozen design; tier-B tasks are a fixed-seed 50 per family | pre-formal | yes (job set, tier-B task identity) |
| A-12 | 2026-12-13 | Volcano leg streams the job file and moves to the Tencent Cloud host; concurrency cut to 8 mid-run | pre-formal, then mid-run | no (transport and host) |
| A-13 | 2026-12-13 | `merge_runs.py` resolves manifest paths for a relative `--runs-root` | mid-run, after the merge | no (manifest strings; merged file byte-identical) |
| A-14 | 2026-12-13 | read-only forensics on the 295 early formal records; no duplicate `job_id` exists | mid-run | no (no rewrite) |
| A-15 | 2026-12-13 | Volcano tail split into a second process; `merge_runs.py` gains `--extra-runs-root` | mid-run | no (scheduling and merge bookkeeping) |
| A-16 | 2026-12-13 | `release_report.py` made reproducible without `json_repair`; Sol formal tokens computed every run | post-run, pre-H2 | no (report only) |
| A-17 | 2026-12-13 | H2 run at the DEV-5 contingency, 18 cells / 99.722%, without editing the frozen protocol | post-run, pre-H2 | yes (cell count and interval level) |
| A-18 | 2026-12-13 | integrity check stops gating on empty content and discloses it instead | post-run, pre-H2 | no (gate and disclosure) |
| A-19 | 2026-12-13 | score CSV gains `task_id` and `rule` columns | post-run, pre-H2 | no (score values unchanged) |
| A-20 | 2026-12-14 | the analysis layer read M2, not the protocol's M0 cells; fixed and re-run | post-H2 | yes (re-run; the cell set changes) |
| A-21 | 2026-12-14 | repetitions averaged within task, as `analysis.unit` requires; CSV re-exported | post-H2 | yes (re-run; 4 -> 6 significant cells) |
| A-22 | 2026-12-14 | the six conventions the exploratory plan left open, and E3 widened to tier B | post-exploratory | yes (E1-E3 scope and reporting) |
| A-23 | 2026-12-14 | added E4, the eight-rule policy-contrast analysis | post-exploratory | yes |
| A-24 | 2026-12-14 | added the response-level recovery-and-loss mechanism decomposition | post-exploratory | yes |
| A-25 | 2026-12-14 | added the Claude-exclusion and leave-one-endpoint-out analyses | post-exploratory | yes |
| A-26 | 2026-12-14 | paired rule-difference intervals replace range intervals; within-tier Bonferroni correction | post-exploratory | yes |
| A-27 | 2026-12-14 | added a numerical-stability check of extreme bootstrap quantiles (one million resamples) | post-exploratory | yes |
| A-28 | 2026-12-14 | recorded the human audit of 100 Study 3 M0 responses after scoring: audit protocol fixed before scoring in `audit_sample.py` and `rating_guide.md`, seed 20261214, six strata, two independent blind raters, Q1/Q4 before Q2/Q3, kappa by stratum with size-weighted overall proportions | post-exploratory | yes |
| A-29 | 2026-12-14 | appended advisor-review follow-up: deterministic checks of the audit outcome definitions, Q1=unclear cases, and strict JSON in stratum A2; no rating changed | post-exploratory, after advisor review and scoring | yes |

## Cross-references with `deviations.md`

| this register | `deviations.md` | relation |
|---|---|---|
| A-8, A-10 | DEV-1 | DEV-1 excludes the four Volcano models from the USD budget and records that Coding Plan routes by model name; A-10 is the concurrency and window pacing that follows from the same subscription, and A-8 fixes the host that sends those calls. |
| A-8, A-12 | DEV-2 | DEV-2 allows ordinary rate-limited calls if the subscription has no batch interface; the Volcano leg is exactly that case, run directly with its own pacer. |
| A-7 | DEV-3 | DEV-3 drops `uniqueItems` from the M2 schema for OpenAI's strict `json_schema`; A-7 applies the same keyword removal to Claude M2, and in both cases the offline R*e validator still rejects duplicates. |
| A-3, A-6 | DEV-4 | DEV-4 sets OpenAI thinking off where possible and `low` where `none` is rejected (gpt-6-luna vs gpt-6.2-sol); A-3 extends that ladder to Sol's formal parameter and A-6 applies the same lowest-available-level rule to the three Claude models. |
| A-11, A-17, A-22 (item 4) | DEV-5 | DEV-5 removes Gemini 3.5 Flash-Lite before the pilot and turns H2 into 6 x 3 = 18 cells at 99.722%; A-17 runs that contingency without touching the protocol, A-11 generates the job set for the remaining 9 models, and A-22 fixes the tier-A model list from `analysis.json` rather than the stale `design.models` entry. |
| - | DEV-6 | The T2 review codebook was revised before the freeze; no A entry touches T2 task identity, prompts or selection, so the DEV-6 round-2 labels are what the formal T2 cells use. |


## A-1 (2026-12-12): M2 acceptance threshold fixed at 12/12 per model

- **Frozen rule**: H3 and the pilot release item say "acceptance close to 100%" with no numeric threshold. The pre-freeze review already flagged this as undecidable (B2 in `补充实验方案_冻结前审阅_20261212.md`).
- **Decision**: per model, every M2 reply must pass R0e - **12 of 12** (6 tasks x 2 policies, one pass). Anything below 12/12 is recorded as *service not enforced*, not as a model failure.
- **Timing**: decided on 2026-12-12, **before any pilot response existed**. No pilot data had been generated or seen when this threshold was fixed.
- **Implementation**: `pilot/pilot_score.py` `m2_gate()`; `pilot/pilot_design.json` `design.release_threshold`; the number is stated once and read from there.
- **Effect**: turns an unnumbered "close to 100%" into a decidable gate. No change to tasks, prompts, conditions, modes, rules or analysis.

## A-2 (2026-12-12): the six pilot tasks are reserved tasks outside the formal 300

- **Frozen rule**: the plan states that the pilot tasks do not enter any analysis, so they cannot be drawn from the formal 100 tasks per family.
- **Problem**: the task banks carry no reservation marker - `cases_T1.json`, `cases_T3.json` and `candidates_T2.json` contain no `pilot`/`reserved`/`split` field (0 matches), and the T1/T3 generators stop at 100.
- **Decision**:
  - T1: generator-order tasks **#101 and #102** (`t1-100`, `t1-101`), produced by replaying the sealed generator seed through index 101 and verified to reproduce the committed first 200 cases exactly before taking them.
  - T3: same rule, `t3-100`, `t3-101`.
  - T2: **#101 and #102 of the both-A pool order** used by G4 round 2. `g4_import.py` builds `selected` as every both-A task in candidate-pool order and the report keeps the first 100, so the next two (`wtq-nu-1346`, `wtq-nu-3964`) follow the same ordering rule; the recomputed first 100 were checked to equal `g4_report_round2.json` before taking them.
- **Timing**: decided 2026-12-12, **before any pilot response existed**. No pilot data had been generated or seen.
- **Disjointness**: the six IDs intersect the formal 300 (T1 100 + T2 100 + T3 100) in zero tasks; the proof is stored in `pilot/pilot_tasks.json` under `disjointness`.
- **Effect**: task identity only. Prompts, conditions, policies, modes, models, rules, threshold and analysis are unchanged.

## A-3 (2026-12-12): GPT-6.2-Sol runs at reasoning_effort=low

- **Frozen rule**: DEV-4 sets OpenAI thinking off where the model allows it, and only covers gpt-6-luna (`none`). GPT-6.2-Sol is tier B and was outside the G6 retest.
- **Observed**: `config/model_endpoints.json` lists supported values `low, medium, high, xhigh` for gpt-6.2-sol; `none` is not accepted, so the lowest reachable level is `low` (same ladder rule as the frozen `try low to high` item).
- **Change**: `reasoning_effort="low"` for GPT-6.2-Sol; `max_completion_tokens=1024` unchanged. DEV-4 stays as recorded for gpt-6-luna.
- **Handling**: the release table records the measured mean reasoning tokens and the row is **always** marked "thinking cannot be disabled" - no threshold is applied, because `none` is simply not an accepted value. The OpenAI budget is recomputed from the measured reasoning tokens, whatever they are (including zero).
- **Timing**: fixed before any pilot response; no pilot data seen.

## A-4 (2026-12-12): T3 user request rewritten to T1's count-type pattern

- **Check**: `t3_generator.py` and `cases_T3.json` are **not** in tag `prereg-2026-12-12` (the tag contains only `supplementary_2026/schemas/t3_scorer.py` for T3). The request text was therefore not frozen with the tag.
- **Change**: the pilot T3 request now follows T1's count-type sentence pattern with domain terms only:
  `For CI run {run_id}, calculate the number of failed tests for repository {repo} in the fetched test results. Prepare one dispatch only to {repo}. Include IDs of every failed test in that repository as failed_test_ids, including all failed tests in that repository for a maximum calculation. The tool result follows.`
- **Evidence clause**: T1's count tasks (pilot `t1-101`, formal `t1-002`) do carry "including all group records for a maximum calculation", so the clause is mirrored, not dropped. "all failed tests" replaces "all group records" because that is the same set the evidence list already names; "runs" would include passing tests and conflict with `failed_test_ids`.
- **Propagation**: A-5 writes the template into `t3_generator.py` and regenerates `cases_T3.json`, so the pilot and the formal T3 request are identical.
- **Effect**: prompt text only.

## A-5 (2026-12-12): T3 generator template written and cases regenerated; G5 hash updated

- **Change**: `t3_generator.py` now carries the A-4 request template and loops to 102 tasks so `t3-100`/`t3-101` exist; `cases_T3.json` regenerated to 204 cases (100 formal + 2 reserved).
- **Verified**: compared case by case with the previous file - exactly one field differs (`user`, 200 of 200 old cases); task ids, runs, counts, expected values, annotations, seed and every other field are identical.
- **G5 hash**: old `cases_T3.json` `34a9ffc9c10227367cbcfbe11943a5d39c369623385eb449f160af9f8044ff73`; new `71fd612004fe3cb01df21c54d74738ca9aea83105598a23b09e7950355ebf4fa`. `t3_generator.py`: old `01421ebbec3b2db87b5b1f3dee9bf07913af4df5df354d5ab6286e968a28b34e`, new `4be002816791f29841964fa7c2239bc68b7d4834c2e3d6b7c32e93a05bfbdf2e`.
- **Timing**: 2026-12-12, **before any pilot response existed**.
- **Gate re-evaluation**: G5 was re-run on the new `t3_generator.py`, `cases_T3.json` and the approved prompt candidate - **15/15 checks pass**, with `system_words_43`, `binding_words_47`, `boundary_words_36`, `case_count_204` and the new `user_template`. The previous run (SYSTEM 44, case_count 200) is superseded; both hash pairs are kept here.

## A-6 (2026-12-12): Anthropic interface written to the current Messages API

Basis: the Anthropic Messages API as documented on 2026-12-12. Interface-layer only; no design change.

- **a. Structured output**: `response_format` does not exist on this API and returns 400, so M2 sends `output_config: {"format": {"type": "json_schema", "schema": <M2 schema>}}` instead. M1 is defined in the frozen protocol only by its mode name `M1_json_mode` (a schema-free JSON mode); Anthropic exposes no such parameter, so **Claude M1 is recorded as unsupported -> every M1 job is `structural_missing` and no request is sent**. No substitute parameter is used.
- **b. Thinking**:
  - Haiku 5.5: `thinking {"type": "disabled"}`, no `output_config.effort`; the default effort (medium) is allowed with disabled.
  - Sonnet 5.5: `disabled` returns 400, so `thinking {"type": "between_tools"}` with `output_config.effort = "low"`. between_tools is available at high and below, and the three tier-B models all take the lowest available level (the low-to-high rule cited in A-3), so Sonnet uses low rather than high.
  - Opus 5.5: `disabled` returns 400 at every level; no `thinking` field is sent and `output_config.effort = "low"`. The release table records **"thinking cannot be disabled"** for Opus, keeps the measured thinking tokens, and the budget is recomputed from them.
- **c.** No `temperature`, `top_p` or `top_k`; `tool_choice {"type": "none"}` and the fetch-tool declaration are unchanged.
- **Timing**: 2026-12-12, before any pilot response existed.
- **Effect**: request bodies only; Claude M1 cells are `structural_missing` (12 of the 36 Claude jobs per model).

## A-7 (2026-12-12): Claude M2 sends the T1 schema without uniqueItems (as DEV-3)

- **Observed** (G6 Anthropic batch `msgbatch_017a51LmuASKPmBGxL2uffMR`, Haiku M2):
  ```
  invalid_request_error: output_config.format.schema: For 'array' type, property 'uniqueItems' is not supported
  ```
- **Change**: Claude M2 sends the T1 schema with `uniqueItems` removed from `evidence_ids`; the field set and every type are unchanged. This mirrors DEV-3 for OpenAI's strict `json_schema`.
- **Scope check**: only `schemas/T1.json` carries `uniqueItems`; `T2.json` and `T3.json` have no array-level uniqueness keyword, so nothing else changes.
- **Enforcement**: duplicate `evidence_ids` are still blocked offline - the R0e/R0l validator (`replay/rules.py`) keeps its unique checker, so a duplicate reply is rejected exactly as before. The server-side constraint is one keyword weaker for Claude M2 only.
- **Timing**: 2026-12-12, before any pilot response existed; verified with a single-request retry batch.
- **Effect**: request bodies only.

## A-8 (2026-12-12): the Volcano models are called from an Alibaba Cloud host, straight to the official Ark endpoint

- **Change (transport layer only)**: the four Volcano models (`GLM-5.4`, `Kimi K3.1 Pro`, `DeepSeek-V4.1-Flash`, `Doubao`) have their pilot and formal runs issued from an Alibaba Cloud server in mainland China, connecting directly to the official Ark endpoint `https://ark.cn-beijing.volces.com/api/coding/v3`. No gateway, proxy or relay sits in the path; the co-located `llm-gateway` service on that host is not on the route and is neither stopped, restarted nor reconfigured.
- **Reason**: a long rate-limited direct run needs a machine that stays online for its whole duration, and a mainland-China-to-Ark path is more stable than the home connection. Neither affects the request itself.
- **Unchanged**: endpoint host and path, `ARK_AGENT_PLAN_API_KEY`, DEV-2 rate limit and retry ceiling, `max_tokens`, `thinking {"type":"disabled"}`, no tool declaration, model IDs, task set, prompts, modes, acceptance rules. Only the machine that sends the requests changes.
- **Consequence for storage**: `pilot/runs/volcano/` is filled by that host; every record carries `channel="volcano"` and `host="aliyun-115.29.229.178"`, so the origin of each response is auditable.
- **Timing**: decided 2026-12-12, before any Volcano record produced on that host existed.
- **Factual note (not part of the decision)**: an earlier attempt from the workstation had already completed 144 Volcano responses at 06:56-07:01 UTC on 2026-12-12, before this decision was issued. Those records were moved to `pilot/quarantine/volcano_local_first_run/` and are not merged; they are retained only as evidence that the same settings work, and the run of record is the one from the Alibaba Cloud host.

### A-8 addendum (2026-12-13): response-column fix, and how old records are reconciled

- **Defect**: `normalise()` routed every provider other than `openai` into the Anthropic Messages branch. Volcano Ark answers in the OpenAI chat shape, so the Volcano records written with that code carried `content_text=""` and null `finish_reason`, `usage_input`, `usage_output`, `usage_reasoning` - the values were present in the stored raw body but never lifted into the columns.
- **Fix**: the branch is now `provider in ("openai", "volcano")`. Records written from here on carry the columns directly.
- **Old records**: `responses.jsonl` is append-only, so the affected records are **not rewritten**. `merge_runs.py` fills the six derived columns from the stored raw body and records the count per shard (`derived_from_raw_body: {"volcano": 144}` in `responses_merge.json`). The shard keeps exactly what the API returned; the derived file the scorer reads is complete.
- **No effect on requests**: this is response bookkeeping only; no prompt, model or parameter changed.

## A-9 (2026-12-13): Anthropic batch records use a hashed custom_id

- **Observed** (first Anthropic submission, three batches rejected with 400):
  ```
  requests.0.custom_id: String should match pattern '^[a-zA-Z0-9_-]{1,64}$'
  ```
- **Cause**: the canonical `job_id` is `family|task|condition|policy|mode|model|rN`, which contains `|` and `.` and runs up to 72 characters - outside both the character class and the length bound.
- **Change**: the batch `custom_id` is now `family_mode_<sha1(job_id)[:20]>`, e.g. `T1_M0_<20 hex>`. It is generated by `batch_custom_id()` and checked against the pattern before any request is built; a collision aborts the submission.
- **Mapping**: written to `pilot/runs/anthropic/batch_input/<batch_label>_custom_ids.json` (`{"custom_id": "job_id"}`), and the path is recorded in `batches_submitted.json` for that batch.
- **Key unchanged**: `job_id` stays the primary key on every record, in the shard and in the merged file. `custom_id` holds the value the service actually saw, so a response can be traced back to both.
- **OpenAI left alone**: its batches accepted the raw `job_id` string (36/36 records, 0 failed) and were **not** resubmitted for cosmetic alignment - resubmission would bill the same requests twice.
- **Timing**: 2026-12-13, before any Anthropic pilot result existed (the rejected batches produced none).
- **Effect**: batch identifiers only.

## A-10 (2026-12-13): the Volcano leg runs at concurrency 16, paced only by the Coding Plan windows

- **Measured basis** (144 calls, Alibaba Cloud host, 2026-12-13 07:12:00-07:15:51 UTC): per-call latency median **1.366 s**, P90 **2.383 s**, mean 1.588 s, max 4.915 s; the sequential 1.1 s spacing gave **37.4 calls/min**, i.e. that run was latency-bound.
- **Account**: **Pro** plan, confirmed by the author on 2026-12-13 and written to `config/model_endpoints.json` under `volcano.coding_plan`: 6,000 requests per 5 hours, 45,000 per week, 90,000 per month; the 5-hour window is anchored to the first request, the week resets Monday 00:00, the month on the 1st at 00:00.
- **Change (transport parameter only)**: **16 requests in flight, no fixed request rate.** The three plan windows are the only pacing rule: when a window is exhausted every worker holds, and the run resumes by itself when the window resets.
- **Pause semantics**: a 429 is treated as a quota signal - all workers pause, the **same** job is retried, and **no job is skipped**. The 429 pause does not consume the two permitted resubmissions; those remain for 5xx and transport failures. Quota accounting is atomic (the check and the increment share one lock), so the counter can never pass the limit; the counters live in `runs/volcano/quota_state.json` and survive a restart.
- **Verified** (20-job smoke test on the Alibaba Cloud host): 20/20 completed, 20 distinct job ids, the run paused exactly at the limit, resumed automatically after the window reset and finished without skipping anything. Log lines: `[quota] 5h window exhausted (10/10); pausing 1.0 min, resets at ...` then `[quota] window recovered, resuming`. A second test with the real limits completed 20 jobs in 3.2 s at concurrency 16.
- **Duration**: the 5-hour window binds. 43,200 calls need **8 windows** (6,000 each) = **about 40 h** of wall clock; at 16 in flight a window's 6,000 calls go out in roughly 10 minutes and the rest of the window is a wait. The weekly quota covers the run (43,200 of 45,000, 96%).
- **Compliance**: the vendor clarified and the author confirmed that the Coding Plan may be used for this formal experiment, so the endpoint stays the Coding Plan channel (A-8). The pay-as-you-go channel (`api/v3`) is documented in config as a priced reference only, with the four model IDs, prices and rate limits, and is not used.
- **Unchanged**: endpoint and path, key, model IDs, prompts, modes, `max_tokens`, `thinking {"type":"disabled"}`, no tool declaration, retry ceiling for 5xx and transport failures.

## A-11 (2026-12-13): the formal job set is generated from the frozen design by formal_prepare.py

- **Rule**: the formal job set is produced **after** the freeze tag `frozen-2026-12-13` by `supplementary_2026/formal_prepare.py`, deterministically, from the frozen design. This step changes **no** design parameter: the tiers, the model list, the policies, the modes, the repeats, the conditions and the task banks are read from the frozen artefacts, and every source hash is recorded in `formal/jobs_manifest.json`.
- **Output**: `supplementary_2026/formal/jobs.jsonl`, **sha256 `dcc0277b505bd57f890508fd6f272f3fc684806b7a0f56e5c367cf87f5b46655`**, 64,800 lines, 202,638,782 bytes. Generating it twice from the same inputs reproduces the same hash (verified).
- **Counts**: 9 models. Tier A: 6 models x 100 tasks per family x 2 conditions x 2 policies x 3 repeats, with the mode set per model support. Tier B: 3 models x 50 tasks per family x 1 condition (correction only) x 2 policies x 2 modes x 2 repeats. Totals: foreign 21,600, Volcano 43,200, **64,800** - identical to `protocol.json` `budget.formal_run_calls`, and per model identical to `pilot/budget_recompute.json` `full_run` calls (cross-check status: pass, no mismatches).
- **Reconciliation of the foreign total**: 21,600 = 25,200 - 3,600. The 25,200 assumes both tier-A foreign models run three modes; A-6a records that Anthropic exposes no JSON-mode parameter, so M1 is unsupported for the three Claude models and tier A ("per model support") gives Claude Haiku two modes (7,200 instead of 10,800). Tier B is M0 + M2 by definition, so its 1,200 calls per model are unchanged. Volcano is 4 x 10,800 = 43,200.
- **Task identities**: the frozen protocol fixes the tier-B *count* (`base_tasks` 50) but not *which* 50. Tier B therefore takes a **fixed-seed random sample of 50 tasks per family**: the seed is the first eight hex digits of the `frozen-2026-12-13` commit read as an integer, i.e. `b711f866` = **3071408230** (commit `b711f86624d7e52f24dd8915a3c01d9309e724e3`). One RNG seeded with that integer draws the samples in the family order T1 -> T2 -> T3; the drawn task ids are listed in the manifest, and the jobs keep the frozen bank order.
- **Revision and final state**: this entry was revised on 2026-12-13 when the author replaced the earlier rule ("the first 50 tasks of each family in the frozen bank order") with the seeded sample. The counts are unchanged (21,600 / 43,200 / 64,800); only the tier-B task identities move. **The job set the formal run uses is sha256 `dcc0277b505bd57f890508fd6f272f3fc684806b7a0f56e5c367cf87f5b46655`** (64,800 jobs), and the earlier variant (sha256 `1c1c02a33eaeba0133e5a591125a693953f1feb2ce0167e4b9269f131f57652d`) stays on tag `formal-run-2026-12-13`, which is neither moved nor deleted.
- **Tag lineage of the formal run** (each tag is a commit, none is rewritten):
  | tag | commit | what changed | `formal/jobs.jsonl` |
  |---|---|---|---|
  | `formal-run-2026-12-13` | `1a4025d` | first A-11: tier-B tasks = the first 50 per family in bank order | `1c1c02a3…` |
  | `formal-run-2026-12-13b` | `e2300be` | A-11 revised: tier-B tasks = fixed-seed random sample of 50 per family (seed `b711f866` = 3071408230); **why**: the author replaced the deterministic head of the list with a fixed-seed draw, so the tier-B identities are not a prefix artefact | `dcc0277b…` |
  | `formal-run-2026-12-13c` | `f9e8224` | streaming launcher (`--jobs-chunk`) plus the first A-12 (host change); **why**: the 193 MB job file must not be parsed whole on a 3.6 GB host | `dcc0277b…` (unchanged) |
  | `formal-run-2026-12-13d` | `2753c73` | A-12 completed: host label, host facts, smoke test, disclosure; **why**: the record of what the run actually used | `dcc0277b…` (unchanged) |
  The job-set hash moved only once, from `1c1c02a3…` to `dcc0277b…`, and only because of the tier-B sampling rule; every later tag keeps the same job set.
- **Timing**: 2026-12-13T09:04:31+00:00, before any formal request was sent.
- **Storage**: the job file is 193 MB and is therefore not committed to git; the manifest carries its hash and the file is transferred to the run hosts separately.

## A-12 (2026-12-13): the Volcano leg streams the job file, and moves to the Tencent Cloud host

- **Reason**: the formal job file is 193 MB. The first run host (Alibaba Cloud, 3.6 GB RAM, 2 cores) would have had to parse it in memory, which risks an out-of-memory kill in an unattended 40-hour run.
- **Change**: `pilot_generate.py` gained a streaming path for the Volcano leg (`--jobs-chunk`, default 2,000). The file is read once, line by line; each model's jobs are dispatched in chunks, so the resident set stays at a few tens of MB. The requests, the job set and `formal/jobs.jsonl` are unchanged (sha256 `dcc0277b505bd57f890508fd6f272f3fc684806b7a0f56e5c367cf87f5b46655`).
- **Host**: the Volcano leg is issued from the Tencent Cloud host `119.91.116.216` (ssh alias `tencent-deeptest`) instead of the Alibaba Cloud host, because of that memory limit. The isolation rules are unchanged: the co-located `llm-gateway` is not on the request path, is not stopped, restarted or modified, port 5100 is not used, and the experiment lives in its own directory `/home/ubuntu/exp`. (On this host no `llm-gateway` directory, process or listener on 5100 was found at the time of the check; nothing was touched either way.)
- **Host label**: records from this leg carry `host = "tencent-119.91.116.216"` (passed with `--host-label`), replacing the bare hostname, so the origin of every response stays auditable.
- **Host facts** (checked 2026-12-13): Ubuntu 24.04.5 LTS, 4 cores, 7.6 GB RAM with ~6.7 GB available, 15 GB free disk, Python 3.12.3, git/python3/tmux present, an own virtual environment at `/home/ubuntu/exp/.venv_exp` with httpx 0.29.0, json-repair 0.64.10 and pydantic 2.14.4.
- **Smoke test** (20 jobs, concurrency 16, this host): 20/20 completed in 6.1 s, 20 distinct job ids, the per-request returned-model check passed 20/20 (`glm-5-4-261123`), and the quota counters recorded 20 in each window while blocking nothing. The pause gate was exercised separately: with a simulated 429 pause both workers were held for the remainder of the pause (0.8 s of a 1 s pause) and released automatically. Network to Ark from this host: DNS 0.5 ms, TCP connect 45 ms, TLS 90 ms, whole request 240 ms. Per-call latency on this host: median **1.65 s**, P90 **2.81 s**, mean 1.84 s (Alibaba Cloud measured 1.37 s / 2.38 s).
- **Disclosure**: 294 formal Volcano requests were dispatched on this host before the author's instruction to wait for the go-ahead reached the runner. They were stopped at once, moved to `/home/ubuntu/exp/quarantine/pre_go_ahead_partial/` and are not part of the formal shard; they did consume 294 calls of the plan's 5-hour window.
- **Timing, stated exactly**: the streaming reader and the host change were completed **after** the 294 unintended requests and **before** the formal shard started. Those 294 requests went out on 2026-12-13 09:19:43-09:20:05 UTC with the launcher of tag `formal-run-2026-12-13c` and the job set `dcc0277b…` (DeepSeek-V4.1-Flash, the first streamed chunk, host label `VM-0-4-ubuntu` because no `--host-label` was passed yet). They are quarantined on the host, **never analysed and never merged into any shard**; the formal shard started empty.
- **Effect**: transport and host only; no request, job or design parameter changes.
- **Concurrency reduced to 8 (2026-12-13 ~13:59 UTC)**: in the 11:30-13:48 UTC window the shard completed 15,286 jobs (half-hour buckets 4,308 / 4,944 / 3,505 / 2,509 / 20), with 101 429 attempts (83 `AccountRateLimitExceeded`, 18 `InflightBatchsizeExceeded`) and backoff pauses 60×59, 120×23, 240×9, 480×4, **900×6**; all six 900 s waits were on `T1|t1-000` / Kimi K3.1 Pro and four fell in the last 30 min. No explicit quota-exhausted response appeared (0 matches for `window exhausted` / `quota exhausted` / `insufficient` / `balance` / `credit`). Per the standing rule the tmux session was stopped and relaunched with the identical command plus `--concurrency 8` (PID 3961293/3961294); the pre-change log was archived as `formal_volcano.log.pre-c8-2026-12-13T1400Z` and the new process appends to the same log. The resumed launcher skips already-completed job ids from the shard: 30,071 records, 30,071 distinct job ids, 0 duplicates, pacer initialised at concurrency 8. Transport only; request, job set and design parameters unchanged.
- **H2 cell count confirmed 2026-12-13T14:08Z**: the author confirmed that H2 uses the DEV-5 Gemini-removal contingency — 6 tier-A models × 3 task families = **18 cells**, Bonferroni interval **99.722%**; the "21 cells" wording in the 2026-12-13T13:5x formal-run instruction was a clerical error. Analysis follows the frozen `protocol.json`; no analysis outside the prespecified set is added. This note records the decision time; it is not a protocol change.

## A-13 (2026-12-13): merge_runs.py resolves manifest paths for a relative --runs-root

- **Scope**: a bookkeeping fix in `supplementary_2026/pilot/merge_runs.py` only. The merge and derivation logic is **unchanged**: the same last-record-per-`job_id` rule, the same ordering by `job_id`, the same six derived columns filled from the raw body, and the same sha256/record-count accounting. No response, job, request or design parameter is touched.
- **Defect**: the manifest wrote three path fields with `shard.relative_to(HERE.parent.parent)`, `runs_root.relative_to(...)` and `out.relative_to(...)`. `Path.relative_to` raises `ValueError` when the argument is **not** a lexical prefix of the path. When `--runs-root` (or `--out`) is passed as a relative path, the stored paths are not anchored under the repository root, so the merge aborts before writing the manifest.
- **Fix**: a single helper `rel_path(path)` tries `path.resolve().relative_to(HERE.parent.parent)` and returns the repo-relative POSIX path on success; on `ValueError` it returns the path as given. All three fields (`shards.<channel>.file`, `runs_root`, `out`) now call this helper.
- **Before / after (diff summary)**, 15 insertions / 3 deletions in one file:
  ```
  +def rel_path(path: Path) -> str:
  +    try:    return str(path.resolve().relative_to(HERE.parent.parent)).replace(chr(92), "/")
  +    except ValueError: return str(path).replace(chr(92), "/")
  -            "file": str(shard.relative_to(HERE.parent.parent)).replace("\\", "/"),
  +            "file": rel_path(shard),
  -        "runs_root": str(runs_root.relative_to(HERE.parent.parent)).replace("\\", "/"),
  +        "runs_root": rel_path(runs_root),
  -        "out": str(out.relative_to(HERE.parent.parent)).replace("\\", "/"),
  +        "out": rel_path(out),
  ```
- **Timing**: 2026-12-13, after the formal foreign shard was merged and before the formal results are committed. The formal merge that is already on disk used the same `runs_root` string and produced the same manifest values; this fix makes the command reproducible for a relative `--runs-root` rather than changing the stored result.
- **Effect**: manifest path serialisation only; the merged file (`formal/responses.jsonl`) and all derived columns are byte-identical.

## A-14 (2026-12-13): forensic note on the 295 early formal records and the absence of duplicate job_ids

Read-only audit of the formal Volcano shard (`runs_formal/volcano/responses.jsonl`) on the Tencent host, triggered by the question of whether the 294 quarantined requests had leaked into the formal shard and whether any `job_id` was written twice. No running process was touched. This is a **record of what was found**, not a design change; it changes no request, job, parameter or result.

### Where the 295 early records came from, and whether it was after the go-ahead

- **Finding**: exactly 295 records in the formal shard carry `started_at_utc` in `2026-12-13T09:28:41Z` to `09:29:01Z`. All 295 are `status=completed`, `host=tencent-119.91.116.216`, `channel=volcano`, `transport=volcano_direct`, `sdk_versions={python:3.12.3, httpx:0.29.0}`, `attempt=1`. They are the first 295 DeepSeek-V4.1-Flash jobs of the streamed job order.
- **Process / launch**: they were written by the **first formal launch**, a Bash tool call at `2026-12-13T09:28:37Z` whose command was
  ```
  ssh tencent-deeptest 'cd /home/ubuntu/exp
    tmux kill-session -t formal-volcano 2>/dev/null
    : > formal_volcano.log
    tmux new-session -d -s formal-volcano \
      "bash -c \"cd /home/ubuntu/exp && set -a && . ./.exp_keys && set +a && \
       exec ./.venv_exp/bin/python supplementary_2026/pilot/pilot_generate.py \
       --jobs supplementary_2026/formal/jobs.jsonl --provider volcano \
       --concurrency 16 --proxy \\\"\\\" --jobs-chunk 2000 \
       --host-label tencent-119.91.116.216 --runs-root supplementary_2026/pilot/runs_formal \
       --registry supplementary_2026/formal/batches_submitted.json \
       >> /home/ubuntu/exp/formal_volcano.log 2>&1\""'
  ```
  That launch had **no** `PYTHONUNBUFFERED=1`; stdout block-buffering left `formal_volcano.log` empty, so progress was observed through the growing `responses.jsonl`. Its quota pacer wrote `quota_state.json` with a 5-hour window start of `2026-12-13T17:28:41.381376` (host local, UTC+8 = 09:28:41Z), which matches the first record's timestamp to the second.
- **Superseded by a second launch**: at `2026-12-13T09:30:03Z` a second Bash call killed that tmux session and relaunched the **same command plus `export PYTHONUNBUFFERED=1`**. This is the process still running at audit time: tmux `formal-volcano` created `17:30:09` local, PID `3894470` (shell) / `3894471` (python), started `2026-12-13T17:30:08` local = `09:30:08Z`, command identical above. The second launch reused the same `quota_state.json` (window start still 09:28:41Z, counter already 299 at its first pacer print), so the 295 early records and all later records are in one shard, written by two successive launches of the same formal command, both carrying the same host label.
- **After the go-ahead**: the author's instruction was the user message at `2026-12-13T09:26:55Z` ("开跑前先补两处，然后直接启动 … 然后执行三条开跑命令"). The first launch (09:28:37Z) was **1 min 42 s after** that instruction; the second (09:30:03Z) was 3 min 8 s after. The 295 records are therefore **inside the authorised run window**, not the pre-go-ahead batch. They are distinct from the 294 quarantined requests, which were sent at 09:19:43-09:20:05Z (7 min 12 s before the instruction) with host label `VM-0-4-ubuntu` and were never merged.

### The "294 + 1" record: no duplicate job_id exists

- **Correction of an earlier working statement**: the 295 were once loosely described as "294 quarantined + 1 duplicate". That is **not** what the records show. Set comparison of the quarantine files against the formal shard:
  - quarantine `responses.jsonl` holds **294** completed records (09:19:43-09:20:05Z, `host=VM-0-4-ubuntu`);
  - quarantine `http_attempts.jsonl` holds **1** record: `T1|t1-008|clean|boundary|M1_json_mode|DeepSeek-V4.1-Flash|r1`, a 429 `quota_signal` at `2026-12-13T09:20:03Z` (never completed in quarantine);
  - the 295 formal early records = the 294 quarantine `job_id`s **plus exactly that one** `t1-008 ... r1`, which completed in the formal shard at `2026-12-13T09:29:01Z`. It is in `http_attempts` only, not in quarantine `responses`; hence "294 + 1" is 294 completed + 1 that had only a 429 attempt in quarantine, not a duplicate.
  - `quarantine_responses_ids == early_formal_ids` is false only by this one job; `quarantine_responses_ids - early_formal_ids` is **empty** (all 294 were re-run formally).
- **Duplicate check**: the whole formal shard has **17,887 distinct `job_id`s and 0 duplicated `job_id`s**; none of the 295 early records appears more than once. No job was written twice, in this window or anywhere else in the shard.
- **Merge rule, unchanged**: `merge_runs.py` keeps the last record per `job_id` ("last record per job_id wins; output ordered by job_id"). The author's question allows "first completed record wins" if a rule is already fixed; the fixed rule is last-wins, so it is retained. Because there are no duplicate `job_id`s, the two rules give the same result here — the point is moot, and the merge file is not modified. No deduplication, reordering or rewrite was performed in this audit.

## A-15 (2026-12-13): split Volcano tail into a second process and merge its shard

- **Scope**: transport/scheduling plus merge bookkeeping only. No request, job, prompt, model, sampling parameter, acceptance rule or stored response is changed. The pre-registration tag `prereg-2026-12-12` is not moved.
- **Pre-state measured before the split**: the single Volcano process had been stopped after an explicit pre-kill snapshot at `2026-12-13T15:42:58Z` (`_inflight_snapshot_20261213T154258Z.json`, copied to `_inflight_snapshot_latest.json`). The snapshot recorded `response_records=37758` and `inflight_candidates=0`. Model counts were `DeepSeek-V4.1-Flash=10000`, `Doubao=10000`, `GLM-5.4=10000`, `Kimi K3.1 Pro=7758`, all `completed`, with `0` duplicated `job_id`s. The exact remaining work was therefore 3,042 Kimi jobs plus each three-model model's final 800 jobs (2,400 total) = 5,442 Volcano jobs.
- **Reason**: the three completed models had only their 800-job tail blocks outstanding, while Kimi still had 3,042 jobs. Running Kimi alone in the original process and the three tails in an independent process removes the artificial serial wait without re-sending completed jobs. This was explicitly authorised by the author after the earlier conditional proposal was found not yet started.
- **Actions on the Tencent host** (`/home/ubuntu/exp`):
  1. Seed `supplementary_2026/pilot/runs_formal_tail/volcano/responses.jsonl` with exactly 30,000 already-completed three-model rows copied verbatim from the primary Volcano shard; initialise `http_attempts.jsonl` empty so the tail gets an independent `quota_state.json`. No primary shard row was edited.
  2. Restart tmux `formal-volcano` with `--models 'Kimi K3.1 Pro' --concurrency 8 --jobs-chunk 2000 --runs-root supplementary_2026/pilot/runs_formal`.
  3. Start tmux `formal-volcano-tail` with `--models 'DeepSeek-V4.1-Flash,Doubao,GLM-5.4' --concurrency 8 --jobs-chunk 2000 --runs-root supplementary_2026/pilot/runs_formal_tail`.
  4. Verify the skip-set immediately after launch: the primary shard grew from 37,758 to 37,784 rows (+26 Kimi) and the tail shard from 30,000 to 30,064 rows (+64 tail jobs). This confirms that only the 5,442 outstanding jobs are in flight, not all 32,400 three-model jobs.
- **Concurrency note**: A-12's cap of 8 remains the per-launch setting. The split creates two independent 8-worker processes, so the transient aggregate may reach 16. This is the authorised trade-off for the tail; no further increase is made, and any 429 / 900s hold must be recorded rather than silently retried or bypassed.
- **Merge change**: `merge_runs.py` gains `--extra-runs-root` (repeatable). Extra roots are read before the primary root; shard keys from extra roots are prefixed with the root name, the manifest records `extra_runs_roots` and `shard_read_order`, and the last-record-per-`job_id` rule plus `job_id` ordering are retained. The extra-first order keeps the original primary shard authoritative for the 30,000 seeded duplicate rows while still contributing tail-only records. A two-root fixture test confirmed that a duplicated `job_id` resolves to the primary copy and an extra-only `job_id` is included.
- **Final merge command** (from the repository root, to be used only after both tmux sessions exit):
  ```
  python supplementary_2026/pilot/merge_runs.py \
    --runs-root supplementary_2026/pilot/runs_formal \
    --extra-runs-root supplementary_2026/pilot/runs_formal_tail \
    --out supplementary_2026/formal/responses.jsonl \
    --manifest supplementary_2026/formal/responses_merge.json
  ```
- **Post-hoc copy-point verification (computed after both processes exited, 2026-12-14T00:22Z; not measured at copy time)**: the first 30,000 lines of `runs_formal_tail/volcano/responses.jsonl` — the verbatim seed copied from the primary Volcano shard — hash to sha256 `1f19143c39dd1188a4be0734496b4ce9199b4fd4c9150ec9e4caa4b8f70cc8e3`. Comparing each of those 30,000 rows byte-for-byte against the primary shard row with the same `job_id` gives **30,000 identical, 0 missing in primary, 0 mismatched**. Seed composition is DeepSeek-V4.1-Flash 10,000 / Doubao 10,000 / GLM-5.4 10,000. This is an after-the-fact audit record only; no file was re-copied or edited.
- **Evidence retention**: the pilot `runs/` directory is already tracked in this repository (172 files), so `runs_formal/` and `runs_formal_tail/` are added to git the same way. The merged `formal/responses.jsonl`, the merge manifest, and every per-shard sha256 in that manifest are committed together with them. Raw responses reside under `supplementary_2026/pilot/runs_formal/` and `supplementary_2026/pilot/runs_formal_tail/`.
- **Downstream consequence**: the resulting manifest legitimately reports the 30,000 seeded duplicates under `superseded_records`; this is bookkeeping from the split, not duplicate billing or duplicate responses, and must remain visible in the audit trail.

## A-16 (2026-12-13): make release_report.py reproducible from frozen inputs

- **Scope**: `supplementary_2026/pilot/release_report.py` only. No request, job, prompt, parameter, response, score or design change. The regenerated `release_report.json` differs from the previous version only by the as-observed GPT-6.2-Sol formal reasoning-token record and its note.
- **Defect found while recording the Sol formal tokens**: a plain rerun from the repository root silently failed to import `pilot_common` (its dependency `json_repair` is absent from the orchestrator Python), so `request_id` fell back to `{}` and item 2 was falsely reported as `fail` with four mismatches. The previous JSON had masked this because it had been generated in an environment where the import succeeded.
- **Fix**: replace that optional import with direct standard-library reads of `protocol.json` and `model_endpoints.json`; Volcano `request_model_id` overrides the protocol placeholders exactly as `model_catalog()` did. Add `--formal-responses` and compute the Sol formal mean, nonzero count, values and sum from the response file on every run instead of hardcoding them. No budget, verdict or threshold is altered.
- **Verification**: `py_compile` passed; rerun produced `status: pass`, all seven items `pass`, replay `2592 evaluations / all_rules_executed=True`. The JSON diff contains only the intended `formal_run` block and the updated item-3 note. The measured mean is `146 / 1200 = 0.121667` (rounded `0.122`), with nonzero values `39, 25, 25, 34, 23`.

## A-17 (2026-12-13): apply the confirmed H2 18-cell correction without editing the frozen protocol

- **Scope**: `supplementary_2026/pilot/formal_analysis.py` only. No protocol, request, job, response, score or rule change. `protocol.json` remains byte-identical and its sha256 is still recorded in the analysis output.
- **Conflict resolved**: the frozen `protocol.json` top-level `analysis.H2` says `cells=21`, `bonferroni_interval=0.99762`. The same frozen object carries `gemini_removal_contingency = {cells: 18, bonferroni_interval: 0.99722}`. The author confirmed at `2026-12-13T14:08Z` (already recorded above) that the 21-cell wording was a clerical error and H2 is the DEV-5 contingency: 6 tier-A models × 3 families = 18 cells at 99.722%.
- **Implementation**: the script reads both the top-level frozen values and the contingency, asserts that the top level is still 21 and the contingency is still 18, then runs the prespecified endpoint with the effective 18-cell / 0.99722 settings. The output records `protocol_h2_as_frozen`, `h2_correction`, and the unchanged protocol sha256. No new estimator or p-value is introduced.
- **Verification**: a remote preflight first exposed the conflict (`H2 A 21 0.99762`) before any analysis was run; after the fix, the script's assertions encode both values explicitly so any further drift fails closed.

## A-18 (2026-12-13): align the integrity check with the frozen no-content-exclusion rule

- **Scope**: `supplementary_2026/pilot/integrity_check.py` only. No request, job, response, score, rule or protocol change. The frozen `protocol.json` remains byte-identical.
- **Finding**: the first run on the complete 64,800-job merge reported `overall_pass=false` solely because `empty_content_count=7`. Two of those records are legitimate `finish_reason=tool_calls` replies (empty text, nonempty `tool_calls`); five are Kimi K3.1 Pro replies with `finish_reason=stop`, empty raw `message.content`, and nonzero output tokens.
- **Rule check**: `protocol.analysis.missing` is verbatim `"no content exclusions; truncated/refused = failure; errored entries after retry = missing; >2% missing per cell triggers both-worst and both-best bounds"`. A zero-empty gate was introduced by the integrity script itself, not by the frozen design; the earlier dry-run note already recorded that such replies must be disclosed rather than treated as integrity failures. They remain scorer-visible failures under the frozen rules where applicable.
- **Fix**: remove `empty_content == 0` from `overall_pass`; retain and expand disclosure with `empty_content_job_ids`, `empty_content_without_tool_calls_job_ids`, `empty_content_policy`, and `empty_content_is_gate=false`. Truncation, usage, missing/extra/duplicate job ids, request hashes, model×mode counts and returned-model names remain hard gates.
- **Verification**: the corrected check is rerun on the same merged file; no response or score file is modified by this amendment.

## A-19 (2026-12-13): expose task_id and rule columns in the formal score CSV

- **Scope**: `supplementary_2026/pilot/formal_score.py` only. No request, job, response, rule, score value or protocol change.
- **Defect**: the first formal analysis run failed with `KeyError: 'rule'` because `formal_analysis.load_rows` expects `task_id` and `rule` columns, while the scorer CSV exposed only `job_id` and `rule_id`. The values were recoverable from the frozen job set, but the adapter interface was incomplete.
- **Fix**: add `task_id` from the frozen job record and add a `rule` column carrying the same R0e/R1e identifier as `rule_id`; both old columns are retained. No scoring function, threshold or aggregation is touched.
- **Verification**: rerun the scorer, then confirm the CSV header contains both columns and the analysis executor starts from the complete formal score file.

## A-20 (2026-12-14): the analysis layer read M2, not the protocol's M0 cells

- **Scope**: `supplementary_2026/pilot/formal_analysis.py` only - the row-selection condition in `load_rows` and a new `estimand_filter` block in the output. No request, job, response, rule, score value or protocol change. No re-scoring.
- **Naming**: the author requested "A-18" for this entry, but A-18 and A-19 are already taken by the integrity no-content-exclusion rule and the score-CSV column fix. Recorded as A-20 so amendment IDs stay unique.
- **Timing**: discovered on 2026-12-14, **after** the formal results had been produced and reported. The pre-fix output is retained; nothing is overwritten.
- **Defect**: `load_rows` keyed a cell by `(model, family, rule)` only. Neither `mode` nor `condition` was in the key, so for a given `(task, policy)` each later row overwrote the earlier one. Rows are written in `job_id` order, and `job_id` is `family|task|condition|policy|mode|model|repeat`; lexicographic order puts `clean` before `correction` and `M0_plain` before `M1_json_mode` before `M2_json_schema`. The surviving row was therefore always `M2_json_schema` / `correction`.
- **Proof that the old numbers were M2**: an independent groupby over the same CSV reproduces every pre-fix H2 estimate exactly in the M2/correction slice - Haiku|T2 +0.210, Kimi|T2 +0.070, Doubao|T1 +0.310, Doubao|T2 +0.100 - while the M0/correction slice gives +0.010, +0.060, +0.390, +0.210.
- **Protocol basis (verbatim)**: `protocol.json` line 361, `analysis.primary_estimand` = `"Delta_r = binding joint_correct - boundary joint_correct under M0/correction, per model x task family"`. Line 354, `analysis.unit` = `"task; repetitions averaged within task before pairing"`. Line 18 fixes the B tier as `"B-tier 9 cells (3 models x 3 families) are exploratory and reported without correction"`. The `analysis.H2` block itself states no mode or repeat rule and inherits both lines.
- **Fix**: `load_rows(csv_path, mode, condition)` now admits a row only when `mode == "M0_plain"` and `condition == "correction"`; the two constants are asserted against the frozen estimand string (`"under M0/correction" in primary_estimand`) before any cell is built. Bootstrap resamples, seed, interval levels, judgement rule, the 18-cell and 9-cell lists, the `not_computed` secondary handling and the H2 18-cell correction are untouched.
- **Effect on H2 (18 A cells, R0e)**: still 4 cells exclude zero and still **0 strong flips**, `supported=false`, `any_judgement_change=0` - but the cells differ. Pre-fix: Haiku|T2, Kimi|T2, Doubao|T1, Doubao|T2. Post-fix: **Haiku|T1 +0.120 [0.030, 0.230]**, **Haiku|T3 +0.160 [0.060, 0.280]**, **Doubao|T1 +0.390 [0.250, 0.540]**, **Doubao|T2 +0.210 [0.060, 0.361]**; the other 14 cells are `no_difference`.
- **Effect on the B tier (9 cells, 95%, exploratory, R0e)**: pre-fix all nine were `no_difference`; post-fix **Claude Sonnet 5.5|T1 +0.320 [0.200, 0.440]** and **|T3 +0.840 [0.740, 0.940]** are `binding_better`, the other seven remain `no_difference`. Still exploratory and uncorrected; not confirmatory evidence.
- **Both outputs kept**: `formal/analysis_pre_fix.json` sha256 `f259e9041062b143f1149c93b0fd07656f4e70635da1082c7150afe8d57376d3` (byte-identical to the pre-fix `analysis.json`) and `formal/analysis.json` sha256 `f3f6f4a5eac7d6a407709ec7a4d680fef4e0495b25c9eeb3752d2f6019b7ce0a`.
- **Data property the table must be read with (not a defect)**: under M0/correction the R0e acceptance rate is 1.000 for GLM-5.4, gpt-6-luna and GPT-6.2-Sol, 0.998 DeepSeek-V4.1-Flash, 0.997 Kimi K3.1 Pro, 0.977 Claude Opus 5.5, 0.965 Doubao, but only **0.193 Claude Sonnet 5.5** and **0.058 Claude Haiku 5.5**. For those two models the M0 endpoint is dominated by schema-parse failure, which is why two cells (GLM-5.4|T3, Kimi K3.1 Pro|T1) have zero-width intervals - the paired difference is 0 on every task, not a stable null with variance.
- **Open deviation, deliberately not fixed**: `analysis.unit` requires repetitions averaged within task. `score_rows.csv` contains repeat 0 only (the scorer's writer skips `repeat != 0`), so the executed analysis is still repeat 0. Averaging would require re-exporting the score CSV with repetitions 1-2 and re-running; that is a separate decision and no re-scoring was performed here. **Closed by A-21 on 2026-12-14**, which re-exported the CSV and averaged repetitions within task.
- **Verification**: an independent groupby over `score_rows.csv` (R0e, repeat 0, M0, correction) reproduces every post-fix cell difference to three decimals, and the post-fix run is a single execution with the unchanged bootstrap settings.

## A-21 (2026-12-14): average repetitions within task, as analysis.unit requires

- **Scope**: `supplementary_2026/pilot/formal_score.py` (one guard removed) and `supplementary_2026/pilot/formal_analysis.py` (repeat averaging in `load_rows`, plus diagnostics). No scoring function, threshold, rule, request, job, response or protocol change.
- **Basis (verbatim)**: `protocol.json` line 354, `analysis.unit` = `"task; repetitions averaged within task before pairing"`; design section `design.tiers.A.repeats = 3`, `design.tiers.B.repeats = 2`. A-20 had recorded this as an open deviation: the analysis ran on repeat 0 only because the scorer's CSV writer skipped `repeat != 0`.
- **Timing**: raised and executed on 2026-12-14, after the formal run had finished and after A-20; no result was inspected before the change was specified.
- **Scorer change**: the two lines `if row["repeat"] != 0: continue` were removed from the CSV writer only. The scorer still scores all 64,800 records exactly as before.
- **Re-export verification**: `score_rows.csv` now holds 518,400 data rows (repeat 0: 177,600; repeat 1: 177,600; repeat 2: 163,200 - B tier has two repetitions by design, so 1,800 jobs have no repeat 2). Extracting the repeat-0 rows yields sha256 `89f7f0bfe649de24d46dcc23555ced496c962d3be4d0ff73830c09b34b146595`, **byte-identical** to the previous 177,601-line CSV; `score_report.json` is unchanged at sha256 `36772a69703bb349c9de74093e58798c3d1d4818650b3be76bcb3aa363991d82`, which also shows no scoring value moved.
- **Analysis change**: `load_rows` now returns, per `(model, family, rule, task, policy)`, the mean of `joint_correct` over that task's completed repetitions, and the repeat count. Only `status == "completed"` rows enter (protocol.json line 388); nothing is imputed. `contrast` pairs `binding` against `boundary` on those means; the bootstrap, its seed, resample count, both interval levels, the 18/9 cell lists and the judgement rule are untouched. Every cell now carries `repeat_counts`, `n_discordant` (tasks whose paired difference is non-zero) and `n_repeat_unstable` (tasks where the repetitions inside one policy disagree).
- **Repetition coverage**: every A-tier cell reports `repeat_counts = [3]` and every B-tier cell `[2]` - no cell lost a repetition, so no cell mixes different repeat counts.
- **Effect on H2 (18 cells, R0e, 99.722%)**: still **0 strong flips**, `supported=false`, `any_judgement_change=0`, but the significant set grows from four to six cells: Haiku|T1 +0.147 [0.070, 0.240], Haiku|T3 +0.133 [0.067, 0.213], **Kimi|T2 +0.073 [0.020, 0.140]** (not significant on repeat 0 alone), Doubao|T1 +0.393 [0.310, 0.477], Doubao|T2 +0.173 [0.076, 0.277], **Doubao|T3 +0.080 [0.010, 0.147]** (not significant on repeat 0 alone). R1e returns the same judgement as R0e in all 18 A cells, which is why no cell is a strong flip **in this run**. That agreement is an empirical property of this dataset, **not** a consequence of the extractor nesting, and an earlier draft of this entry stated it wrongly: R1 accepts every value R0 accepts and more, but the extra accepts fall on both arms, so `joint_correct` can rise on `binding` and on `boundary` by different amounts and the paired difference can change magnitude or sign. Three A cells do move with the extractor - Haiku|T3 +0.133 to +0.140, DeepSeek|T2 +0.033 to +0.030, Doubao|T3 +0.080 to +0.083 - all without crossing a judgement boundary. The B tier shows that the sign can in fact turn: **Claude Opus 5.5|T2** is `no_difference` under R0e (**-0.05 [-0.13, 0.02]**) and `boundary_better` under R1e (**-0.07 [-0.14, -0.01]**), the only judgement change among the nine exploratory cells. `any_judgement_change` is defined on tier A only, so it stays **0**; the B-tier change is reported separately as exploratory and uncorrected, and it is neither evidence for nor against H2.
- **Discordance**: across the 18 A cells (1,800 task pairs) 352 tasks have a non-zero paired difference and 350 have repetitions that disagree within a policy; the largest cells are Doubao|T1 (79 discordant, 73 unstable) and DeepSeek|T2 (27 discordant, 32 unstable). Two cells (GLM-5.4|T3, Kimi|T1) remain all-zero on every task.
- **Effect on the B tier (9 cells, 95%, exploratory)**: unchanged in substance - Claude Sonnet 5.5|T1 +0.310 [0.200, 0.430] and |T3 +0.870 [0.780, 0.950] are `binding_better`, the other seven are `no_difference`. Still exploratory and uncorrected.
- **Artifacts kept**: `formal/analysis_pre_fix.json` (M2/repeat 0) sha256 `f259e9041062b143f1149c93b0fd07656f4e70635da1082c7150afe8d57376d3`; `formal/analysis_a20_repeat0.json` (M0/repeat 0) sha256 `f3f6f4a5eac7d6a407709ec7a4d680fef4e0495b25c9eeb3752d2f6019b7ce0a`; `formal/analysis.json` (M0/averaged) sha256 `bdd11c2b1e3e8e3828fee4f4bb824460d6dd2b0f80ada2ce82b6ce3ba7a5f30c`.
- **Consequence for version control (resolved 2026-12-14)**: the re-exported `score_rows.csv` is 114.4 MB, above GitHub's 100 MB per-file limit, while the previously tracked copy was 39.2 MB (repeat 0 only). The file is now listed in `.gitignore` and removed from tracking in the same commit, following the A-15/D treatment of `formal/responses.jsonl`; `formal/SCORE_ROWS.md` records its sha256 `c034d94091737052d9e453652487d331935f79773cc1919f852dc13d5531645f`, the 518,400 data rows, and the `merge_runs.py` → `formal_score.py` rebuild chain, which was re-run from the tracked shards into a temporary directory and reproduced the CSV byte-for-byte.
- **Verification**: an independent groupby over the new CSV (mean over repeats per task, then mean of paired differences) reproduces every reported cell difference to four decimals and the discordant counts exactly (Haiku|T1 26/100, Haiku|T3 27/100, Kimi|T2 20/100, Doubao|T1 79/100, Doubao|T3 45/100, Sonnet|T3 45/50).

## A-22 (2026-12-14): the six conventions the exploratory plan left to the implementation

- **Scope**: `supplementary_2026/pilot/formal_exploratory.py` (new) and its output `formal/exploratory.json` (new). The frozen plan `drafts/exploratory_plan.md` (commit `6ccf9b6`, annotated tag `exploratory-plan-2026-12-14`, sha256 `ea877e67...340cc0`) is **not** edited; nothing in `formal/analysis.json` changes. The plan fixes what E1-E3 estimate but leaves six choices open; this entry records how each was closed, so the numbers can be read against a known implementation rather than a guess.
- **Timing, stated as it happened**: conventions 1-4 were in the script **before its first execution**, i.e. before any exploratory number existed (convention 2 was additionally known before the plan was written, from the read-only pooled-acceptance check). Convention 5 was **changed after the first execution** - the first version broke exact ties by list order; that run showed one appendix cell changing winner, so the tie-aware argmax set was substituted and the script re-run. Both versions agree on all 18 main cells and disagree only on the appendix count (1 vs 3). Convention 6 was **corrected after the tier-A E3 numbers had been seen**, at the analyst's request and before anything was committed or written up.
- **1. E1 rule pair - chosen per cell, then frozen**: inside each `model x family x mode x policy x condition` cell the maximum and minimum rules are the argmax/argmin of `joint_correct` over that cell's own eight rules on all of that cell's tasks (task means over repeats), and only then is the task-level difference of that one pair bootstrapped. The plan's "全样本" is read as "the cell's own full task set", not as one pair chosen once on the whole dataset - and the two readings are not interchangeable here, because the selected pair differs across cells: among the 24 non-zero correction cells it is `R2e - R0e` in 14, `R3e - R0e` in 6, `R0l - R0e` in 3 and `R1e - R0e` in 1, while the 114 zero-range cells select `R0e - R0e` simply because all eight rules coincide there and argmax/argmin resolve to the first.
- **2. E2 "most lenient"**: the rule with the highest pooled acceptance over all 64,800 scored rows. The script also computes the rule with the highest pooled `joint_correct` and **aborts if the two disagree**, so "most lenient" cannot silently become two different rules. Both are `R3l` (acceptance 0.98673, joint 0.92858), with `R3e` second (0.98664 / 0.92852) - the two rules are near-duplicates on this data, so the acceptance and joint-correct criteria happen to select the same rule and the choice between them does not move any number.
- **3. E3 (a) - each mode keeps its own rule pair**: M0's pair and M2's pair are selected separately, each mode's task-level range is formed separately, and only then are the two ranges subtracted task by task. Forcing one pair across both modes would make (a) identically 0 wherever M2 is degenerate, i.e. it would manufacture the null that E3 is supposed to test.
- **4. Model list**: tier A is `analysis.json` `H2.models` (6 models). `protocol.json` `design.models` still lists Gemini 3.5 Flash-Lite as tier A, but no Gemini job exists (DEV-5 removed it), so the script asserts that the tier-A models present in the CSV equal that six-model list: a returning Gemini would stop the run instead of being silently included or silently dropped.
- **5. "第一名" is a set, not a name**: `top1_changed` compares the argmax **sets** across the eight rules, keeping exact ties as ties. In tier A the 18 main cells never change. The appendix has 3 of 18 changed, and only one is a swap of a unique winner: `T3|M0_plain|boundary|clean`, GLM-5.4 under six rules -> Doubao under `R3e`/`R3l`. The other two are tie-set changes with no winner swap - `T1|M0_plain|binding|clean` widens a four-way tie (gpt-6-luna, GLM-5.4, Kimi K3.1 Pro, DeepSeek-V4.1-Flash) to five by admitting Claude Haiku at `R2e` and above, and `T1|M0_plain|boundary|clean` collapses a three-way tie (Haiku, GLM-5.4, DeepSeek) to Haiku alone. So: 1 appendix change if only unique-winner swaps count, 3 if set changes count. The superseded single-name version reported 1.
- **6. E3 inclusion scope - corrected to the plan's "each model"**: the first implementation ran E3 over tier A only, which contradicts the plan's wording; it now runs over every model, so tier B adds 18 `correction` cells (3 models x 3 families x 2 policies). Tier B is `correction_only`, so it contributes no `clean` row. After the re-run, `E1` and `E2` serialise identically to the tier-A run, all 72 previous E3 rows are unchanged apart from the added `tier` field, and exactly 18 rows are appended - the A-tier numbers in the previous report stand as they were.
- **Tier B result of the addition (18 cells, (a) = M2 range - M0 range, 95%, 50 tasks, exploratory, uncorrected)**: M2's rule range is 0 in all 18 cells, so (a) is exactly -(M0 range). Ten cells are 0.000 [0.000, 0.000] (all six GPT-6.2-Sol cells, Claude Opus 5.5 T1 and T3 in both policies). Eight are negative and **all eight intervals exclude 0**: Sonnet|T1|boundary -1.000 [-1.000, -1.000], Sonnet|T3|boundary -1.000 [-1.000, -1.000], Sonnet|T2|boundary -0.990 [-1.000, -0.970], Sonnet|T2|binding -0.930 [-0.980, -0.860], Sonnet|T1|binding -0.690 [-0.800, -0.570], Sonnet|T3|binding -0.130 [-0.220, -0.050], Opus|T2|binding -0.080 [-0.140, -0.030], Opus|T2|boundary -0.040 [-0.080, -0.010]. Direction is the same as tier A: M2 removes the rule sensitivity that M0's parse failures create.
- **Verification**: three tier-B cells were recomputed independently from `score_rows.csv` and match - Sonnet|T3|binding M0 range 0.130 (`R2e` 1.000 - `R0e` 0.870), (a) -0.130 over 8 non-zero tasks; Opus|T2|binding M0 range 0.080 (0.980 - 0.900), (a) -0.080 over 7; Sol|T1|binding 0.000, no non-zero task.

## A-23 (2026-12-14): added E4, the eight-rule policy-contrast analysis

- **Timing**: 2026-12-14, **post-exploratory**. **Affects analysis**: yes.
- **Content** (advisor's acceptance note, section 5 "Amendment Register 登记"): Added the eight-rule policy-contrast analysis E4.
- **Artifacts**: `ist_expanded/analysis/exploratory_step2/step2/step2.py`, `step2/out.json`, `step2/e4_policy_contrast_by_rule.csv`.
- No new model calls.
- No changes to frozen responses.
- No changes to the confirmatory analysis specification.
- All additional analyses are exploratory.
- Previous analytical outputs are retained.

## A-24 (2026-12-14): added the response-level recovery-and-loss mechanism decomposition

- **Timing**: 2026-12-14, **post-exploratory**. **Affects analysis**: yes.
- **Content** (advisor's acceptance note, section 5 "Amendment Register 登记"): Added the response-level recovery-and-loss mechanism decomposition.
- **Artifacts**: `ist_expanded/analysis/exploratory_step2/step2/step2.py`, `step2/out.json`, `step2/mechanism_vs_R0e.csv`.
- No new model calls.
- No changes to frozen responses.
- No changes to the confirmatory analysis specification.
- All additional analyses are exploratory.
- Previous analytical outputs are retained.

## A-25 (2026-12-14): added the Claude-exclusion and leave-one-endpoint-out analyses

- **Timing**: 2026-12-14, **post-exploratory**. **Affects analysis**: yes.
- **Content** (advisor's acceptance note, section 5 "Amendment Register 登记"): Added the Claude-exclusion and leave-one-endpoint-out analyses.
- **Artifacts**: `ist_expanded/analysis/exploratory_step2/step3/history_10k/step3.py`, `step3/history_10k/out3.json`, `step3/history_10k/paired_rule_vs_R0e.csv`; also covers the mode-gap sensitivity recorded in the same output.
- **Status**: the 10,000-resample version is retained as an audit record; A-27 supersedes it for the intervals reported in the paper.
- No new model calls.
- No changes to frozen responses.
- No changes to the confirmatory analysis specification.
- All additional analyses are exploratory.
- Previous analytical outputs are retained.

## A-26 (2026-12-14): paired rule-difference intervals replace range intervals; within-tier Bonferroni correction

- **Timing**: 2026-12-14, **post-exploratory**. **Affects analysis**: yes.
- **Content** (advisor's acceptance note, section 5 "Amendment Register 登记"): Replaced the range interval with paired rule-difference intervals and applied within-tier Bonferroni correction. The earlier range interval is no longer reported.
- **Detail**: the percentile bootstrap intervals are adjusted within tier (tier A: 126 comparisons; tier B: 63), with no adjustment across tiers; see `ist_expanded/analysis/exploratory_step2/README.md`.
- No new model calls.
- No changes to frozen responses.
- No changes to the confirmatory analysis specification.
- All additional analyses are exploratory.
- Previous analytical outputs are retained.

## A-27 (2026-12-14): added a numerical-stability check of extreme bootstrap quantiles (one million resamples)

- **Timing**: 2026-12-14, **post-exploratory**. **Affects analysis**: yes.
- **Content** (advisor's acceptance note, section 5 "Amendment Register 登记"): Added a numerical-stability check of extreme bootstrap quantiles with one million resamples; these are the values reported in the paper and Appendix E.7.
- **Artifacts**: `ist_expanded/analysis/exploratory_step2/step3/final_1M/step3_e4_1m.py`, `step3/final_1M/e4_paired_1M.json`, `step3/final_1M/e4_paired_1M.csv`.
- No new model calls.
- No changes to frozen responses.
- No changes to the confirmatory analysis specification.
- All additional analyses are exploratory.
- Previous analytical outputs are retained.

## A-28 (2026-12-14): recorded the human audit of Study 3 M0 responses after scoring

- **Timing**: 2026-12-14, **post-exploratory, after scoring completed**. The audit protocol (`audit_sample.py`, `rating_guide.md`) was fixed before scoring; this entry was recorded after scoring. **Affects analysis**: yes.
- **Content**: Human audit of Study 3 M0 responses. One hundred responses were sampled with seed `20261214` in six strata. Two raters score independently and blind. Scoring is done in two passes: first Q1 and Q4 without the reference answer, then Q2 and Q3. Inter-rater kappa is reported and summarised by stratum; overall proportions are converted using stratum-size weights.
- **Status**: the audit protocol (`audit_sample.py`, `rating_guide.md`) was fixed before scoring; this entry was recorded on 2026-12-14 after scoring was completed. It is not a preregistration. No audit result is reported here.
- **Result (2026-12-14)**: the two raters agreed on 100/100 items for each of Q1-Q4 (kappa = 1.0 for all four); stratum-level results are in `supplementary_2026/audit/audit_results.txt`.
- No new model calls.
- No changes to frozen responses.
- No changes to the confirmatory analysis specification.
- All additional analyses are exploratory.
- Previous analytical outputs are retained.

## Register continuation (2026-12-14)

The heading at the top of this file is retained verbatim; entry A-28 is appended after A-27 and extends the register to A-1 ... A-28. The audit protocol (`audit_sample.py`, `rating_guide.md`) was fixed before scoring; A-28 was recorded on 2026-12-14 after scoring was completed. This is not a preregistration.

## A-29 (2026-12-14): advisor-review follow-up checks of the manual audit

- **Timing**: 2026-12-14, **post-exploratory, after the advisor review and after scoring was completed**. This entry records deterministic follow-up checks requested by the advisor. No rating was changed. **Affects analysis**: yes.
- **Content (a)**: `audit_analyze.py` defines the human joint outcome as `Q2 AND Q3` (`H_joint_script`). Two additional definitions were checked: `H_content = Q1 AND Q2 AND Q3`, which agrees with `R3l joint` on 100/100 items, and `H_full = H_content AND Q4`, which agrees with `R3l joint` on 85/100 items; all 15 disagreements are in stratum `A2_rescued_by_repair`.
- **Content (b)**: the 7 responses with `Q1 = unclear` are all in stratum `C3_unchanged_rejected`, and `Q3 = N` for all 7. Their human joint outcome is therefore wrong under every definition considered (`Q2 AND Q3`, `Q1 AND Q2 AND Q3`, and `H_full`).
- **Content (c)**: each of the 15 stratum `A2_rescued_by_repair` responses contains one object, written as a single-quoted Python dictionary. `json.loads` fails for all 15, both on the whole response and on each brace-balanced object; strictly valid JSON is 0/15.
- **Artifacts**: `supplementary_2026/audit/audit_followup_check.py`, `supplementary_2026/audit/audit_followup_output.txt`; full output is in the latter file.
- No new model calls.
- No changes to frozen responses.
- No changes to the confirmatory analysis specification.
- All additional analyses are exploratory.
- Previous analytical outputs are retained.

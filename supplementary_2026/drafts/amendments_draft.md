# Amendments draft (not appended to deviations.md)

Draft only. Nothing here has been written into `deviations.md`.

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

## Pending interface amendments

- Tool declaration is vendor-specific by decision on 2026-12-12: OpenAI follows DEV-4 (no tools, no `tool_choice`); Volcano keeps its recorded form (no declaration, history accepted); Anthropic follows the frozen text (declare fetch tool, `tool_choice {"type": "none"}`).
- No interface has actually rejected a request yet, so **no amendment is recorded**. If a vendor returns an error, the change gets a new entry here with the raw error body and the affected jobs.
- The Anthropic G6 probe is the first place this can trigger: M1/M2 on the official Messages API are unproven.

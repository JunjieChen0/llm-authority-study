# Post-freeze deviations
Frozen protocol: tag prereg-2026-12-12 (commit 6143be7). The frozen files are not modified; deviations are recorded here.
Companion register: `amendments.md` (A-1 ... A-22) records amendments made inside the frozen design - print decisions, interface adaptations, transport changes and analysis fixes. DEV-1 ... DEV-6 are cross-referenced there entry by entry: DEV-1 with A-8/A-10, DEV-2 with A-8/A-12, DEV-3 with A-7, DEV-4 with A-3/A-6, DEV-5 with A-11/A-17/A-22.
## DEV-1 (2026-12-12): Volcano Engine billing
- Frozen rule: "Volcano prices: fill from Ark price page at pilot; budget only, no design change."
- Deviation: Volcano Engine is used under a subscription plan billed against a token allowance; no per-call price is shown. The allowance is sufficient for the planned run.
- Handling: the four Volcano Engine models (GLM-5.4, Kimi K3.1 Pro, DeepSeek-V4.1-Flash, Doubao) are excluded from the USD budget. Token usage is still recorded per response for the truncation and reasoning-token audits.
- Effect: budget only; no change to design, models, prompts, rules or analysis.
- Confirmed on 2026-12-12 (user-reported vendor confirmation) that Coding Plan may be used for API calls in this study.
- Coding Plan routes by model name; there are no endpoint IDs. The frozen-plan item "create one Ark endpoint per model" does not apply, and `endpoint_id` is recorded as `not_applicable`.
- Doubao, Kimi and DeepSeek return `model` as an undated alias, so the returned value cannot reveal a silent server-side version change. Every response still records the returned model as specified; this limitation is stated in the paper's limitations section.
## DEV-2 (2026-12-12, conditional): Volcano Engine batch interface
- Frozen rule: D5 assumes Ark batch.
- Deviation, if the subscription does not support the Ark batch interface: ordinary calls with rate limiting are used instead.
- Handling: responses are saved and frozen exactly as for batch calls; the transport used is recorded per response. Whether this applies is confirmed in the pilot and noted here.
- Effect: transport only; no change to requests, responses, rules or analysis.
## DEV-3 (2026-12-12): M2 sends the schema without uniqueItems
- Reason: OpenAI strict json_schema rejects `uniqueItems` (G6-OAI-4; the raw 400 response is in `g6_report_openai.json`).
- Handling: M2 sends the T1 schema with `uniqueItems` removed to every vendor, so the M2 cells stay comparable. `schemas/T1.json` itself is not modified; R*e validation and scoring still require `evidence_ids` to contain no duplicates.
- Effect: the server-side constraint in M2 is one keyword weaker than the frozen schema; duplicate IDs are blocked by the offline validator instead.
## DEV-4 (2026-12-12): OpenAI request parameters
- `max_tokens` becomes `max_completion_tokens`; the value is unchanged (G6-OAI-1).
- Thinking: per the frozen rule (disable where possible, try low to high), gpt-6-luna uses `none`; gpt-6.2-sol supports only `low` and above, so it uses `low` (G6-OAI-2). Reasoning tokens are recorded for every response.
- No `tools` parameter is declared, matching the original experiment.py; the message history still carries one tool call and one tool result, so the G6-OAI-3 conflict does not arise.
## DEV-5 (2026-12-12): Gemini 3.5 Flash-Lite removed under the frozen rule
- Trigger: the frozen `unresolved_at_freeze` Gemini-removal rule (remaining credit cannot cover 1.2x the pilot-recomputed full-run cost). Google AI Studio cannot enable paid billing (error code OR_BACR2_59), the batch interface returns FAILED_PRECONDITION (G6-GEM-4), and available paid credit is 0.
- Recorded: before the pilot; no formal result exists.
- Consequence: H2 becomes 6 tier-A models x 3 task families = 18 cells with a 99.722% Bonferroni interval, per the frozen contingency. Tier B is unchanged.
- The existing Gemini G6 probe results are retained as a record and enter no analysis.
- Third-party resale channels were not used: they would change the frozen official-channel requirement, offer no batch, and their upstream cannot be verified.
## DEV-6 (2026-12-12): T2 review rules revised and re-reviewed
- Trigger: round-1 dual review yielded three-class Cohen's kappa = 0.582264 < 0.60 on 200 items. Per D3, kappa below 0.60 means the codebook is revised rather than agreement being manufactured by discussion.
- Revision: B now requires two concrete numeric values and the reading behind each; the "when unsure choose B" clause is removed; C is split into C1/C2/C3; the decision order is fixed as C -> B -> A. The revision is principle-level only, not tailored to individual items, and the reviser did not inspect the per-item disagreements.
- Round 2: the same 200 items, freshly shuffled and re-numbered, both reviewers re-review from scratch under v2 without seeing their round-1 labels.
- Round 1 files and its report are archived in `g4/round1/` and enter no main analysis. The main analysis uses round 2 only; if round-2 kappa is still below 0.60, a third reviewer is introduced and recorded as a further deviation.

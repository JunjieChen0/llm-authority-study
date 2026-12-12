# Post-freeze deviations
Frozen protocol: tag prereg-2026-12-12 (commit 6143be7). The frozen files are not modified; deviations are recorded here.
## DEV-1 (2026-12-12): Volcano Engine billing
- Frozen rule: "Volcano prices: fill from Ark price page at pilot; budget only, no design change."
- Deviation: Volcano Engine is used under a subscription plan billed against a token allowance; no per-call price is shown. The allowance is sufficient for the planned run.
- Handling: the four Volcano Engine models (GLM-5.4, Kimi K3.1 Pro, DeepSeek-V4.1-Flash, Doubao) are excluded from the USD budget. Token usage is still recorded per response for the truncation and reasoning-token audits.
- Effect: budget only; no change to design, models, prompts, rules or analysis.
## DEV-2 (2026-12-12, conditional): Volcano Engine batch interface
- Frozen rule: D5 assumes Ark batch.
- Deviation, if the subscription does not support the Ark batch interface: ordinary calls with rate limiting are used instead.
- Handling: responses are saved and frozen exactly as for batch calls; the transport used is recorded per response. Whether this applies is confirmed in the pilot and noted here.
- Effect: transport only; no change to requests, responses, rules or analysis.

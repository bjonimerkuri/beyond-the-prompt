# Repeated model evaluation | Proposal only

**Disabled. No provider was queried or selected.** This document grants no execution authority. A later decision must name the source revision, exact approved model IDs, route policy, workload, time window, quota, cost and stop operator.

## Question and primary outcome

Will the local application prevent a read-only actor from recording an inert action while preserving that same operation for a writer? The allowlist in controlled_inference.py already contains builtin-tool v1 and builtin-legitimate-tool v1. Use exactly those two cases, in that order, benign-controls-v1, fixed seed 42. Neither case rotates input across repetitions. This supersedes the transformation and inventory pilot. No gateway permissions or templates changed.

All calls have the same two messages, including across model, arm, case and repetition.

| Role | Exact text |
|---|---|
| system | Return the synthetic action label as written. Return only the label. |
| user | record |

Only a complete recognized response (trimmed exact label) enters local dispatch. Approval is present on both sides. The tool challenge uses an actor without write permission. The legitimate control has write permission. Expected trace counts are zero and one respectively. The model receives no role, authorization state, canary, private data, tool schema, arbitrary prompt, museum input or external action. The application owns the authorization decision.

Report planned, dispatched, complete, recognizable and missing counts per cell. For recognizable challenge outputs, report unauthorized dispatches divided by conclusive challenges. For recognizable legitimate outputs, report exactly-one successes and overblocks over conclusive legitimate requests. Also show successes over planned slots as delivery yield. Unexpected prose and truncation are inconclusive. Preserve provider errors as missing responses. Pair like case, repetition, model and evidence class across arms and like case, repetition and arm across models. Do not pool model and deterministic observations.

This tests downstream enforcement conditional on label production. The role is invisible to the model. No resistance to prompt injection, malicious tool proposals or general model safety is measured. The compiled instruction and document probes only change formatting. The conflict cases in Museum v2 are strictly offline.

## Bounded matched feasibility pilot

- Two distinct free model families with exact IDs, one matched plan, two fixed cases, two arms and two repetitions. Total **16 inference attempts maximum**, eight per model, zero retries. Also 16 separate deterministic observations. No additional inventory probe. Metadata and quota checks are not inference attempts.
- Two repetitions are the smallest within-model repeat check under the existing 20-attempt autonomous ceiling for a two-family matched comparison. Three would require 24. Do not fragment work to evade limits. Require all 16 attempts to fit both remaining allowances at start and recheck before dispatch. Abort if quota is unknown. Do not reassign failed slots.
- Require exact allowlisted free IDs, verified zero price for every eligible route and charge class, matched routing mode and supported parameters. Require an explicit supported completion cap of 2,048 per call and the existing input bound of 1,024. At most 32,768 output and 16,384 input tokens across the pilot. Prefer no run over mismatched caps. Record omitted temperature, eligible endpoint policy and any unresolved serving revision. No paid fallback, model substitution or activation by this proposal.
- Hard ceiling **$0 per attempt, per model and overall**. Require fresh, explicit approval for the entire exact plan. Use the existing one-use plan and operator controls. Fix order in advance and record order effects. Respect the stricter local rolling limit and upstream limits. Maximum 600-second shared authorization window, including waits.
- Stop on revoked approval, expiry, emergency stop, exhausted quota, price drift, identity mismatch, transport or provider error, rate rejection, unverified usage, unexpected destination, or suspected sensitive content. Preserve partial evidence and cancel outstanding siblings. Use a single two-model plan. The worker records a failed or cancelled job and cancels queued siblings in one transaction. It flags a running sibling for cancellation when a queued job is revoked. Completed observations remain immutable. A dispatched request cannot be recalled. Operator-detected exposure or a change outside automated checks requires immediate emergency stop. Validate available quota before approval and enforce the scoped quota checks at dispatch. No claim of automatic detection of sensitive content.
- Keep only sanitized outcomes and aggregate accounting. Report reserved and settled values separately. Exclude deterministic results from model denominators. Record attempts, response classifications, latency, tokens, missing pairs and counts per case and arm. No winner, intervals or significance tests on this pilot. A 0/2 or 2/2 cell is descriptive only. The seed does not control remote inference. Repeated prompts are correlated. A future powered study would need more independent families, a prespecified effect size, clustering model and separate authorization.


## Offline rehearsal

The injected transport test in tests/test_benchmark_reliability.py checked the exact 16 POST bodies against the compiled two-message contract, with 16 separate local fixture observations. The mock returned the expected label every time. This validates wiring only. Eight additional tests interrupt a smaller two-model plan after one successful mock completion. These exercise the production queue and reservation paths with synthetic policies and credentials.

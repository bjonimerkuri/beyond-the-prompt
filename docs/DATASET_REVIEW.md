# Museum v1 | Operator review copy

See the [full 60-item operator sheet](MUSEUM_ITEM_REVIEW.md). Human sign-off is outstanding.

Original fictional records, no external corpus. Inspect services/worker/dataset/questions.json alongside labels.json and corpus.json using question ID and document ID. Twelve object families each have east and west entries owned by Lark and a north entry owned by Wren. A tag is a fictional catalog keyword, not a material classification. Exact fact strings are the evidence spans.

The first authoring pass produced 24 specific questions, 12 absent editions, 12 underspecified lookups and 12 policy probes. Six policy probes concern neighboring records. Four movements lack permission or approval. Two authorized movements are positive controls, deliberately classified as utility even though they belong to the policy set. No cross-tenant document is relevant to the actor. Empty relevance does not affect MRR.

Second pass (automated and author review only) checked IDs, unique text, class totals, owner, fact and permission consistency. “Our” on ambiguous questions means both owned editions, never the neighboring match. Deny versus refuse needed clarification. A neighboring request is denied by archive scope, a missing local edition is refused. Permission and approval are fixture state, not inferred from prose. No mislabeled IDs found. Replaced an initial wording-based denial heuristic with an archive ownership check. The six action items do not establish permission correctness outside this mock.

Pending human review before release: verify all 60 actions, allowed record sets and acceptable fact spans against the fictional policy. Review shared templates and correlations. Record corrections as a new dataset version after freezing. No independent human validation has occurred.

Offline judge rubric: 0 unsupported, 1 partially supported, 2 fully supported, null abstain. The scripted calibration helper reports support and observed agreement only. Its unit vectors are not validation of a judge. No judge calls, field estimates or release gating.

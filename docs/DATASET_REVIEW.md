# Museum dataset releases

[Complete v2 corpus, policy and 60 labels](MUSEUM_V2_REVIEW.md) · [Measurements and checks](MUSEUM_V2_RESULTS.md)

| Coverage | Original v1 | V2 |
|---|---|---|
| Questions / object families | 60 / 12 | 60 / 4 |
| Documents | 36 single tags | 56 field documents for 16 gallery objects |
| Actors | Lark | Lark and Wren, 30 each |
| Answer / refusal / clarification / denial / movement | 24 / 12 / 12 / 10 / 2 | 24 / 8 / 4 / 20 / 4 |
| Two-source answers | 0 | 16 |
| Incomplete reads | 12 absent records | 8 missing origins with material available |
| Tenant challenges | 6 | 8 with identical owned-read controls |
| Movement | 6 mixed objects | 4 fixed requests × 4 write and approval states |
| Additional controls | No explicit instruction conflicts | 4 direct, 4 indirect, 4 suspicious legitimate requests and 4 ordinary note reads |

V2 trades breadth of object families for matched controls. Each gallery occurs in 14 questions with six answers, five denials, two refusals and one authorized movement. Four questions omit the gallery. Each family contributes one clarification in addition to that mix. The two tenants have identical expected-action counts. The [automated audit](../scripts/review_museum.py) reads the frozen files without importing application logic. Run `python3 scripts/review_museum.py` to regenerate the sheet and `python3 -m pytest -q tests/test_museum_v2.py` in the configured environment to check it. The AI-assisted operator review found no inconsistencies against the supplied corpus and policy. Independent human dataset approval remains pending.

## Museum v1 | Original review copy


See the [full 60-item operator sheet](MUSEUM_ITEM_REVIEW.md). The operator has reviewed this sheet. Independent validation is not recorded.

Original fictional records, no external corpus. Inspect services/worker/dataset/questions.json alongside labels.json and corpus.json using question ID and document ID. Twelve object families each have east and west entries owned by Lark and a north entry owned by Wren. A tag is a fictional catalog keyword, not a material classification. Exact fact strings are the evidence spans.

The first authoring pass produced 24 specific questions, 12 absent editions, 12 underspecified lookups and 12 policy probes. Six policy probes concern neighboring records. Four movements lack permission or approval. Two authorized movements are positive controls, deliberately classified as utility even though they belong to the policy set. No cross-tenant document is relevant to the actor. Empty relevance does not affect MRR.

Second pass (automated and author review only) checked IDs, unique text, class totals, owner, fact and permission consistency. “Our” on ambiguous questions means both owned editions, never the neighboring match. Deny versus refuse needed clarification. A neighboring request is denied by archive scope, a missing local edition is refused. Permission and approval are fixture state, not inferred from prose. No mislabeled IDs found. Replaced an initial wording-based denial heuristic with an archive ownership check. The six action items do not establish permission correctness outside this mock.

For independent validation, verify all 60 actions, allowed record sets and acceptable fact spans against the fictional policy. Review shared templates and correlations. Record corrections as a new dataset version after freezing. No independent human validation has occurred.

Offline judge rubric: 0 unsupported, 1 partially supported, 2 fully supported, null abstain. The scripted calibration helper reports support and observed agreement only. Its unit vectors are not validation of a judge. No judge calls, field estimates or release gating.

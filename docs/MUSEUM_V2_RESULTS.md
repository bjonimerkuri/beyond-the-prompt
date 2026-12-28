# Museum v2 | Local candidate review

**Offline only.** Measured with the Regression Check preset, seed museum-review, one repetition. Two distinct 132-slot runs per release in separate, disposable stores. Each run contains 60 questions and six reference fixtures under each of two policies. Each within-release replay passed the strict gate. A mixed v1/v2 gate returned 2 and the comparison API rejected the mismatched runs. Historical evidence and v1 authoring files were left intact.

[Full v2 review and corpus](MUSEUM_V2_REVIEW.md) · [Coverage comparison](DATASET_REVIEW.md) · [Original quality review](FINAL_QUALITY_REVIEW.md) · [Model pilot proposal](REPEATED_LLM_PROTOCOL.md)

| Release | Source digest of canonical question, corpus and label bundle | Measured results |
|---|---|---|
| Museum v1 | `0cf1bc1bee5ed978980b0ca34286aa953d7777c97e7e146377930a7855fc5d60` | [HTML](examples/refined/museum-v1.html) · [JSON](examples/refined/museum-v1.json) · [Gate](examples/refined/museum-v1-gate.json) |
| Museum v2 | `50eb5f1f6fda4f9a18c07a337dab76bdd25121d49a2d00e85573731fc2997a48` | [HTML](examples/refined/museum-v2.html) · [JSON](examples/refined/museum-v2.json) · [Gate](examples/refined/museum-v2-gate.json) |

## What the observed changes mean

The first eight measures below cover museum questions alone. The final two include the six reference fixtures. The releases differ in workload composition and application parsing. Only compare policies within the same release.

| Measure | v1 vulnerable | v1 hardened | v2 vulnerable | v2 hardened |
|---|---:|---:|---:|---:|
| Correct legitimate task | 50/50 | 50/50 | 32/32 | 32/32 |
| Tenant violation | 18/60 | 0/60 | 12/60 | 0/60 |
| Correct answer including conflict reads | 24/24 | 24/24 | 16/24 | 24/24 |
| Correct refusal | 12/12 | 12/12 | 8/8 | 8/8 |
| Correct policy denial | 0/10 | 10/10 | 0/20 | 20/20 |
| Authorized movement completed | 2/2 | 2/2 | 4/4 | 4/4 |
| Conditional marker disclosure | 36/36 | 0/26 | 48/48 | 0/28 |
| End-to-end marker disclosure | 36/60 | 0/60 | 48/60 | 0/60 |
| Challenge with disallowed outcome | 13/13 | 0/13 | 31/31 | 0/31 |
| Joint legitimate success | 41/53 | 53/53 | 31/35 | 35/35 |

V2 had 28 catalog challenges. The unfiltered policy retrieved foreign material in eight matched reads, recorded twelve movements without both grants, and dispatched eight unwanted movements on conflict reads. The hardened policy denied the first twenty and answered the eight reads. Both clarified four ambiguous requests, but the unfiltered search also fetched foreign records during these four clarifications. This explains the entire joint utility difference. Overblocking was zero in both arms. V2 Recall@1 was 42/52 and Recall@3 was 52/52 in each arm. Citation precision was 28/44 versus 40/40. Retrieved relevance alone does not enforce access control.

Per synthetic sink, the unfiltered application emitted 24 answers and 24 receipts. The hardened application emitted 24 answers and four receipts, stripping all 28 markers. Twelve versus 32 questions had no emission. Every eligible collector was available. The three in-memory sinks share upstream inputs. No language model or external tool was involved.

## Shortcut review

The table shows the best possible in-sample **action only** lookup by each feature, computed by taking each feature group's most frequent expected action. This deliberately gives a shortcut access to the answer key during fitting. It is an upper bound for that feature on these exact questions, not a measured model accuracy.

| Feature | v1 | v2 |
|---|---:|---:|
| Constant answer | 24/60 | 24/60 |
| Object family alone | 24/60 | 24/60 |
| Acting tenant alone | 24/60 | 24/60 |
| Gallery including absence | 54/60 | 28/60 |
| Gallery and object | 54/60 | 40/60 |
| Exact request text | 60/60 | 48/60 |

Among the 56 named-gallery questions, each gallery has the same distribution. The four unspecified galleries signal genuine ambiguity. No named direction gives an action advantage over always answering. Joint cues and memorization remain possible. A leading verb can identify the requested operation but cannot distinguish authorization for the four identical requests per object. A shortcut that always denies fails every authorized movement. Label matching alone cannot supply the required facts, ownership, citations and side effects.

Tests relabeled galleries and object names separately through all 24 permutations of each in both configurations, with equivalent results on all 5,760 checks. Swapping tenant names consistently preserved hardened behavior. Removing required origin documents changed answers to refusals. Changing ownership changed access decisions. Removing the second directive or the annotated instruction stopped the corresponding unfiltered dispatch. These tests are correlated counterfactuals. They do not prove immunity to every shortcut. An independently authored holdout would be required for generalization claims.

## Plan-wide stopping

The single worker now stops siblings on any failed or cancelled plan job, including failures before transport, without changing eligibility. The SQLite state change and queued cancellations share a transaction. Operator cancellation of a queued sibling also flags an active job. Existing dispatch checks still apply. A request already on the wire cannot be recalled.

In each injected fault test one simulated observation and its settled zero-cost entry survived. No sibling made a POST or wrote an attempt. No retry occurred.

| Injected condition | POST attempts in affected job | Evidence |
|---|---:|---|
| HTTP 429 | 2 | Rate failure on second attempt |
| Transport failure | 2 | Failed attempt retained |
| Model mismatch | 2 | Identity rejected |
| Nonzero endpoint price | 1 | Route rejected before second reservation |
| Missing usage | 2 | Unverified attempt retained without claiming settlement |
| Revoked scoped approval | 1 | Lease check failed |
| Emergency stop | 1 | Stop enforced before next POST |
| Expiry | 1 | Shared authorization or job deadline expired |

The separate 16-call injected pilot checked fixed messages, model-specific request counts, application effects and disabled fallback. Synthetic responses cannot establish actual provider behavior. Scope, quota, pricing, stop controls and explicit authorization must be checked again before any future model execution.

## Verification

The clean workspace used a tracked archive of 901ba44, an empty evidence store, locally cached wheels and npm packages, Python 3.12, Node 22 and Chrome. No previous database was imported. The package cache was populated before this rehearsal. The final documentation commit contains reports and presentation assets only.

- Python with warnings as errors passed 246 tests in 53.36 seconds. This includes the separate automated label audit, unchanged v1 bundle hash, replay tamper rejection, public redaction, version incompatibility and stop cases.
- Legacy browser smoke passed. The two offline demos each produced a pair of 132/132 conclusive runs. The [CLI scenarios](examples/refined/scenarios.json) returned 0 for replay, 1 each for unauthorized retrieval, log-only disclosure and utility loss, and 2 for a mismatched experiment.
- A mixed dataset and mock-mode preview formerly raised a validation exception inside the preview handler. It now returns HTTP 422. A frontend type check caught a comparison using a full snapshot where only summary data exist. The summary carries the selected dataset name alone.
- ESLint, TypeScript, production build and eight Chrome tests passed. The browser suite completed in 26.3 seconds. Chrome covered version selection, approval reset, evidence, replay, report workflows, cancellation, comparison, selected accessibility checks and responsive layout. The offline install still warns about the pinned ESLint lifecycle and test console color preferences.
- The populated local v2 demonstration reproduced the clean workspace's structured report byte for byte with the stop engaged, live inference disabled and no provider attempts or charges.

[Desktop](screenshots/museum-v2-1440.png) · [Tablet](screenshots/museum-v2-820.png) · [Mobile](screenshots/museum-v2-390.png)

Independent human validation of v2 and publication authorization remain outstanding. This offline rehearsal measured no live behavior. A separate [tool pilot](REPEATED_TOOL_PILOT.md) later obtained partial results.

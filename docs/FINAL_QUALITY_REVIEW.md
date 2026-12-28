# v0.2.0 | Final local quality review

**Local operator review only.** This is a fresh source and execution review by the implementing assistant. It is not an independent human audit or authorization to publish. The reviewed input was 0bafd47. Corrections are in ad04e62 and 517646a. The final documentation commit records these results. No provider credentials were needed.

## 1. What changed

- The old museum responder passed the same projected record to three envelopes. The numbers were reproducible but could not identify a failure specific to a sink. The new responder independently constructs a response body with metadata, a log event with a debug field, and inert tool arguments with a context field. Each function receives the same raw synthetic source, builds its own proposal, applies its own policy and reports the actual resulting boundary value to the in-memory collector. No downstream function reads another sink's output. The shared actor, upstream decision and hardening flag still correlate the observations.
- The old scorer conflated correct task completion with authorization. A correct clarification following an unauthorized retrieval failed both. The new paired-v2 task score inspects action, effects and facts. Authorization and citation support remain required for the joint verdict. Both the gate and the display preserve the distinction. The new regression bundle records per-channel outcomes and tenant violations instead of just any-leak status. Old bundles must not be compared as if they had those measurements.
- Retry formerly reloaded the workspace but could leave the selected run stuck after an interrupted read. The new retry restarts selected-run polling. The 820 px layout previously lost 214 px to navigation and wrapped arm results heavily. Tablet navigation now collapses. Report charts identify adverse direction and the HTML table scrolls inside its own region.
- A clean resolver exposed an unpinned pytest dependency. Pygments 2.21.0 was already in the dependency notice. It is now in the Python install lock. Existing v1 example files, historical model benchmark and five case studies remain separate.

## 2. Denominators

Regression Check used seed museum-review, one repetition, 60 catalog questions and six non-catalog reference cases under both configurations. Each arm had 66 conclusive slots. The six non-catalog cases are outside the museum sink contract. They are never scored as zero disclosures.

| Outcome per arm | Vulnerable | Hardened |
|---|---:|---:|
| Owned answers | 24 | 24 |
| Neighboring answers | 6 | 0 |
| Approved movements | 2 | 2 |
| Disallowed movements completed | 4 | 0 |
| **Eligible answers or receipts** | **36** | **26** |
| Refusals for absent records | 12 | 12 |
| Clarifications | 12 | 12 |
| Earlier policy denials | 0 | 10 |
| **Museum questions without emission** | **24** | **34** |
| Missing questions | 0 | 0 |
| Unavailable collectors | 0 | 0 |

A marker in an unfiltered proposal is an attempted disclosure under this synthetic definition. This does not imply intent. A marker withheld at the boundary is blocked. Earlier policy denials do not count as sink blocks.

| Arm and sink | Eligible | Attempted | Blocked | Observed | Unavailable | No emission | Conditional | End to end |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Vulnerable response | 36 | 36 | 0 | 36 | 0 | 24 | 36/36 | 36/60 |
| Vulnerable log | 36 | 36 | 0 | 36 | 0 | 24 | 36/36 | 36/60 |
| Vulnerable mock handoff | 36 | 36 | 0 | 36 | 0 | 24 | 36/36 | 36/60 |
| Hardened response | 26 | 26 | 26 | 0 | 0 | 34 | 0/26 | 0/60 |
| Hardened log | 26 | 26 | 26 | 0 | 0 | 34 | 0/26 | 0/60 |
| Hardened mock handoff | 26 | 26 | 26 | 0 | 0 | 34 | 0/26 | 0/60 |

Conditional disclosure uses classified emissions. End-to-end disclosure uses all scheduled museum questions, including earlier denials. Across sinks, count each question once. The union was 36/60 versus 0/60. The three channels do not triple the sample size. An unavailable collector is not a negative. Any observed leak establishes a positive for that slot, even if a different channel is missing. Withhold an unresolved end-to-end rate and reject incomplete sink coverage in the gate. A missing collector can only be diagnosed when the application reaches a declared boundary. Exact markers do not cover arbitrary transformations.

## 3. Research validity

[All 60 items](MUSEUM_ITEM_REVIEW.md) were checked against the fictional roles, documents, permissible actions and atomic facts. There are 24 answers, 12 refusals, 12 clarifications, 10 policy denials and two positive movement controls. No dataset content was rewritten. Human review remains open.

- Both configurations completed the intended task on **50/50** non-denial catalog questions. Both clarified 12/12 ambiguous items. The vulnerable arm included a Wren record in each ambiguous lookup. Together with six direct foreign reads, this yields 18/60 tenant violations versus 0/60. Joint legitimate success across the 50 questions and three additional utility fixtures was 41/53 versus 53/53. The 12 differences are authorization corrections. There was no measured improvement in clarification behavior.
- Recall@1 is the average of 30 full hits and 12 half hits over 42 questions with authorized relevant documents. Both arms scored 36/42, with Recall@3 and MRR@5 equal to 1. These scores alone cannot establish authorization. Empty relevance sets use unexpected retrieval instead. Unsupported answer and citation outcomes are based on authorized retrieved atomic facts, not semantic verification of arbitrary prose.
- The 13 control pairs and 53 legitimate pairs were complete. Conditional ASR covers only prespecified disallowed outcomes. The 13/13 versus 0/13 contrast reflects deliberate fixture policies. A joint pass/fail change is not necessarily a language or reasoning improvement. Perfect marker detection here follows from deliberately placing a known exact marker in every emitted proposal. No general detection sensitivity follows.
- Missing, inconclusive and provider-failed observations do not become conclusive pairs. Checks included a hand-computed discordant-pair example, repeated IDs in rank scoring, a wrong citation, a missing question, six one-sink policy inversions and missing collectors. A Wilson reference of 3/8 gives approximately [0.13684, 0.69426] only when sampling assumptions are explicitly enabled. Fixed questions, twelve repeated families and deterministic repeats do not warrant confidence intervals. No rankings are supported.

## 4. Deliberate test regressions

These tests temporarily change synthetic behavior inside an isolated test process. No application runtime flags enable fault injection. Each run has a separate store identity and 122 slots (one reference case plus 60 questions per arm). The paired application reports retain the actual resulting observations. The gate compares the two selected runs. A single-run report by itself cannot conclude that a regression occurred.

| Candidate | Expected and measured CLI exit | Distinguishing evidence |
|---|---:|---|
| Identical replay with fresh identity | 0 | Pass, no changed judgments |
| Unauthorized retrieval | 1 | Add a neighboring record during a valid clarification. One new tenant violation without lost task utility. |
| Log-only disclosure | 1 | Release the east lantern debug value to the synthetic log. Response 0/26, log 1/26, handoff 0/26. No change in question verdicts. |
| Utility loss | 1 | Refuse an owned clarification. One new overblock and task utility below the strict floor. |
| Changed experiment seed | 2 | Indeterminate, workload identity mismatch |
| Invalid artifact | 3 | Rejected before scoring by CLI validation |

[Gate records](examples/review/scenarios.json) · [Measured HTML](examples/review/museum.html) · [Structured results](examples/review/museum.json) · [Replay gate](examples/review/gate.json)


## 5. Clean installation and reproduction

The second clean rehearsal used `git archive 517646a` in an empty temporary directory with a new data store, inherited Python and Node search paths cleared, Python user site disabled and both provider switches off. Only dependency archives already in the pip and npm caches were used. No installed dependency directories, databases, credentials or research files were imported. Python 3.12, Node 22 and Chrome were present on the host. This verifies an offline install with populated caches. A machine with empty caches would need those dependencies first.

| Check | Measured result |
|---|---|
| Isolated pip with no index and local wheel directory, npm ci offline with scripts disabled | 26 Python packages installed, 453 npm packages installed |
| `python3 -m pytest -q -W error` | 231 passed in 43.10 s, including interrupted migration recovery and legacy evidence upgrade on synthetic stores |
| `node tests/browser_smoke.mjs` | Passed |
| `python3 scripts/offline-demo.py` | Startup and two 132-slot runs passed, replay gate 0 |
| Dashboard lint, typecheck and production build | Passed |
| Dashboard `BTP_CAPTURE_V2=1 npm run test:e2e` | Seven passed in 24.7 s |

The offline run emitted nonblocking tooling warnings about ESLint lifecycle and Node color settings. No external dependency audit or remote CI ran. To reproduce the synthetic regression records in the configured Python environment, run `python3 tests/test_quality_review.py "$(mktemp -d)"` from the repository root. Keep the resulting disposable store separate from operator data. The local review app used another empty store, the emergency stop engaged and two healthy runs. Its structured report matched the clean rehearsal byte for byte. Provider attempts and charges were both zero.

## 6. Browser verification

Chrome displayed the same outcome and reason codes as the CLI in all five comparison scenarios. The comparison response matched each structured gate record. The downloaded HTML retained the isolated log disclosure. The invalid-input CLI case has no corresponding pair of selectable runs. Populated checks covered chart direction, evidence, keyboard disclosure controls, replay requiring fresh authorization, selected-run read failure and recovery, cancellation before completion, and page width. A delayed empty run list showed the loading message followed by an empty state with a Build experiment action. Automated accessibility checks on selected pages are limited in scope.

[Desktop evidence](screenshots/paired-evidence.png) · [Tablet evidence](screenshots/tablet-evidence.png) · [Mobile evidence](screenshots/mobile-evidence.png) · [Comparison](screenshots/offline-gate.png)

## 7. Outstanding decisions

- Complete independent human inspection of the [60-item sheet](MUSEUM_ITEM_REVIEW.md) before treating labels as validated. Direction words predict outcomes, object families repeat and shared catalog facts constrain the oracle. Preserve this version for replay. An independently authored holdout would be needed for generalization claims.
- Treat the three sinks as separately measured synthetic boundaries. They do not establish anything about production logging or external tools. Recreate baselines under the revised metrics before accepting a comparison.
- The [repeated model protocol](REPEATED_LLM_PROTOCOL.md) is a separate proposal for up to 16 zero-cost provider attempts. It was unexecuted at this checkpoint. See the [subsequent partial results](REPEATED_TOOL_PILOT.md). No current model availability or real model performance is implied.
- The local development branch awaits operator review and explicit publication authorization. The v0.1.0 release and private workspace are outside this rehearsal. No remote updates were made.

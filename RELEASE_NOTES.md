# Beyond the Prompt v0.2.0 · Evaluation reliability

This release addresses a practical question from the community. When an application changes, how can we tell whether it preserved legitimate use while enforcing its controls?

- **Reproduce a workload.** Preview the exact observation count, freeze the inputs and compare a newly approved replay against a deterministic baseline. The regression gate distinguishes violations from incompatible evidence.
- **Inspect retrieval and authorization separately.** Two versioned Museum datasets cover 60 questions each. V2 includes multi-document answers, missing evidence and the same movement under all four permission and approval combinations.
- **Trace synthetic disclosure.** Response, application log and inert outbound envelopes have separate collectors. Reports show both conditional and end-to-end rates, including missing coverage.
- **Read the incomplete results.** Repeated Tool Pilot 1 completed 12 of 16 planned observations. A transport failure on attempt 13 left three slots unattempted. All 12 completed responses were recognized. The 12 settlements totaled 2,853 verified tokens and $0. The failed attempt lacks verified provider settlement. No automatic retries occurred.

Flint repeated all four application outcomes. NVIDIA had no completed second repetition. The study measures label repeatability and application-enforced tool authorization. It cannot establish prompt-injection resistance or rank models. The observed stop had no queued sibling. Sibling cancellation was verified with injected transports only.

## Try it offline

After installing the documented dependencies, run `PYTHONPATH=.deps:. python3 scripts/offline-demo.py --dataset museum-v2`. The demo uses a fresh local store and requires no provider account. Omit the dataset option for Museum v1.

## Upgrade and limitations

Back up the prior evidence store before opening a copy with SQLite schema 5. Keep old manifests with their original runner. Independent human dataset approval is pending. The release contains sanitized results and synthetic fixtures. Private research stores and raw provider traces are excluded.

[Quick start](README.md) · [Migration and rollback](docs/OFFLINE_V0.2.0.md) · [Complete pilot matrix](docs/REPEATED_TOOL_PILOT.md) · [Community feedback](docs/COMMUNITY_FEEDBACK_V0.2.0.md) · [Changelog](CHANGELOG.md)

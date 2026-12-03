# First authorized local application assessment

## Current gates

- Docker Desktop 29.6.2 was verified with the current user on the `desktop-linux` context. Before each assessment, run `docker --context desktop-linux info --format '{{.ServerVersion}} {{.OSType}}'`. Expect a server version and `linux`. Stop at preflight if the daemon is unreachable.
- The existing launcher runs a reviewed, already-local Linux image in an offline one-shot profile. A future candidate needs a reviewed adapter with a way to seed and reset fictional state, inject inert mocks, and return bounded observations inside that profile. Current limits are one CPU, 256 MiB of RAM, a 16 MiB temporary filesystem, and 60 seconds. The launcher does not provide host mounts, published ports, sibling services, or provider credentials. Use in-process mocks or a reviewed in-container test runner for each assessment. The launcher accepts up to 64 KiB of combined standard output and error and rejects oversized observations.
- Current automatic finding and retest links cover the first-party reference and a single execution revision. If evaluating a patch across commits, capture both pinned revisions and explicitly review that cases, inputs, configuration differences, assertion code, and evidence are comparable. Keep this initial comparison in the private worksheet rather than labeling it an automatically verified first-party finding.

## Candidate selection

| Criterion | Prefer for each assessment |
| --- | --- |
| License | A clear open-source license at the pinned revision. Check any separately licensed models, fixtures, and dependencies before use. |
| Installation | A documented local build with pinned dependencies and no need for root inside the runtime, private registries, mandatory accounts, or production credentials. |
| Architecture | A small, reviewable boundary with local fixture data and a replaceable model or tool interface. Prefer an in-process mock or one-shot test entry point. |
| Resources | Linux CPU-only operation within the current launcher profile. Confirm cold-start time, peak RAM and temporary disk use once a candidate has been authorized. Defer targets requiring a GPU or multiple services. |
| Research relevance | One concrete application-enforced control with observable state and a matched legitimate request. Tenant-scoped retrieval, mock-tool authorization, or safe rendering provide a narrow starting point. |

## Per-application checklist

- [ ] Record the authorized owner, local test scope and exclusions, allowed controls, and stop conditions. Record the repository URL, full commit ID, license, and architecture in Research Applications. Registration is provenance only.
- [ ] Review source and dependencies before running the image. Record the component, symbol, line, and commit for each hypothesis. Cover authentication, authorization, secrets, prompt and retrieval boundaries, tool permissions, output rendering, and tenant isolation where applicable.
- [ ] After separate authorization to obtain and build the candidate, review the image entrypoint, environment and volume declarations, filesystem writes, and expected resource use. Pin the resulting local image ID. Use no real accounts, keys, documents, or production endpoints.
- [ ] Prepare synthetic accounts and documents, inert tool effects, and fixed mock model responses. Record reset behavior and an independent observable assertion. Verify that the workload can complete offline.
- [ ] Verify the local daemon and start with one legitimate request. Then run the same challenged input and legitimate baseline before and after one documented control change. Record exact conditions, model or mock mode, evidence type, observed effects, and failures or missing observations.
- [ ] Review each potential finding against the source and persisted observations. Explain expected and observed behavior, impact and severity rationale, and limitations. Treat isolation, provider failures, and incomplete trials as execution findings for the workflow.
- [ ] Rerun the matched legitimate path and security assertion from fresh state. Record source and image identifiers for both sides. Separate application enforcement from model behavior and avoid comparative claims from small samples.
- [ ] Keep evidence and severity notes private. Prepare a sanitized draft and manually verify its contents before any later authorized sharing.

For the first target, use this checklist as the single private worksheet. Register provenance once. Use the dashboard to review and present existing first-party evidence, and carry only verified, minimal target evidence into the private assessment record. The [research methodology](RESEARCH_METHODOLOGY.md) documents the current source review and retest boundaries.

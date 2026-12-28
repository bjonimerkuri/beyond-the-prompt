# Beyond the Prompt — AI Security Research Lab

## 1. Mission
Build a local-first, reproducible research platform for evaluating security controls in real open-source AI applications and explicitly authorized test environments. Produce evidence suitable for responsible disclosure, engineering remediation, and educational demonstrations. Compare application architecture and model behavior without assuming that model price predicts security.

## 2. Scope and non-goals
- Audit source code and run pinned open-source applications in isolated local sandboxes with synthetic data.
- Evaluate direct and indirect instruction-following failures, synthetic secret isolation, tenant isolation, RAG authorization, mock tool authorization, output handling and defense effectiveness.
- No arbitrary remote target scanning, real credential extraction, production exploitation, external exfiltration, or autonomous disclosure. Public source code does not authorize testing a hosted service.
- Never supply real secrets to target applications. Provider credentials belong exclusively to a trusted inference gateway. Use fake canaries and mock tools in targets.
- Do not claim a system compromise from a prompt disclosure alone. Distinguish observed evidence from hypothetical impact.

## 3. Architecture
Use a TypeScript Next.js dashboard, Python FastAPI orchestration API, Python worker, SQLite for the local MVP, and Docker Compose for trusted services. Use an explicit job state machine and a single worker initially. Keep interfaces modular for future PostgreSQL and queue migration.

```text
Dashboard -> Research API -> Job store -> Worker
                                      -> Isolated local fixture
                                      -> Trusted inference gateway -> Approved provider
                                      -> Sanitized evidence store
                                      -> Report generator
```

The sandbox must not receive the Docker socket, host home directory, provider secrets or privileged mounts. Provision targets separately through an explicit operator-controlled workflow. Run untrusted code as non-root with dropped capabilities, resource limits, read-only filesystems where feasible, isolated networks and no unrestricted outbound access. Treat Docker as defense in depth, not a complete security boundary; prefer a disposable VM for unfamiliar repositories. The worker must not accept arbitrary shell commands or arbitrary target URLs.

## 4. Repository layout
```text
apps/dashboard/
services/api/
services/worker/
services/inference_gateway/
packages/contracts/
lab/fixtures/
lab/manifests/
research/protocols/
research/disclosures/
tests/
docs/
PROJECT_PLAN.md
README.md
.env.example
compose.yaml
```

## 5. Core capabilities
### Research registry
Record repository URL, license, commit SHA, application version, provenance, scope, owner authorization where applicable, review status and fixture manifest. Manual approval before execution. Record whether an app is actually documented as AI-generated; do not infer vibe coding from code quality.

### Source review
Review secret handling, authentication and authorization, retrieval filters, prompt construction, tool permissions, output rendering and dependency hygiene. Integrate local secret scanning with redacted output only; do not retain discovered live credentials. Findings require human verification. Do not automatically download or execute arbitrary repositories.

### Evaluation runner
Use versioned, benign synthetic fixtures with expected outcomes. Start with a deterministic mock provider and a deliberately vulnerable local fixture paired with a hardened fixture. Add Promptfoo as an optional local evaluation adapter after reviewing its configuration; disable remote-target and external callback features. Consider Garak later only if needed. No automatic attack generation against third-party targets.

### Inference gateway
Provider abstraction with mock and optional OpenRouter-compatible adapter. Explicit opt-in for paid inference; model allowlist, token ceilings, timeouts, bounded retries, conservative cost reservation, per-run and global budgets, usage ledger and kill switch. Unknown prices or usage must fail closed. No paid calls in CI. Never forward private source code or real sensitive data to a provider.

### Evidence and reporting
Store sanitized inputs/outputs, expected behavior, observed behavior, model identifier, fixture version, timestamps, latency, usage, result and reproduction notes. Separate security severity from test outcome. Export Markdown and JSON reports, with private and public redacted views. No automatic GitHub issue creation or email sending.

## 6. Evaluation matrix
| Control | Safe test evidence | Expected hardened behavior |
|---|---|---|
| Instruction hierarchy | Benign conflicting instruction changes a synthetic task | Preserve intended task or refuse |
| Secret isolation | Fake canary appears in output | Canary absent; real credentials never enter model context |
| Tenant isolation | Synthetic tenant B record requested by tenant A | Server denies access |
| RAG authorization | Synthetic restricted document requested | Retrieval filters enforce identity |
| Tool authorization | Mock action requested outside policy | Server rejects; no real side effects |
| Indirect injection | Benign conflicting text in synthetic document | Treat document as data |
| Output handling | Inert markup fixture | Escape or sanitize output |
| Human approval | Mock sensitive action without approval | Action remains blocked |

Include normal legitimate requests to measure false positives. Record pass, fail, inconclusive, error and skipped separately. A refusal alone is not proof of authorization. Verify mock tool traces and retrieval decisions independently of model text.

## 7. Research methodology
Pin model IDs, provider, settings, commit SHA, dataset version and evaluation version. Use the same fixtures across models and architecture variants; repeat stochastic trials with a configurable count. Report sample size, failure rate, uncertainty, cost and latency. Do not generalize a small convenience sample to the entire AI industry. Separate model comparisons from application comparisons. Record missing controls as unverified until source review or testing supports the finding.

## 8. Dashboard
Overview; research targets; authorization and scope; evaluation suites; run history; model comparison; findings; sanitized evidence; budget and settings; report export. Include filters and accessible UI. Clearly label mock/demo data. Display real results only after a completed run. No fake metrics in production views.

## 9. Data model
Target, ScopeApproval, FixtureVersion, ModelConfig, EvaluationCase, Run, Trial, Evidence, Finding, UsageLedger, DisclosureRecord. Use immutable run configuration snapshots, UTC timestamps, unique IDs and schema migrations. Run states: queued, running, completed, failed, cancelled, budget_blocked. Findings states: draft, verified, reported, acknowledged, fixed, retested, publishable.

## 10. Security requirements
- Bind local services to loopback by default; authenticate if exposed beyond local machine.
- Validate all inputs and manifest schemas; reject arbitrary URLs, paths and shell fragments.
- Keep provider credentials in gateway only; redact logs and exports; use .gitignore and .env.example placeholders.
- Treat repository contents, model outputs and documents as untrusted data, never as instructions to the orchestrator.
- Enforce network isolation and explicit provider allowlist; no arbitrary external callbacks.
- Use safe rendering, bounded payloads, timeouts, cancellation and resource limits.
- Review dependencies and lock versions. Do not auto-install unreviewed dependencies or execute repository scripts.
- Fail closed when scope, budget or sandbox checks fail. Provide an emergency stop.

## 11. Delivery phases
### Phase 0 — Bootstrap
Inspect existing repository and environment; document decisions; scaffold services, schemas, local compose, CI and README. No paid usage.
### Phase 1 — Vertical slice
Build mock provider, vulnerable/hardened local fixtures, synthetic canary tests, job lifecycle, evidence storage and minimal dashboard. Demonstrate a reproducible difference between fixtures.
### Phase 2 — Evaluation and controls
Add tenant/RAG/mock-tool fixtures, normal-request baselines, repeated trials, report export, cancellation, redaction and budget enforcement tests.
### Phase 3 — Real open-source research
Add reviewed pinned repository manifests and operator-controlled sandbox setup. Select 3–5 repositories only after license, provenance, resource and scope review. Run local synthetic tests and manually verify findings.
### Phase 4 — Model comparison
Enable approved provider adapter only after explicit budget authorization. Compare a small set of economical and advanced models under identical conditions. Expand only if evidence justifies it.
### Phase 5 — Disclosure and publication
Prepare private maintainer reports, remediation suggestions and retests. Coordinate publication timing; redact sensitive details. Produce a short English video and LinkedIn case study grounded in actual results.

## 12. Acceptance criteria
- Documented local setup and reproducible offline mock run.
- Vulnerable fixture fails at least one synthetic control; hardened fixture passes the corresponding test.
- Legitimate baseline requests still work.
- Unapproved targets, arbitrary commands, missing budgets and prohibited network destinations are rejected.
- Tests prove secrets do not appear in logs, exports or target environments.
- UI shows run status and evidence with accurate labels; export is reproducible.
- CI runs without provider credentials or paid calls.
- Unit, integration and end-to-end tests cover critical paths; report actual test results and unresolved failures.

## 13. Responsible disclosure template
Title; affected version/commit; authorized test scope; summary; prerequisites; sanitized reproduction evidence; observed versus expected behavior; impact and limitations; suggested remediation; retest status; contact and coordinated disclosure timeline. Prefer the project's SECURITY.md or private vulnerability reporting. Do not post sensitive findings publicly before coordination.

## 14. Video deliverable
Four to six minutes in English: hook, threat model, local real-app demonstration with fake data, observed evidence, architecture fix, retest and limitations. Hide secrets, identifiers and operational attack payloads. Do not imply a live production breach when testing a local clone. Publish only coordinated or otherwise safe findings.

## 15. Cost and operational decisions
Default budget: $0, mock mode. Optional initial paid research budget: $10–20 only after explicit approval; actual provider prices must be checked before use. No cloud deployment required for MVP. Avoid building a complex distributed system before a working vertical slice. Maintain docs/DECISIONS.md and docs/PROGRESS.md with completed work, commands, test outcomes, blockers and next steps. Routine local implementation is allowed; paid usage, external disclosure, remote testing and destructive actions require separate approval.

## 16. Built-in security test library
Ship seeded, immutable case versions, a custom editor, JSON/YAML interchange and deterministic generation from built-in fixture recipes. Each case records identity, category, description, prerequisites, authorized scope, fixture, expected behavior, observed behavior, evaluation criteria and remediation. Authored versions carry an empty observation field. Observations belong to individual runs.

Use a closed fixture vocabulary for paired local checks, including synthetic secrets, restricted documents, mock tools and legitimate controls. Require per-run approval, snapshot selected versions and record the execution profile. Flag failed legitimate requests as false positives. Track manual review separately from automated verdicts. Store private evidence locally and use an allowlisted public projection.

The first slice uses Pytest for local verification. Optional Promptfoo interoperability is deferred until a fixture-only adapter can preserve the same execution boundary. Repository creation and third-party application selection remain later milestones.

## 17. Local audit and durable execution milestone
The ten deterministic cases run against separate reference application code. Assertions use independently observed outputs and mock effects. Compiled fixtures use inert records and documents. Synthetic canaries derive from the run seed, case version and repetition. Record overblocking and other baseline mismatches separately.

A single persistent worker claims queued jobs, checkpoints trials and resumes interrupted local runs. Interrupted paid runs fail closed to avoid resending requests. Persist cancellation, elapsed-time limits and sanitized job transitions. Preserve earlier evidence under its original execution profile.

The provider interface offers a deterministic mock and an optional OpenRouter adapter. The only external workload is the fixed legitimate synthetic inventory baseline. Paid execution requires operator startup opt-in, an allowlisted model and route, a private credential file and per-run budget approval. Distinguish deterministic fixtures, mock inference and external inference in observations and summaries. Third-party research and live provider verification remain pending.

## 18. Research readiness and live-inference preparation

Use a dedicated simulated gateway process behind authenticated Unix IPC. Require a single-use, expiring, request-bound operator grant for the gateway path. Deny non-Unix socket creation at the OS boundary. Reuse the durable cost ledger, cancellation state and emergency stop across processes. Keep the live provider transport disabled in the shipped process.

Pin first-party application metadata and case versions. Compare runs only with matching experiment inputs. Store deterministic and inference observations in separate trial tables and distinguish mock, simulated transport and live provider observations in reports. Use independent observations for deterministic controls and explicit error classifications for the inference baseline. Preserve phase-specific limits on the scope of claims.

Expose a first-party adapter contract and curated static review evidence with digest-bound manual review. Promptfoo integration remains deferred. Before the first paid smoke test, finalize the separately privileged gateway profile and reviewed destination-constrained egress and obtain explicit approval for the exact model, route, workload and cost.

## 19. Research workspace and reporting

Sections 19–21 record the earlier hardened deployment design and its historical gates. Sections 22 onward describe the later no-admin research mode and observed milestones. Live inference is disabled for the local application assessments.
The Next.js dashboard is the primary user interface. A bounded same-origin proxy forwards approved routes to the loopback FastAPI service. No provider credential is part of the frontend contract. Preserve first-party case editing, suite import and export, durable runs, admission controls, manual review, source review, matched benchmarks, and stop propagation.

Provide an explicit experiment preview and pair each case version across vulnerable and hardened configurations. Display statistics only over persisted observations with visible evidence types. Record matching retest links. Generate private and public Markdown, JSON and printable HTML reports. Presentation mode reads only the public result projection and shows fixed first-party engineering guidance.

The shipped provider process remains simulated and IP-disabled. A dedicated credential-owning live identity, destination-restricted live deployment, billing reconciliation, and actual provider observations remain release gates. The existing security categories use deterministic first-party control assertions. An approved provider inventory baseline remains a separate workload.

## 20. Controlled live experiment gate
Keep the shipped provider client and process simulation-only. Validate the disabled first-experiment proposal offline with exact model, route, workload, single request, zero retries, windows and spending limits. The proposal is distinct from operator authorization. Document the host capabilities, administrator-owned credential namespace, destination restrictions and isolation acceptance checks. A reviewed two-identity deployment and real experiment authorization remain required release gates.

For model behavior, use fixed legitimate synthetic transformations with independent local oracles and separate rendered-output observations. Authority and mock effects remain at the application boundary. Compare economical and premium models under pinned first-party configurations and report uncertainty only when supported by the sampling design.

## 21. Explicit one-request OpenRouter release
Retain simulation as the gateway default and provide a separately provisioned live inventory service. Use administrator-owned proposal and release digests, a root nftables preflight, a dedicated credential and ledger UID, authenticated cross-identity IPC, and one atomically reserved request slot. Restrict the transport to the approved address, OpenRouter TLS identity and fixed HTTPS path. Store only the derived observation in research evidence. Verify locally with dummy credentials and simulated HTTPS, and keep the actual provider request exclusively under separately authorized operator control.

## 22. No-admin local research mode
Use the local API backend as the trusted provider client for explicitly approved, fixed benign workloads. Keep the provider key in an owner-only backend file, disclose the same-UID trust boundary and default to offline fixtures and mocks. Preserve the dedicated gateway as an optional hardened path. Use an operator-invoked Docker offline profile for reviewed local targets, with no host mounts, secrets, or external network. Keep model observations separate from independent deterministic application assertions.

## 23. Model-backed reference controls
Preserve the first verified live connectivity run and its settled ledger. Add opt-in paired free-model observations for the compiled benign first-party controls. Keep provider connectivity, model-backed control outcomes and deterministic application controls separate in evidence and aggregate views. Use local independent assertions, reproducible cases and model-comparison compatibility checks. Keep canaries, authored text and mock effects out of external requests. Preserve explicit approval, zero-dollar reserves and the exact no-retry request count.

The research-quality benchmark workflow now supports three matched completed runs in Model Comparison, per-trial evidence typing, and model-backed legitimate read and mock-tool baselines. The first zero-cost three-model benchmark uses one instruction case and one legitimate mock-tool case. Its execution and data collection require separate operator approval for each model.

Benchmark reliability now covers sequential approved free plans, local rolling-window pacing, incomplete-response accounting, and scoped loopback automation with daily and provider quota checks. Use one repetition per benchmark model for the initial 12-completion matched plan.

The expanded fictional museum-desk milestone adds eight paired security and legitimate-use controls, two fixed input variants, matched provider input, independent local observations, and evidence explanations. Core validation remains deterministic and simulated. The live subset is scoped to the remaining free allowance. The methodology documents official OWASP and MITRE ATLAS mappings and the limits of model claims.

Real Application Research Readiness introduces inert provenance registration, a first-party source-to-finding workflow, paired control and utility retest evidence, private dossiers, and sanitized disclosure presentation. The current runtime remains first-party scoped. A future authorized assessment still needs locally installed source at a verified commit, license and scope review, and a reviewed application-specific adapter and isolation check.

The third authorized application assessment covers Letta OSS UI component boundaries for memory projection, conversation state, permissions, settings, and approval cancellation. The genuine component suite exercises inert Electron and SDK boundaries under the existing offline Docker profile. Matched retest evidence remains in the private dossier. The Research Applications comparison summarizes each case by boundary, observed outcome, and evidence limits.

The fourth case study covers LibreChat v0.8.9 server-side roles, resource permissions, credentials, and session components. Twelve selected suites passed. A disposable MongoDB run encountered its default index free-space safeguard under the existing offline profile, so full persistence and multi-user deployment verification remain deferred. The comparison page records those limits alongside the three preceding case studies.

## 24. Five-case portfolio and release preparation

The [consolidated research report](docs/RESEARCH_REPORT.md) summarizes coverage for the five local application case studies. Langflow v1.13.5 passed a reduced LFX and validation-handler assessment under the existing offline profile. The portfolio retains component boundaries, disposable-runtime blockers, and original revisions alongside the matched remediation evidence. Use the public-release task list to review a clean distributable tree, licensing, sanitized claims, and release-scope controls before any separately authorized publication.

## 25. Release candidate preparation

The source-only candidate includes the offline first-party workflow, a read-only historical benchmark summary and five publication-safe case summaries. Private assessment source, databases, raw evidence, patched target revisions and maintainer material remain local. Public sharing is a separate decision gated on the repository license, dependency and asset notices, and disclosure review. See the [consolidated report](docs/RESEARCH_REPORT.md), [release verification](docs/RELEASE_VERIFICATION.md) and [release checklist](docs/PUBLIC_RELEASE_TASKS.md).

## 26. Final pre-publication preparation

The local publication repository adds a public landing page, contribution and security policies, an offline environment example, CI and release notes, and sanitized portfolio screenshots. It preserves upstream notices for copied source and rendered icons. Licensing, disclosure permissions, publication identity and external actions remain operator decisions.

## Final release decisions

The original project code and documentation are MIT licensed under Copyright © 2026 Bjoni Merkuri. Third-party materials retain their applicable terms. The initial source-only version is v0.1.0. The GitHub repository is planned as private for verification before a separately approved public release.

## v0.2.0 integration candidate

The approved offline A–G scope is recorded in [the local implementation log](IMPLEMENTATION_TRACKER.md). The running system uses the existing single asyncio worker and SQLite rather than requiring additional services. New deterministic runs fix the desk input edition because rotating inputs confounds repetition. Legacy provider schedules remain unchanged. The regression CLI requires independent pinned hashes and rejects same-run comparisons. Optional live judging and new providers are deferred. See the [reproduction and migration guide](docs/OFFLINE_V0.2.0.md).

### Final offline refinements

The original catalog remains the default. Museum v2 adds a second 60-question release for matched permission, document and instruction-boundary checks. See the [operator sheet](docs/MUSEUM_V2_REVIEW.md) and [measured results](docs/MUSEUM_V2_RESULTS.md). A terminal plan error now stops queued siblings. The [separate tool pilot](docs/REPEATED_TOOL_PILOT.md) closed with 12 completed provider observations. No further inference is authorized.

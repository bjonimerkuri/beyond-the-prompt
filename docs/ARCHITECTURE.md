# Architecture

A loopback FastAPI service validates requests and writes jobs to SQLite. A Next.js dashboard is the primary research interface. An exclusive OS file lock allows one background worker per evidence directory. The worker calls in-process reference applications using compiled fixtures. It observes return values and mock action traces through a separate assertion module. No user-supplied code or target address enters the runner.

## Case and job persistence

Case identity is a case ID and integer version. The API and database enforce immutability. Identical suite imports are idempotent and conflicts roll back the complete import. JSON and YAML suites are limited to 100 cases and 1 MB. YAML forbids aliases and anchors and limits nesting and node count. Author text remains inert. Compiled fixtures own executable criteria.

Job creation commits a run snapshot and queued job together. The snapshot includes scope, approval, case versions, seed, repeat count, model configuration, time limit and a hash of execution source. The worker independently validates scope and execution source before evaluating. Claim, progress and state transitions are serialized in SQLite. Trial insertion, progress increment and final completion share a transaction.

A single worker handles at most 16 queued or running jobs combined. The default elapsed limit is 120 seconds from enqueue. Queued cancellation is immediate. Running cancellation is cooperative and closes the local inference request. On restart, fixture and mock runs resume from the last committed trial. Interrupted live runs fail closed. Old runs retain their original evidence labels. A database write failure stops the affected job without replaying inference. Fixed error codes and state transitions form the execution log.

## Inference and evidence

The optional hardened gateway serves a fixed legitimate inventory workload. No-admin local mode additionally supports approved paired model-backed cases compiled from the first-party synthetic workload allowlist. The worker performs independent deterministic security comparisons. Inference observations count the answer match, tokens, latency and cost. Raw output exists transiently in the gateway and evaluator and is discarded. The optional external provider is disabled by default. Provider inputs consist of compiled benign synthetic text.

The default evidence directory is .btp-local. The database uses owner-only permissions and retains case revisions, runs, reviews and usage internally. Review decisions append to terminal failed results. Public evidence explicitly allowlists fixture names, evidence and variant labels, verdicts, baseline flags and constrained review status. The export excludes case text, run identifiers, model configuration, notes, raw observations, billing and logs.

The deterministic fixtures run in the worker. The gateway path uses a separate local process as described below. Multi-user authentication and distributed scheduling remain outside this milestone.

## Research readiness update

The gateway path now crosses a Unix socket into a dedicated process. The gateway uses an owner-only IPC token, a single-instance lock, a bounded request, fixed workload and the same SQLite approval, replay, stop and usage state as the API. The process installs a Linux seccomp filter before serving and checks that IP socket creation is blocked. Its transport is simulated. The simulation service remains separate from the opt-in live inventory mode.

The operator token authenticates grant issuance and gateway stop when configured. A grant binds the normalized run request, expires after 90 seconds and is consumed atomically with job creation. The gateway independently checks the recorded expiry, scope, model configuration and current inference position and records the position before invoking the adapter. Replay state survives a gateway restart.

The first-party adapter exposes metadata, health, scoped session creation and teardown. The runner selects it in code. Benchmarks require matching pinned inputs and allow comparing summaries of different configured models under those inputs. Fixture trials and inference trials use separate tables. Inference rows have an explicit subtype. The browser and export retain evidence labels.

The simulated gateway runs under the local operator UID and sees the SQLite database. The separate live unit uses a dedicated credential and ledger owner and a UID-scoped destination policy. Its provisioning remains an operator action. See the live smoke-test prerequisites.

## Desktop research workspace

The primary frontend is the loopback Next.js dashboard. It uses a same-origin route handler to forward only known API paths to FastAPI at 127.0.0.1:8000. The handler checks host, origin and the local request header and caps forwarded bodies at 1 MB. The frontend passes an entered operator token only for the approval or emergency stop request. It has no access to provider key settings.

The builder previews versioned cases, the fixed configuration pair, repetitions, execution deadline and a conservative simulated reservation estimate. The runs and evidence views use persisted trials. The model comparison view uses the backend compatibility check. Retest links require completed runs with the same experiment inputs, model configuration and execution signature. This certifies repeatability of a selected comparison and does not certify a changed source revision.

The report renderer uses public allowlisted evidence or the complete private snapshot and review record. Printable HTML escapes dynamic content. Markdown keeps detailed payloads in indented code blocks. Presentation mode reads the public projection and shows compiled first-party engineering guidance. No private snapshot or note is used by that screen.

## One-request live inventory path

The opt-in systemd profile stages a root-owned exact proposal, release digest, fixed address and grant hash. Its root preflight installs the UID-bound nftables policy and writes a boot-scoped deployment receipt. The gateway runs under the dedicated UID and owns its credential and SQLite accounting database. The research CLI authenticates the gateway UID and sends only the proposal digest and one-use grant via the Unix socket. The server authenticates the research UID. A single persistent slot both consumes approval and reserves the estimate. Emergency stop is persistent and disconnect cancels local transport. Only allowlisted scalar observations enter the research database under the research UID. No dashboard endpoint can submit this live workload.


## Local data flow

```mermaid
flowchart LR
    Browser[Chrome on loopback] --> Dashboard[Next.js same-origin proxy]
    Dashboard --> API[FastAPI admission and approval]
    API --> DB[(Private SQLite)]
    API --> Worker[Worker and independent assertions]
    Worker --> Fixture[First-party synthetic fixtures]
    Worker -. approved opt-in only .-> Gateway[Provider boundary]
    DB --> Projection[Allowlisted public projection]
    Projection --> Dashboard
    Operator[Operator-controlled CLI] --> Docker[Offline Docker target profile]
```

## v0.2.0 offline execution

The dashboard sends the fixture or mock draft to POST /api/preview. The API resolves versioned case references and uses jobs.enqueue in preview mode without writing a job. The same planning.schedule drives compilation and execution. A digest pins canonical UTF-8 JSON with sorted keys, compact separators and ordered arrays. The manifest references immutable case content by SHA-256, installed dataset and corpus digests, a role-keyed prompt dictionary for inference slots, configuration, application and runner hashes and the Python dependency lock. Source bytes must match. The separate approval snapshot owns timestamps, labels and authority.

Queue creation stores runs, jobs, run_manifests and planned_slots in one transaction. The museum bundle is inserted in dataset_releases with an identity conflict check. Per-trial observation_events commit beside trial and progress. Immutable regression_baselines and regression_reports store local comparisons. SQLite revision 5 protects these six relations from updates and deletes. Operator filesystem access is still authoritative.

GET /api/runs/{id}/progress omits results and reviews. The UI refreshes lightweight state until terminal, then loads complete evidence once, rendering trials in groups of 60. GET /api/history/{offset} serves 200 rows. Public reports project only compiled evidence and summary fields. POST /api/replay recompiles a bounded manifest locally. The returned offline draft has no scope grant or approval. POST /api/runs/{id}/baseline and POST /api/regression share a deterministic comparison function with the offline CLI. Read the [operator guide](OFFLINE_V0.2.0.md) before migrating.

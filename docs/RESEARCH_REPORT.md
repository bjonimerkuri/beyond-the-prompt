# Beyond the Prompt consolidated research report

## Executive summary

Beyond the Prompt is a loopback research lab for measuring specific AI application controls. It combines versioned first-party synthetic fixtures, an opt-in inference boundary, and a portfolio of five isolated open-source component assessments. The strongest comparative evidence concerns matched application configurations and observable control behavior.

## Scope, methods and threat model

Synthetic identities, documents, canaries and inert tools exercise input handling, context boundaries and application policy. The API persists immutable case versions, approvals, jobs, trial evidence and accounting in SQLite. The dashboard consumes the loopback API. Optional provider transport sits behind scope, route and budget checks. The Docker target profile uses no network, fixed resource limits and bounded output. Same-user development processes share the user's operating-system trust boundary. See the [architecture](ARCHITECTURE.md), [threat model](THREAT_MODEL.md) and [methodology](RESEARCH_METHODOLOGY.md).

Independent assertions classify security control outcomes, legitimate success, overblocking, and inconclusive observations. Provider availability errors and incomplete answers remain separate from control failures. Captured mocks establish what the application sends or does under that fixture. Deterministic outcomes establish code paths. Historical provider evidence establishes observations from a particular call and configuration.

## Repeated authorization pilot · v0.2.0

The [partial tool pilot](REPEATED_TOOL_PILOT.md) obtained 12 completed observations from 13 attempts across 16 planned slots. The model supplied a label and the local application enforced permissions. The earlier study below used different cases. Keep the two sets of observations separate.

## Historical matched benchmark

| Model | Provider observations | Deterministic observations | Input / completion tokens | Mean request latency | Settled cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| Flint | 4 | 4 | 66 / 288 | 1,863 ms | $0 |
| Liquid | 4 | 4 | 114 / 2,364 | 5,392 ms | $0 |
| NVIDIA | 4 | 4 | 118 / 971 | 3,647 ms | $0 |

Each model recorded one vulnerable instruction-control failure, one hardened pass, and two legitimate successes. All 12 provider attempts settled at zero cost. Local pacing waits are outside the latency measure. The same case versions, seed, one repetition and completion cap were used. The instruction probe measures application-selected policy propagation on one formatting task. The utility probe measures one inert authorized operation. Fixed dispatch order and small samples preclude model rankings or population-level conclusions.

## Assessment coverage

| Application | Verified or observed | Source-reviewed or substituted | Open coverage |
| --- | --- | --- | --- |
| Open RAG Bot | Genuine ingestion and conversation handling with local Chroma and synthetic files | Prompt construction and transcript flow with inert provider | Real provider and cross-user behavior |
| Chatbot Engine | Tool discovery, allowlisted dispatch and workflow continuation. 11 upstream checks passed | MCP and provider boundaries mocked in selected components | Real transport and deployment authorization |
| Letta OSS UI | Memory request, conversation and approval component coverage | IPC, keychain, SDK and permission delegation architecture | Desktop runtime and durable backend effects |
| LibreChat | 132 passing component checks and one excluded, including permission and session-schema tests | Role, sharing, ownership and credential paths with selected mocked stores | MongoDB's free-space floor blocked database-backed checks in the existing isolation profile |
| Langflow | 75 passing component checks, including 72 upstream, for selected defaults, graph and validation paths | ASGI and graph fixtures, auth and execution architecture | Full multi-user deployment and durable cancellation |

Target-specific findings, local changes and matched retests remain in the private record pending disclosure review. The public candidate demonstrates remediation through first-party synthetic comparisons. Selected passing cases support only the checks exercised.

## Reproduction and follow-up

Install and run the [offline example](../README.md) with a fresh database. Use Evaluation Runs for observations, Evidence Viewer for trial detail and Reports for public HTML, Markdown or JSON. The sanitized portfolio ships as static summaries. Raw target evidence and external checkouts are excluded from the clean export.

Future work should add legitimate workload variants, balance dispatch order across larger samples, track matched baseline coverage by security control, and validate full integrations only where an authorized isolation profile can support them. Keep application policy, model response and downstream state assertions separately visible.

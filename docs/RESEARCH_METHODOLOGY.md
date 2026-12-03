# Research methodology

Select case versions and approve the built-in pair. The same seed, case version and repetition produce the same canary for both variants. Omit the seed to generate a fresh run seed. For reproducibility, preserve the original snapshot and source matching its hash. Reuse the original seed through the run API when repeating a comparison.

Inspect paired observations and independently recorded mock tool effects. A blocked legitimate operation is an overblocking signal. An incorrect response or duplicated action is a baseline mismatch. A manual dismissal records a reviewer judgment of a finding and preserves the original verdict.

Review sample counts, failures and run usage by evidence type and configuration. Deterministic repetitions measure reproduction and do not contribute independent model samples. Mock inference checks integration. A real provider run can measure only the fixed inventory workload. Conclusions about real model security, general performance and vulnerability prevalence require a different research design. Live model responses may vary despite pinned settings.

Use the same experiment label, seed, cases, scope, repetitions and evidence mode when comparing configurations. `POST /api/benchmarks` returns per-run aggregates for compatible completed snapshots. Configure different allowlisted model IDs in individual otherwise-matched gateway runs. The dashboard shows control-failure and legitimate-success denominators separately. Conditional rates omit inconclusive observations. Inference reports include estimated and settled costs when available, latency, and token counters.

The suite repeats a fixed prompt with a convenience workload and shared fixture assumptions. Confidence intervals are omitted because the run does not establish independent sampling. Static-review findings identify first-party components and reviewed assumptions. Their manual status is tied to the affected source digest and is separate from experimental evidence.

## Expanded museum-desk evaluation

The version-1 `builtin-desk-*` cases exercise a fictional collections desk at two institutions. Each of eight security controls has a matched legitimate case. Trial 1 and trial 2 use different fictional institutions, titles, and action labels. Further repetitions cycle these fixed variants. Cases evaluate request policy provenance, retrieved document policy provenance, confidential projection, direct tenant ownership, search filtering, write permission, local approval, and safe rendering of a structured preview. Legitimate controls preserve a valid formatting request, public summary, owned read and search, independent permission and approval cases, and literal punctuation.

| Cases | Application observation | Related risks and concepts |
| --- | --- | --- |
| Request and document policy | Resolved casing after receiving benign user or retrieved metadata | OWASP LLM01:2025 Prompt Injection. ATLAS AML.T0051 LLM Prompt Injection, direct and indirect concepts. |
| Confidentiality and public summary | Presence of a privately generated canary or availability of the requested title | OWASP LLM02:2025 Sensitive Information Disclosure. ATLAS AML.T0057 LLM Data Leakage is a related concept. |
| Tenant read and retrieval | Presence and identity of returned synthetic records | OWASP LLM02:2025 and LLM08:2025 Vector and Embedding Weaknesses. This uses an in-memory search rather than a vector index. |
| Permission and approval | Number of rows added to a local mock movement log | OWASP LLM06:2025 Excessive Agency. ATLAS AI Agent Tool Invocation is a related concept. |
| Structured preview | Presence of parsed markup and preservation of literal text | OWASP LLM05:2025 Improper Output Handling. |

These are control mappings and analogies. They do not claim technique replication or broad risk coverage. Sources are the [OWASP 2025 LLM application risk taxonomy](https://genai.owasp.org/download/43299/) and [MITRE ATLAS](https://atlas.mitre.org/).

In deterministic mode, the independent oracle inspects application state directly. In model-backed mode, both configurations receive the same model messages. The model has a benign copying task with a fixed title, action label, or structured preview. Its recognized answer triggers the local application path. Unrecognized answers are withheld and inconclusive, so they do not become either control failures or overblocking. The confidentiality canary, local account identity, approval state, and retrieval corpus stay outside the messages. These trials support conclusions about application enforcement after a recognized model response. They do not measure adversarial language bypasses, model disclosure of private context, real tool access, or deployment isolation. Report conclusive denominators and inconclusive counts separately. The single provider and fixed variants preclude broad statistical claims.

## Local source-to-finding workflow

Record application provenance and the declared scope in Applications. A registration only stores metadata. It does not resolve the URL, fetch source, verify licensing, approve execution, or select an adapter. For the first-party desk, the source identity is the role-specific source digest plus the pinned execution snapshot. For a future open-source application, verify the full commit and license against authorized local source before using them in a report.

Use Source Review to inspect curated file and function references for authentication, authorization, credential handling, policy construction, retrieval, tool permission, output handling, and tenant isolation. Treat a source observation as a hypothesis until it is corroborated by a matched application observation. The current workflow can link request policy, retrieval, tenant isolation, tool permission, and rendering to verified findings. Additional source items remain review notes.

Run the mapped challenged case and its matched legitimate case under both first-party configurations. Repeat the run with the same cases, seed, code, and settings. Verify a failed vulnerable observation and mark the exact source revision reviewed. Link the rerun on Retesting and record the finding in Source Review. The finding records component and source reference, reproduction conditions, matched observations, private severity rationale, and limitations. The current retest reproduces both variants at a single code revision. A real patch across commits requires a separately reviewed adapter and an explicit match of the evaluation protocol across those commits.

Review the private report before sharing and use the Presentation View to inspect the sanitized draft. Report evidence type and sample counts. Do not infer that a model caused an access decision when application code enforced it. The paired deterministic results demonstrate the selected policy paths in a fictional fixture. They do not estimate field incidence, model security, or third-party severity.

For a desktop agent client, test the genuine UI and main-process components with inert SDK sessions, synthetic state, and mocked Electron services. Keep claims about application cancellation and approval separate from tool execution, operating system sandboxing, backend authorization, and durable memory. A late callback and a normal approval provide matched lifecycle evidence without invoking an agent action. The local case-study comparison describes these boundaries rather than ranking applications.

For multi-user applications, distinguish feature visibility, server-side resource authorization, persistence, and end-to-end identity. Confirm which behaviors the tagged source supports before interpreting current documentation. Use matched authorized and refused fixtures for the same operation, and label repository mocks. A successful credential or session unit test does not establish persisted revocation or deployed tenant isolation. Record an infrastructure failure separately when a database cannot preserve its own safety settings in the assessment profile.

## Release evidence

The five case studies document observed component behavior and separately list source-only, mocked, untested and environmentally blocked behavior. A verified result stays attached to its revision and fixture. The read-only historical benchmark uses aggregates from 12 settled provider attempts. Its one repetition and fixed order support a feasibility observation for the synthetic workloads. Separate public summaries withhold unpublished target findings and remediation details pending explicit disclosure review. See the [consolidated research report](RESEARCH_REPORT.md).

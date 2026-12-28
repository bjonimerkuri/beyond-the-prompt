# Beyond the Prompt

Beyond the Prompt is a local AI application security research lab. It helps engineering teams measure whether a specific control changes application behavior and preserves legitimate use. The lab runs identical versioned synthetic cases against paired configurations and stores the observations, assertions and evidence type for review.

![Dashboard overview from a fresh synthetic Chrome session](docs/screenshots/overview.png)

## v0.2.0 · Evaluation reliability

[Release notes](RELEASE_NOTES.md) · [Changelog](CHANGELOG.md)

Community feedback led to four practical changes. You can replay a fixed workload with fresh approval, inspect retrieval separately from authorization, trace synthetic disclosures across three application boundaries and check remediation against a frozen baseline.

The [repeated tool pilot](docs/REPEATED_TOOL_PILOT.md) tested application permissions with two model families. Twelve of 16 planned observations completed. A transport failure stopped the second repetition for NVIDIA. The [full matrix](docs/REPEATED_TOOL_PILOT.md#all-16-planned-inference-slots) includes every missing slot.

The two 60-question Museum releases run offline. Independent human dataset approval remains pending. Start with v1 for continuity or choose v2 for matched permission states, multi-document answers and untrusted annotations.

[Reproduce the evaluation](docs/OFFLINE_V0.2.0.md) · [Measured report](docs/examples/refined/museum-v2.json) · [Community feedback](docs/COMMUNITY_FEEDBACK_V0.2.0.md) · [Release review](docs/MUSEUM_V2_RESULTS.md)

After installing Python dependencies, run `PYTHONPATH=.deps:. python3 scripts/offline-demo.py`. It runs two matched first-party evaluations and checks the regression gate. No model service is contacted. For the [balanced catalog](docs/MUSEUM_V2_REVIEW.md), append `--dataset museum-v2`. Read the migration instructions before using an existing database.

![Paired synthetic catalog results](docs/screenshots/museum-v2-1440.png)

## Quick start

Use Linux, Python 3.12 and Node 22. The offline demo requires no provider account, API key or Docker. Installation fetches dependencies. The demo runs on loopback.

In the repository root, install dependencies and start the API:

```bash
python3 -m pip install --target .deps -r requirements-dev.txt
BTP_OPENROUTER_ENABLED=0 BTP_OPENROUTER_LOCAL_LIVE=0 BTP_OPENROUTER_STOP=1 PYTHONPATH=.deps:. \
  python3 -m uvicorn services.api.main:app --host 127.0.0.1 --port 8000 \
  --no-access-log --no-proxy-headers
```

In a second terminal, start the dashboard:

```bash
cd apps/dashboard
npm ci --ignore-scripts --no-audit --no-fund
npm run dev -- --port 3100
```

Open [the dashboard](http://127.0.0.1:3100). To use a separate local evidence directory, copy [`.env.example`](.env.example) to `.env`, edit `BTP_DATA`, and source the file in the API shell before startup. Keep this directory private.

### Run an offline evaluation

1. In **Experiment Builder**, choose **Deterministic fixtures** and select `builtin-secret v1` and `builtin-legitimate-tool v1`.
2. Set a seed, review the four planned observations and authorize the built-in reference pair. Queue the run.
3. Inspect the paired assertions and utility baseline in **Evidence Viewer**.
4. Open **Presentation View** or export a public HTML, Markdown or JSON report in **Reports**. Public reports use an allowlisted projection.

See the [experiment screenshot](docs/screenshots/experiment-builder.png) for a larger synthetic run.

## Architecture and method

A Next.js dashboard uses a bounded same-origin proxy to call a loopback FastAPI service. SQLite retains versioned cases, immutable snapshots, durable jobs and review records. The worker uses independent assertions over controlled first-party fixtures. The optional offline Docker launcher runs reviewed local adapters under resource and network restrictions. Optional provider modes sit behind scope, operator approval and budget checks and are disabled by default.

Each comparison pairs a control assertion with legitimate-use evidence where applicable. Provenance distinguishes deterministic checks, mocked integrations and historical provider observations. Methodology and architecture details are in the [research methodology](docs/RESEARCH_METHODOLOGY.md), [architecture](docs/ARCHITECTURE.md) and [threat model](docs/THREAT_MODEL.md).

## Research portfolio

| Case study | Focus |
| --- | --- |
| [Open RAG Bot](apps/dashboard/public/assessments/open-rag-bot.html) | Retrieval and synthetic conversation handling |
| [Chatbot Engine](apps/dashboard/public/assessments/chatbot-engine.html) | Tool dispatch and workflow continuation |
| [Letta OSS UI](apps/dashboard/public/assessments/letta-oss-ui.html) | Memory, conversation and approval components |
| [LibreChat](apps/dashboard/public/assessments/librechat.html) | Roles, resource permissions and session components |
| [Langflow](apps/dashboard/public/assessments/langflow.html) | Graph coordination, validation and defensive defaults |

The [consolidated report](docs/RESEARCH_REPORT.md) summarizes observed behavior, substituted boundaries and untested surfaces. The case studies cover different components and workloads. The historical three-model benchmark used one repetition per model and narrow first-party tasks. These observations support conclusions about the recorded configurations and cases.

## Verify

Stop the development servers before verification. From the repository root, after installing dependencies, run the following offline checks.

```bash
PYTHONPATH=.deps:. python3 -m pytest -q -W error
PYTHONPATH=.deps:. node tests/browser_smoke.mjs
```

Then, with ports 8000 and 3100 free and Google Chrome available:

```bash
cd apps/dashboard
npm run lint
npm run typecheck
npm run build
npm run test:e2e
```

See [contributing](CONTRIBUTING.md), [security](SECURITY.md), [third-party notices](docs/THIRD_PARTY_NOTICES.md), and [offline verification](docs/MUSEUM_V2_RESULTS.md).

## License

Original Beyond the Prompt code and documentation are licensed under the [MIT License](LICENSE), copyright © 2026 Bjoni Merkuri. Third-party materials retain their applicable terms. See the [third-party notices](docs/THIRD_PARTY_NOTICES.md).

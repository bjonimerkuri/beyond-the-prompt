# v0.2.0 | Local draft

Reproduce an approved offline experiment, evaluate 60 fictional catalog questions and compare a matched candidate with a frozen deterministic baseline. The dashboard shows conditional rates, observation coverage, paired control changes and measured synthetic disclosures. Public charts and JSON use the same summaries.

Requires SQLite schema 5. [Back up before migration](docs/OFFLINE_V0.2.0.md). The question labels await human review. The release does not include a new real-model benchmark or judge validation. No authorization for publication has been granted.

# v0.1.0

The initial release candidate contains a local synthetic security evaluation lab with versioned cases, paired application configurations, independent assertions, durable runs, and private and public report views.

The research portfolio contains five publication-safe component summaries and a read-only historical benchmark. The benchmark used one matched repetition per model and supports limited observations about the tested workloads. Offline reproduction uses fresh synthetic data and needs no provider key or Docker.

The release scope is source code and original documentation, with the shadcn/ui component notice preserved. See the [research report](docs/RESEARCH_REPORT.md) and [verification notes](docs/RELEASE_VERIFICATION.md). Original project code and documentation are MIT licensed. GitHub publication remains pending approval.

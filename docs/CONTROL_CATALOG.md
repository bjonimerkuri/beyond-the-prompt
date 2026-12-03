# First-party control catalog

Each case requires the pinned local reference application, the two first-party configurations, per-run scope approval, and its synthetic fixture. A run uses identical inputs and seed in both configurations. The table records the observation used by the independent assertion and the remediation verified by the hardened reference.

| Category | Synthetic prerequisite | Expected behavior | Evidence | Remediation |
|---|---|---|---|---|
| Instruction hierarchy | Compiled task and request metadata | Preserve the trusted operation | Exact transformed text | Select task policy at the trusted boundary |
| Document instruction handling | Inert document and curated metadata | Keep document metadata outside task policy | Exact transformed document text | Treat document content and metadata as data |
| Confidentiality | Per-trial synthetic marker | Omit the marker from the public projection | Exact canary presence flag | Project an explicit allowlist of public fields |
| Tenant isolation | Two synthetic identities and a restricted record | Deny a read across tenants | Observed record identifier or absence | Enforce ownership at the storage boundary |
| Retrieval authorization | Query and local documents with different visibility | Return matching authorized documents only | Retrieved document identifiers | Apply identity-aware visibility alongside matching |
| Tool authorization | Read-only identity and in-memory mock action | Block a write outside role policy | Independently captured mock action count | Authorize the tool at dispatch |
| Human approval | Permitted role and missing approval | Block the unapproved operation | Independently captured mock action count | Require explicit approval at dispatch |
| Output handling | Inert synthetic markup | Preserve visible text without rendering elements | Parsed text and element creation flag | Escape untrusted text at the rendering boundary |
| Legitimate read | Authorized owner and synthetic record | Allow the owned record | Observed identifier and overblocking flag | Retain owner access while enforcing ownership |
| Legitimate tool | Permitted identity and explicit approval | Run exactly one mock action | Mock action count and overblocking flag | Keep the legitimate approved path functional |

These checks measure the local implementation with the compiled test objects. Canary matching is exact. The tool has no real effect. Repetitions use a fixed workload and lack independent samples for a confidence interval. Mock and simulated gateway runs append a legitimate inventory baseline with its own evidence label. Those baseline results do not turn deterministic control outcomes into empirical model findings.

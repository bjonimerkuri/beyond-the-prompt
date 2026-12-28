# v0.1.0 release verification

For v0.2.0 see the [offline measurements](MUSEUM_V2_RESULTS.md) and [separate partial tool study](REPEATED_TOOL_PILOT.md).

Verified on December 3, 2026 using Linux, Python 3.12, Node 22.23.2 and Chrome 158. The clean source tree was installed in a disposable directory with separately installed dependencies, fresh SQLite evidence, a clean browser profile and loopback web servers. For browser and backend verification the process environment contained no provider configuration. This was a clean application environment on the local host. The third-party Docker isolation profile was unchanged.

| Check | Result |
| --- | --- |
| Python, warnings treated as errors | 203 passed |
| Legacy browser smoke | Passed with Chrome |
| Dashboard lint and TypeScript | Passed |
| Next.js production build | Passed |
| Playwright with Chrome | 5 passed |
| Responsive walkthrough | 15 dashboard routes and 7 portfolio pages at 1440 and 390 pixels, with no document-level horizontal overflow |
| Automated accessibility | Overview passed configured axe WCAG A and AA checks |
| Offline demonstration | Generated and saved a case, ran synthetic fixtures, inspected trial evidence, recorded a private review and exported public HTML without the private note |
| Dependency advisory scans | npm audit and pip-audit reported zero known vulnerabilities in the final reviewed package set |
| Historical model benchmark | 12 settled inference attempts, all charged $0, reconciled against retained SQLite observations |

The platform review covered operator grants and replay boundaries, local free-route checks and zero-cost accounting, cancellation and emergency stop, credential handling, immutable snapshots, SQLite recovery and imports, Docker launch guards, and public projections. Those paths use local regression tests and mock transport in this verification. Markdown report table cells now encode authored syntax as text. The cross-identity regression loads its fixture before dropping privileges. The legacy browser test selects a named case and remains stable as the library grows.

Python dependency corrections include httpx2 and httpcore2 to 2.12.0 and pytest to 9.0.3. [HTTPX2 advisories](https://github.com/pydantic/httpx2/security/advisories) · [pytest advisory](https://github.com/advisories/GHSA-6w46-j5rx-g56g)

The clean export contains source, dependency manifests, offline examples, standalone case summaries and a historical aggregate benchmark. Private dossiers, source checkouts, database files, unpublished target remediation details and raw observations are excluded. The original research workspace remains in local storage.

The verification covers fresh offline operation and retained evidence reconciliation. It did not replay the five third-party assessments, reverify live provider behavior, or establish full accessibility conformance. Live inference stayed disabled and spending was $0. Repository licensing, dependency and asset notices, and disclosure decisions remain release gates. See the [public release checklist](PUBLIC_RELEASE_TASKS.md).

The pre-publication tree adds documentation, notices, configuration metadata, an offline CI workflow and Chrome captures from disposable synthetic data. The source archive excludes installed dependencies and built output. GitHub-hosted CI remains pending a separately authorized push.

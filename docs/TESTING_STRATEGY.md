# Testing strategy

Pytest uses isolated temporary SQLite databases. The suite covers each fixture, independent assertion checks, canary detection, overblocking, malformed JSON/YAML, approval gates, immutable versions and snapshots, evidence projection, review persistence, storage failure, transport errors, rate limits, token usage, global and per-run budgets, emergency stop, worker cancellation and checkpoint recovery. Live inference paths use an in-process HTTP transport that records requests and simulates responses.

The browser test starts a loopback app with the provider disabled. It exercises case creation, comparison, progress, mock labeling, manual review and sanitized evidence. Run it on a workstation with Chrome and Node 22.

```bash
PYTHONPATH=.deps:. python3 -m pytest -q -W error
PYTHONPATH=.deps:. node tests/browser_smoke.mjs
```

FastAPI and Starlette were upgraded to use the supported AnyIO portal import. The Starlette test client now uses httpx2 while the gateway continues to use HTTPX. [Upstream AnyIO portal warning](https://github.com/Kludex/starlette/issues/3497)

Promptfoo integration remains deferred. Model availability, billing and routing behavior require separately authorized live validation.

Separate-process integration tests verify the Unix socket identity check, approval expiry and payload binding, replay protection across restart, ledger persistence and emergency stop. The sandbox self-test attempts IPv4 and IPv6 socket creation and requires both operations to fail. Benchmark and static review tests verify matching-run checks, evidence storage separation and source digest binding. The live account and an egress-constrained live deployment remain outside the exercised test paths.

The frontend production build and Playwright tests use the installed Chrome channel. They exercise the first-party experiment flow, source of persisted data, public report redaction, cross-origin proxy rejection, mobile navigation and an automated overview accessibility scan. Backend report tests cover all audiences and formats, private HTML escaping, compatible retest links, and credential omission from platform metadata. Screenshots under `docs/screenshots` use temporary first-party data captured during Playwright.

The one-request gateway tests verify mutual kernel identity across mapped Unix UIDs, filesystem isolation and real TLS handshakes against local certificates. Simulated responses cover the fixed request, stop, replay, failures and persistent ledger. The systemd unit was syntax-checked and the nftables transaction was check-validated in an isolated user/network namespace. Host deployment and live OpenRouter traffic were excluded.

The desk suite covers eight matched control and utility pairs across two variants of the synthetic input. Assertions compare observed state and distinguish application-level rejection from an unrecognized model answer. Tests check byte-equivalent provider input, secret-free public evidence, unsupported structured preview shapes, and simulated provider transport. Live smoke coverage is limited by the scoped authorization and provider quotas.

Readiness coverage checks immutable inert application registration, rejection of credential-bearing URLs and unpinned revisions, finding refusal when source review, manual evidence verification, or a linked rerun is missing, and separation of private notes from the disclosure and presentation index. The validation uses the existing fictional reference. No external repository or hosted application is contacted.

## Release review

Validate the clean source export using a fresh evidence directory, with live inference disabled. Run Python tests with warnings treated as errors, the legacy browser smoke test, the dashboard lint and type checks, the production build, and Playwright with local Google Chrome. Playwright covers the offline evaluation and report path and route layout checks at 1440 and 390 pixels. Target-specific assessments retain their own private logs and pinned revisions. See [release verification](RELEASE_VERIFICATION.md).

## v0.2.0 regression scope

Run the existing Pytest, legacy Chrome, lint, type, build and Playwright commands. Additional cases cover transactional schema failure and backup restore, immutable slots, forged replay, scripted rubric agreement, independent rank and interval vectors, missing collectors, offline gates and all preset previews. Run the [offline demonstration](OFFLINE_V0.2.0.md) to exercise two complete synthetic jobs. BTP_CAPTURE_V2=1 on the dashboard Playwright run refreshes only synthetic workflow images. Review screenshots before any distribution. Automated accessibility samples do not replace assistive technology testing.

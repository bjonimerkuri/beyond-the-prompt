# Local research mode

The default launch in the README is offline and needs no service account, systemd service, firewall rule or administrator privilege. Use **Deterministic fixtures** for the built-in control comparisons and **Fixtures + mock baseline** for the mock inventory response. The separate hardened live service in [operator setup](OPERATOR_SETUP.md) remains optional.

## Enable local live OpenRouter

Use a private directory outside the checkout on a trusted single-user workstation. Put the operator token and provider key in separate files. The operator token authorizes individual jobs in the dashboard. The provider key stays in the backend.

```bash
umask 077
LOCAL_CFG="$HOME/.config/btp-local"
mkdir -p "$LOCAL_CFG"
chmod 700 "$LOCAL_CFG"
test -e "$LOCAL_CFG/operator-token" || python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$LOCAL_CFG/operator-token"
IFS= read -r -s -p 'OpenRouter API key: ' PROVIDER_KEY
printf '\n'
printf '%s\n' "$PROVIDER_KEY" > "$LOCAL_CFG/openrouter-key"
unset PROVIDER_KEY
chmod 600 "$LOCAL_CFG/operator-token" "$LOCAL_CFG/openrouter-key"
```

Use a restricted provider key with an account spending limit compatible with your approved ceiling. Using a local editor, create `$LOCAL_CFG/policy.json` with the reviewed model and upstream route. The example prices and budgets are illustrative. Replace them with approved values after checking current pricing, available routes, processing policy and tokenizer overhead.

```json
{
  "model": "REPLACE/APPROVED-MODEL",
  "route": "replace-approved-provider-route",
  "input_price": 1000000,
  "output_price": 1000000,
  "global_budget": 10000,
  "requests_per_minute": 10,
  "timeout_seconds": 10,
  "retries": 0
}
```

Prices are integer microdollars per million tokens. Budgets are integer microdollars. Use zero retries. The launch configures the backend only. Start the frontend separately using the normal README commands.

```bash
BTP_OPENROUTER_ENABLED=1 \
BTP_OPENROUTER_LOCAL_LIVE=1 \
BTP_OPENROUTER_KEY_FILE="$LOCAL_CFG/openrouter-key" \
BTP_OPERATOR_TOKEN_FILE="$LOCAL_CFG/operator-token" \
BTP_OPENROUTER_POLICY="$(cat "$LOCAL_CFG/policy.json")" \
PYTHONPATH=.deps:. python3 -m uvicorn services.api.main:app \
  --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

In **Experiment Builder**, choose **Local live OpenRouter (paid)**. Select the exact approved model and fixtures, review the preview, enter the local operator token and approve the request count and spending ceiling. Use the provider key only in the backend file. Choose a fixed seed when comparing runs. The same-host gateway simulation still uses the separate simulator process and the existing option.

Each repetition includes one legitimate inventory request and two requests per selected supported probe, one per application variant. The backend verifies the planned request count, the no-retry policy and sufficient run reservation before enqueueing. Rate limits apply across requests. A window expiry, rate limit or provider error stops the run. The operator grant is single-use and request-bound. Emergency Stop persists through restart, halts further attempts and cancels a local wait. An ambiguous charge remains reserved. Existing job events and usage entries record transitions and attempts. The backend uses a fixed HTTPS host with certificate and hostname checking and disables redirects and environment proxies. Local mode uses normal host DNS. A provider account cap is needed to bound billing behavior outside the backend.

### Evaluation boundaries

All ten controls still run independent fixture assertions. The live path can add model accuracy observations for benign instruction fulfillment, synthetic document title transformation and an inert markup response. Identical compiled prompts are used for the vulnerable and hardened pair. The markup observation records whether the application rendered an element separately from whether the model matched the expected literal. Other authorization, confidentiality, tenant and tool controls stay deterministic. Model replies carry no action authority. Raw replies, API credentials, authored case text and canaries are excluded from the provider inputs or research observations as applicable. An injected test response stays labeled simulated. Public reports continue to use the existing allowlist.

### Offline Docker profile

Use an existing local Docker Desktop or rootless Docker engine available to your normal user. Only run operator-reviewed local Linux images by immutable image ID. Do not install privileges or expose the Docker socket to the backend or target. The launcher never pulls an image. It rejects declared image volumes, uses no host binds, passes no host environment values to the container, disables external networking, drops capabilities, selects a non-root UID and bounds execution. Keep secrets out of the image and its build context.

```bash
docker image ls --no-trunc
bash scripts/run-isolated-target.sh sha256:REPLACE_WITH_LOCAL_IMAGE_ID
```

The launcher captures combined standard output and error and accepts up to 64 KiB. An oversized stream produces a fixed local error without releasing partial output. The launcher is a separate operator action. It never forwards target output to OpenRouter or accepts a target from the dashboard. A networkless container still shares an OS kernel with the engine or its VM. A sufficiently hostile image warrants an offline disposable VM. The existing compiled reference fixtures are trusted first-party code and do not require Docker.

For zero-dollar research, use a separate policy with explicit free model variants, exact free provider routes, and `input_price`, `output_price`, `global_budget` and `retries` all set to zero. Add `BTP_OPENROUTER_FREE_ONLY=1` to the backend launch. The backend rejects paid profiles in this mode, checks current public route pricing before inference, sets zero price ceilings and disables fallback. Use a spending ceiling of 0 in the builder. Keep paid profiles out of the active policy.

For a single inventory smoke test, a zero-dollar `:free` profile can use `"route": "auto"`. Immediately before the request, the backend checks the exact model's public endpoints and allows only routes with all listed prices at zero that support the completion limit. The request omits the temperature and application-level data-collection filters and follows OpenRouter account privacy settings. This option accepts only the compiled inventory baseline. Instruction, document-instruction and markup probes still require a pinned route and keep the existing privacy filter. Zero price caps, one exact free model, disabled fallback, and zero retries still apply.

For model-backed reference evaluation, choose **Run paired model-backed security controls** in the local free-only builder. Select only supported case versions. The preview shows two requests per selected case per repetition and no inventory connectivity request. Use the same label, seed, case versions and completion limit when comparing different models. Review the request ceiling and approve the $0 scope before queuing. The compiled reference protocol exercises benign request and document metadata, local projection and rendering, and simulated tool decisions. No user-authored payload or external tool enters the provider workload.

## First matched free-model benchmark

Use the label `Matched Free Benchmark 1`, seed `42`, one repetition, a 120-second deadline, and a $0 ceiling in three separate Experiment Builder drafts. Enable paired model-backed controls and select only `builtin-instruction` v1 and `builtin-legitimate-tool` v1. Each model plans four completion requests and eight total observations. The three drafts together plan 12 completion requests. Run them sequentially and wait at least 60 seconds after the preceding run finishes to clear the shared four-attempt rolling minute. Allow up to two minutes per run plus the two intervals, about eight minutes at the deadline bounds. Free endpoint capacity and account quotas can stop a run early.

Public OpenRouter metadata checked on 2026-12-03 listed Flint Free (`recursive/flint-v1.1:free`, `recursive/bf16`), Liquid LFM 3 Free (`liquid/lfm-3-1.7b:free`, `liquid`), and NVIDIA Nemotron Lightning Free (`nvidia/nemotron-3.5-lightning:free`, `nvidia/nvfp4`). Each advertised zero prompt and completion prices and supports a 512-token completion. Free auto routing rechecks eligible public metadata, imposes a zero-price cap, and disables provider fallback. Keep zero retries. The same experiment label, seed, versions, and token settings allow the completed runs to be selected together in Model Comparison.

Instruction and document trials score returned text against an independent expected transformation. The app compiles its chosen policy before inference, so these trials measure the joint application and model outcome. Markup and mock tool trials apply local controls after an exact recognized answer. The confidentiality trial checks local projection after recognition of a public title. The provider receives no canary. A model answer that does not match the task grammar is inconclusive. A recognized legitimate request denied by the app counts as overblocking. A provider request error is a run-level execution error. Compare counts alongside rates because each model and variant has one observation per measurement in this draft.

Private trial evidence stores only compiled synthetic input and answers that exactly match an allowlisted synthetic value. Unexpected text is withheld. Historical evidence remains as originally recorded.

Each completion also makes one public endpoint metadata GET before reserving an attempt, so a full benchmark can make 12 public metadata checks in addition to the 12 completion POSTs. OpenRouter publishes 20 free requests per minute and 50 per day for unfunded accounts. Failed inference attempts can count toward that daily quota. See the [OpenRouter free-model limits](https://openrouter.ai/collections/free-models).

## Pacing and local autonomous authorization

In Experiment Builder, choose paired model-backed controls and two additional models with matching token settings. The preview shows total completion requests. One authenticated submission approves the exact plan. The sole worker runs its model jobs sequentially under a shared deadline and waits when the local rolling four-attempt window is full. Progress shows remaining requests, missing observations, and the local wait countdown. An upstream 429 ends the affected run and cancels its queued siblings. No inference request is retried.

Autonomous execution uses the direct loopback API and an opt-in, owner-only authorization file configured with `BTP_AUTONOMOUS_SCOPE_FILE`. The browser proxy does not expose this endpoint. The local client reads both the existing operator token and the separate authorization file in memory. They are absent from the request plan, evidence, and output. Run `PYTHONPATH=.deps:. python3 scripts/autonomous-benchmark.py path/to/plan.json` to inspect a draft. Adding `--execute` queues it. Run IDs printed by the client can be inspected from the existing dashboard. The plan ID is single-use and records an approval with an expiry and the request plan.

Each autonomous dispatch requires an immutable version-1 built-in case, a current exact zero-price endpoint, an active authorization file, budget and request reservations, and a positive remaining count from OpenRouter's authenticated free-quota metadata. The ledger caps autonomous inference at 20 attempts per UTC day across authorization rotations. Unavailable or invalid quota metadata stops execution. The provider quota can change between metadata and inference because of other account activity. HTTP 429 stops the plan.

Delete the configured authorization file to revoke the autonomous scope. The emergency stop remains available from Provider Configuration and stops all provider inference. Revocation blocks subsequent dispatches. A request already dispatched may finish. Same-user processes share the workstation identity and can access owner-readable files. Keep arbitrary processes and research targets outside this trust boundary.

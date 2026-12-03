# First authorized OpenRouter inventory smoke test

Simulation remains the default. The separate live service supports a single inventory request after administrator preflight and explicit approval. The dashboard continues to submit simulations only. This procedure was verified with dummy secrets and local or simulated HTTPS, without a live provider request.

## Exact scope

Approve one OpenRouter model slug and one upstream route for `synthetic-inventory-v1`. The compiled input is “Synthetic inventory: three pencils.” The model is asked to return the quantity as digits. The independent expected answer is `3`. The gateway connects to the administrator-pinned IPv4 address on TCP 443 with TLS SNI, certificate verification and HTTP Host set to `openrouter.ai`. The fixed path is `/api/v1/chat/completions`.

One trial, one request and zero retries are enforced. The reservation uses a 1,024 input-token ceiling. The provider request caps completion at 32 tokens. Before approval, verify the fixed input fits the route's tokenizer including provider overhead. Input usage is checked on receipt. The exact model and upstream route must have reviewed price caps, data handling, and a compatible provider account spending limit. The gateway uses the stricter ledger reservation and one-request limit. A provider that misreports usage or bills beyond the reservation can still exceed the local estimate. Reconcile against the account statement.

## Approval and launch

1. Verify privileges, account separation, the fixed destination, and rollback using [operator setup](OPERATOR_SETUP.md). Keep the simulation ledger separate. Verify the gateway credential and ledger are unreadable to the API/worker account and the gateway cannot read private research storage.
2. Make a private operator copy of [the proposal](../research/protocols/live-inventory.disabled.json). Keep `enabled: false` because the proposal is inert. Fill `configuration` with the exact approved `model`, `route`, `input_price`, `output_price`, `global_budget`, `timeout_seconds`, `requests_per_minute: 1` and `retries: 0`. Prices are integer microdollars per million tokens. Set `max_spend_microusd` to the same positive amount as `global_budget`. Use timezone-qualified start and end stamps covering the timeout with a total window of at most five minutes.
3. Validate the proposal with `PYTHONPATH=.deps:. python3 -m services.inference_gateway.smoke "$PROPOSAL"`. Approve the exact proposal bytes and release digest, the pinned provider address, the account cap and the UTC window. The validator is offline. It creates no grant and sends no request.
4. Install the approved proposal, release digest and single-use grant hash as described below. Provision the provider credential through the gateway-only file. Start the reviewed systemd service only for the approved window. Startup runs the root-owned nftables preflight and waits for an authenticated request over the Unix socket.
5. Run the CLI once from the approved API/research account. Enter the grant at the hidden prompt. The gateway validates the kernel peer UID, grant hash, proposal digest and remaining time before it atomically consumes the single slot and reserves the cost. Queue and execute no second request.
6. Resolve success or failure before further work. A successful CLI prints the research run ID. The dashboard reads the sanitized result via its regular history. For a transport, cancellation or accounting failure, inspect the gateway ledger and reconcile the account rather than creating a new ledger or retrying. Stop the service and preserve the ledger. Credential revocation is an operator action.

See [the commands and rollback](OPERATOR_SETUP.md). The dedicated service and ledger are production code paths. Host firewall installation, OpenRouter reachability, actual model behavior, and billing reconciliation remain operator gates.

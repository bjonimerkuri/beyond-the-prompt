# Local setup

Install dependencies and start the loopback FastAPI and Next.js services using the README. The first launch seeds 26 built-in case versions. Set `BTP_DATA` to choose a different owner-only directory with an existing parent. Keep the database when restarting. The same directory can be used by one application instance at a time.

Use **Generate draft** to populate the editor. To revise a saved case, edit its JSON and increment its version. Suite exports preserve authored text for local interchange. Select up to 100 cases and one to ten repetitions. Approve the local fixture scope and compare configurations. Select a run to see its progress or cancel it.

## Isolated gateway simulation

Use a separate evidence directory for gateway rehearsal and reserve a fresh directory for any future live ledger. Under an owner-only directory, create two separate random token files with mode 0600. Use the operator token only in the API process and operator UI. Use the IPC token in the API and gateway processes. Neither token is a provider credential.

Configure both processes with the same `BTP_DATA`, `BTP_IPC_TOKEN_FILE`, `BTP_OPENROUTER_ENABLED=1` and `BTP_OPENROUTER_POLICY`. The policy is a JSON object or list of up to ten objects with `model`, `route`, `input_price`, `output_price` and `global_budget`. Set `BTP_OPERATOR_TOKEN_FILE` only for the API. Model configurations share the global budget and request-rate limit. Prices are integer microdollars per million tokens. Simulation needs no provider credential.

Start the API using the README command. In the separate gateway process run:

```bash
BTP_GATEWAY_MODE=simulation PYTHONPATH=.deps:. python3 -m services.inference_gateway.service
```

The gateway requires Linux and libseccomp. Launch both processes with the same configured workspace and owner-only data directory. In the dashboard, choose the gateway simulation, enter the configured model, operator token and simulated run budget, and approve the scope. The command supports only simulation.

For an API run, submit a validated run request to `POST /api/approvals` with the operator header, then send the same request plus its returned `approval_id` to `POST /api/runs` within 90 seconds. Both calls require the local API header. Stop external inference from the dashboard or `POST /api/inference/stop` with the operator header when gateway mode is configured.

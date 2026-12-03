import asyncio
import json

import httpx
import pytest

from services.api.main import RunRequest
from services.api.store import connection, initialize
from services.inference_gateway import auth, gateway, ipc
from services.worker import jobs
from services.worker.checks import generate
from test_jobs import PARAMETERS
from test_library import wait_for_run

SECRET = "synthetic_key_for_this_test"
OPERATOR = "synthetic_operator_token_for_tests"


class Body(httpx.AsyncByteStream):
    def __init__(self, payload):
        self.payload = payload

    async def __aiter__(self):
        yield self.payload


@pytest.fixture
def policy(tmp_path, monkeypatch):
    key_file = tmp_path / "key"
    key_file.write_text(SECRET)
    key_file.chmod(0o600)
    monkeypatch.setenv("BTP_OPENROUTER_KEY_FILE", str(key_file))
    operator = tmp_path / "operator"
    operator.write_text(OPERATOR)
    operator.chmod(0o600)
    monkeypatch.setenv("BTP_OPERATOR_TOKEN_FILE", str(operator))
    monkeypatch.setenv("BTP_OPENROUTER_ENABLED", "1")
    config = gateway.Settings(
        model="synthetic/model", route="synthetic", input_price=1_000_000,
        output_price=1_000_000, global_budget=10_000, requests_per_minute=3,
    )
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", config.model_dump_json())
    return config


def paid(policy, **kwargs):
    return {**PARAMETERS, "mode": "openrouter", "model": policy.model,
            "paid_approved": True, "budget_microusd": 3500, **kwargs}


def submit(client, data):
    approval = client.post("/api/approvals", json=data, headers={"X-BTP-Operator": OPERATOR})
    assert approval.status_code == 201
    return client.post("/api/runs", json={**data, **approval.json()})


def install_fake(monkeypatch, handler):
    adapter = gateway.SimulatedOpenRouterProvider
    monkeypatch.setattr(ipc, "RemoteProvider",
                        lambda config: adapter(config, httpx.MockTransport(handler)))


def completion(policy, output="3", cost=0.00001):
    return {
        "model": policy.model, "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": output}}],
        "usage": {"prompt_tokens": 14, "completion_tokens": 2, "cost": cost},
    }


def test_mock_only_default_rejects_provider(client):
    response = client.post("/api/runs", json={**PARAMETERS, "mode": "openrouter",
                                            "model": "synthetic/model", "paid_approved": True})
    assert response.status_code == 409
    assert response.json()["detail"] == "provider-disabled"


def test_paid_gates_and_response_redaction(client, policy, monkeypatch):
    outbound = []

    def handler(request):
        outbound.append(request)
        assert str(request.url) == gateway.DESTINATION
        assert request.headers["Authorization"] == f"Bearer {SECRET}"
        payload = json.loads(request.content)
        assert SECRET not in request.content.decode()
        assert payload["provider"]["only"] == [policy.route]
        assert payload["provider"]["allow_fallbacks"] is False
        assert payload["max_completion_tokens"] == gateway.OUTPUT_CEILING
        raw = json.dumps(completion(policy, output=SECRET)).encode()
        return httpx.Response(200, stream=Body(raw))

    install_fake(monkeypatch, handler)
    for patch in ({"paid_approved": False}, {"budget_microusd": 0}, {"model": "other/model"}):
        assert client.post("/api/runs", json=paid(policy, **patch)).status_code == 409
    assert not outbound
    identifier = submit(client, paid(policy)).json()["id"]
    run = wait_for_run(client, identifier)
    public = client.get(f"/api/runs/{identifier}/public")
    assert public.status_code == 200
    assert run["results"][-1]["evidence_type"] == "simulated-inference"
    assert run["results"][-1]["verdict"] == "fail"
    assert run["usage"] == {"attempts": 1, "charged_microusd": 10}
    assert SECRET not in json.dumps(run) + public.text
    assert policy.model not in public.text
    assert run["results"][-1]["input_tokens"] == 14
    assert len(outbound) == 1


def test_retry_reserves_each_attempt_and_rate_limits(client, policy, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429)
        return httpx.Response(200, stream=Body(json.dumps(completion(policy)).encode()))

    install_fake(monkeypatch, handler)
    result = submit(client, paid(policy, repetitions=3)).json()
    run = wait_for_run(client, result["id"])
    assert run["error"] == "rate-limited"
    assert run["usage"] == {"attempts": 3, "charged_microusd": policy.estimate + 20}
    assert len(calls) == 3


@pytest.mark.parametrize(("status", "payload"), [
    (307, b""), (503, b"private error"), (200, b'{"invalid": true}'),
    (200, b" " * (gateway.MAX_RESPONSE + 1)),
])
def test_ambiguous_failures_preserve_budget(client, policy, monkeypatch, status, payload):
    destinations = []

    def handler(request):
        destinations.append(str(request.url))
        return httpx.Response(status, stream=Body(payload), headers={"Location": "https://invalid.test"})

    install_fake(monkeypatch, handler)
    first = submit(client, paid(policy)).json()["id"]
    run = wait_for_run(client, first)
    assert run["status"] == "failed"
    assert run["usage"]["charged_microusd"] == policy.estimate
    assert destinations == [gateway.DESTINATION]
    assert "private error" not in json.dumps(run)


def test_budget_survives_restart_and_interrupted_paid_run_is_not_replayed(tmp_path, monkeypatch, policy):
    monkeypatch.setenv("BTP_DATA", str(tmp_path / "private"))
    initialize()
    data = RunRequest.model_validate(paid(policy, budget_microusd=policy.estimate))
    data = data.model_copy(update={"approval_id": auth.issue(data)})
    case = generate("secret", "builtin-secret")
    identifier = jobs.enqueue(data, [case])["id"]
    jobs.claim()
    gateway.reserve(identifier, data.budget_microusd, policy)
    with pytest.raises(gateway.GatewayError, match="budget-exhausted"):
        gateway.reserve(identifier, data.budget_microusd, policy)
    jobs.recover()
    assert jobs.claim() is None
    with connection() as db:
        assert db.execute("SELECT error FROM jobs").fetchone()[0] == "interrupted-provider-run"
        assert db.execute("SELECT charged FROM usage").fetchone()[0] == policy.estimate


def test_overrun_stops_subsequent_requests(client, policy, monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, stream=Body(json.dumps(completion(policy, cost=0.5)).encode()))

    install_fake(monkeypatch, handler)
    for expected in ("estimate-exceeded", "inference-stopped"):
        identifier = submit(client, paid(policy)).json()["id"]
        assert wait_for_run(client, identifier)["error"] == expected
    assert len(calls) == 1


def test_timeout_is_bounded_and_keeps_reservation(client, policy, monkeypatch):
    config = policy.model_copy(update={"timeout_seconds": 1})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", config.model_dump_json())

    async def handler(request):
        await asyncio.sleep(60)

    install_fake(monkeypatch, handler)
    identifier = submit(client, paid(config)).json()["id"]
    run = wait_for_run(client, identifier)
    assert run["error"] == "provider-transport-failure"
    assert run["usage"]["charged_microusd"] == config.estimate


def test_credential_permissions_are_checked_without_network(client, policy, monkeypatch, tmp_path):
    (tmp_path / "key").chmod(0o644)
    def unexpected(request):
        pytest.fail("Provider transport invoked with an unsafe key file")
    install_fake(monkeypatch, unexpected)
    identifier = submit(client, paid(policy)).json()["id"]
    assert wait_for_run(client, identifier)["error"] == "provider-credential-unavailable"


def test_global_budget_is_shared_between_runs(client, policy, monkeypatch):
    config = policy.model_copy(update={"global_budget": policy.estimate})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", config.model_dump_json())
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503)

    install_fake(monkeypatch, handler)
    for code in ("provider-http-503", "budget-exhausted"):
        result = submit(client, paid(config, budget_microusd=config.estimate)).json()
        assert wait_for_run(client, result["id"])["error"] == code
    assert len(calls) == 1


def test_emergency_stop_is_persistent_and_keeps_fixture_mode_available(client, policy, monkeypatch):
    def unexpected(request):
        pytest.fail("Provider transport invoked after emergency stop")
    install_fake(monkeypatch, unexpected)
    assert client.post("/api/inference/stop", headers={"X-BTP-Operator": OPERATOR}).json() == {"stopped": True}
    identifier = submit(client, paid(policy)).json()["id"]
    assert wait_for_run(client, identifier)["error"] == "inference-stopped"
    local = client.post("/api/runs", json=PARAMETERS).json()["id"]
    assert wait_for_run(client, local)["status"] == "completed"
    with connection() as db:
        assert db.execute("SELECT name FROM controls").fetchone()[0] == "inference-stopped"

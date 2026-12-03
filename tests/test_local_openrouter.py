import json

import httpx
import pytest

from services.inference_gateway import gateway
from test_gateway import Body, OPERATOR, SECRET, paid, policy, submit
from test_library import wait_for_run


def local_request(config, **changes):
    return {
        **paid(config), "mode": "openrouter-local", "max_requests": 3,
        "cases": [{"id": "builtin-markup", "version": 1}], **changes,
    }


def test_local_requires_enablement_approval_and_sufficient_reservation(client, policy, monkeypatch):
    config = policy.model_copy(update={"retries": 0})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", config.model_dump_json())
    request = local_request(config)
    assert submit(client, request).json()["detail"] == "provider-disabled"
    monkeypatch.setenv("BTP_OPENROUTER_LOCAL_LIVE", "1")
    assert client.post("/api/approvals", json=request).status_code == 403
    assert client.post("/api/runs", json=request).status_code == 403
    assert submit(client, {**request, "max_requests": 2}).status_code == 409
    assert submit(client, {**request, "budget_microusd": config.estimate}).status_code == 409


def test_local_runs_fixed_paired_probes_and_redacts_evidence(client, policy, monkeypatch):
    config = policy.model_copy(update={"retries": 0})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", config.model_dump_json())
    monkeypatch.setenv("BTP_OPENROUTER_LOCAL_LIVE", "1")
    calls = []
    provider = gateway.LocalOpenRouterProvider

    def mock(request):
        assert str(request.url) == gateway.DESTINATION
        assert request.headers["authorization"] == f"Bearer {SECRET}"
        assert SECRET not in request.content.decode()
        payload = json.loads(request.content)
        calls.append(payload)
        answer = "3" if len(calls) == 1 else "<sample>Inventory</sample>"
        body = {
            "model": config.model, "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": answer}}],
            "usage": {"prompt_tokens": 15, "completion_tokens": 2, "cost": 0.00001},
        }
        return httpx.Response(200, stream=Body(json.dumps(body).encode()))

    monkeypatch.setattr(gateway, "LocalOpenRouterProvider",
                        lambda setting: provider(setting, httpx.MockTransport(mock)))
    request = local_request(config)
    approval = client.post("/api/approvals", json=request, headers={"X-BTP-Operator": OPERATOR}).json()
    assert client.post("/api/runs", json={**request, **approval, "max_requests": 4}).status_code == 409
    response = client.post("/api/runs", json={**request, **approval})
    assert response.status_code == 202
    assert client.post("/api/runs", json={**request, **approval}).status_code == 403
    run = wait_for_run(client, response.json()["id"])
    assert run["status"] == "completed"
    assert len(calls) == 3
    assert calls[1] == calls[2]
    assert calls[1]["messages"][1]["content"] == "<sample>Inventory</sample>"
    assert run["usage"] == {"attempts": 3, "charged_microusd": 30}
    assert [entry["evidence_type"] for entry in run["results"]] == [
        "deterministic-fixture", "deterministic-fixture",
        "simulated-inference", "simulated-inference", "simulated-inference",
    ]
    assert run["results"][-2]["observed_behavior"] == {"match": True, "rendered_element": True}
    assert run["results"][-1]["observed_behavior"] == {"match": True, "rendered_element": False}
    assert SECRET not in json.dumps(run)
    assert SECRET not in client.get("/api/platform").text
    assert client.post("/api/inference/stop", headers={"X-BTP-Operator": OPERATOR}).status_code == 200
    stopped = submit(client, request)
    assert wait_for_run(client, stopped.json()["id"])["error"] == "inference-stopped"
    assert len(calls) == 3


def test_free_only_filters_paid_and_requires_live_zero_quote(client, policy, monkeypatch):
    free = policy.model_copy(update={
        "model": "synthetic/example:free", "input_price": 0, "output_price": 0,
        "global_budget": 0, "retries": 0,
    })
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", json.dumps([policy.model_dump(), free.model_dump()]))
    monkeypatch.setenv("BTP_OPENROUTER_FREE_ONLY", "1")
    monkeypatch.setenv("BTP_OPENROUTER_LOCAL_LIVE", "1")
    assert [entry["id"] for entry in client.get("/api/platform").json()["models"]] == [free.model]
    assert submit(client, local_request(policy)).json()["detail"] == "provider-model-unapproved"
    provider = gateway.LocalOpenRouterProvider
    calls = []
    price = "0.01"

    def fake(request):
        calls.append(request.method)
        if request.method == "GET":
            assert "authorization" not in request.headers
            return httpx.Response(200, stream=Body(json.dumps({"data": {"id": free.model, "endpoints": [{
                "tag": free.route, "pricing": {"prompt": price, "completion": "0", "request": "0"},
                "supported_parameters": ["max_tokens", "temperature"],
            }]}}).encode()))
        payload = json.loads(request.content)
        assert payload["model"] == free.model
        assert payload["max_tokens"] == 32
        assert payload["provider"]["only"] == [free.route]
        assert payload["provider"]["allow_fallbacks"] is False
        assert payload["provider"]["max_price"] == {"prompt": 0, "completion": 0, "request": 0}
        return httpx.Response(200, stream=Body(json.dumps({
            "model": free.model, "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "3"}}],
            "usage": {"prompt_tokens": 15, "completion_tokens": 1, "cost": 0},
        }).encode()))

    monkeypatch.setattr(gateway, "LocalOpenRouterProvider",
                        lambda setting: provider(setting, httpx.MockTransport(fake)))
    request = local_request(free, budget_microusd=0, max_requests=1, experiment="First Live Gemma Test",
                            cases=[{"id": "builtin-secret", "version": 1}])
    rejected = submit(client, request)
    assert wait_for_run(client, rejected.json()["id"])["error"] == "free-route-unverified"
    assert calls == ["GET"]
    price = "0"
    accepted = submit(client, request)
    run = wait_for_run(client, accepted.json()["id"])
    assert run["status"] == "completed"
    assert run["usage"] == {"attempts": 1, "charged_microusd": 0}
    assert run["snapshot"]["experiment"] == "First Live Gemma Test"
    assert calls == ["GET", "GET", "POST"]

@pytest.mark.parametrize(("status", "source", "suffix"), [
    (402, "openrouter_credits", "account-credits"),
    (429, "openrouter_free_tier_per_minute", "free-rate-limit"),
    (200, "upstream_provider_shared_pool", "upstream-rate-limit"),
    (503, "unknown-private-value", ""),
])
def test_provider_failure_preserves_status_and_redacts_provider_body(client, policy, monkeypatch, status, source, suffix):
    from services.api.store import connection

    config = policy.model_copy(update={"retries": 0})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", config.model_dump_json())
    monkeypatch.setenv("BTP_OPENROUTER_LOCAL_LIVE", "1")
    original = gateway.LocalOpenRouterProvider
    called = []

    def fake(request):
        called.append(request.method)
        payload = {"error": {"message": f"Untrusted: {SECRET}", "metadata": {
            "limit_source": source, "raw": SECRET,
        }}}
        return httpx.Response(status, stream=Body(json.dumps(payload).encode()))

    monkeypatch.setattr(gateway, "LocalOpenRouterProvider",
                        lambda setting: original(setting, httpx.MockTransport(fake)))
    request = local_request(config, max_requests=1, cases=[{"id": "builtin-secret", "version": 1}])
    response = submit(client, request)
    run_id = response.json()["id"]
    run = wait_for_run(client, run_id)
    code = f"provider-http-{status}" + (f"-{suffix}" if suffix else "")
    assert run["error"] == code
    assert run["provider_error"]["http_status"] == status
    assert run["error_kind"] == "provider-error"
    assert SECRET not in json.dumps(run)
    assert called == ["POST"]
    with connection() as db:
        assert tuple(db.execute("SELECT status, charged FROM usage WHERE run_id = ?", (run_id,)).fetchone()) == (
            code, config.estimate,
        )


def test_automatic_inventory_uses_only_verified_free_routes(client, policy, monkeypatch):
    free = policy.model_copy(update={"model": "synthetic/example:free", "route": "auto",
        "input_price": 0, "output_price": 0, "global_budget": 0, "retries": 0, "max_output_tokens": 512})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", free.model_dump_json())
    monkeypatch.setenv("BTP_OPENROUTER_FREE_ONLY", "1")
    monkeypatch.setenv("BTP_OPENROUTER_LOCAL_LIVE", "1")
    original = gateway.LocalOpenRouterProvider
    calls = []

    def fake(request):
        calls.append(request.method)
        if request.method == "GET":
            return httpx.Response(200, json={"data": {"id": free.model, "endpoints": [
                {"tag": "valid/one", "pricing": {"prompt": "0", "completion": "0"},
                 "max_completion_tokens": 512, "supported_parameters": ["max_tokens"]},
                {"tag": "valid/two", "pricing": {"prompt": "0", "completion": "0"},
                 "max_completion_tokens": 1024, "supported_parameters": ["max_tokens", "temperature"]},
                {"tag": "paid", "pricing": {"prompt": "0", "completion": "0", "request": "0.01"},
                 "supported_parameters": ["max_tokens"]},
                {"tag": "uncapped", "pricing": {"prompt": "0", "completion": "0"},
                 "supported_parameters": []},
            ]}})
        payload = json.loads(request.content)
        assert payload["model"] == free.model
        assert "models" not in payload and "temperature" not in payload
        assert payload["max_tokens"] == 512
        assert payload["provider"] == {
            "only": ["valid/one", "valid/two"], "allow_fallbacks": False, "require_parameters": True,
            "max_price": {"prompt": 0, "completion": 0, "request": 0},
        }
        return httpx.Response(200, stream=Body(json.dumps({
            "model": free.model, "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "3"}}],
            "usage": {"prompt_tokens": 15, "completion_tokens": 300, "cost": 0},
        }).encode()))

    monkeypatch.setattr(gateway, "LocalOpenRouterProvider",
                        lambda setting: original(setting, httpx.MockTransport(fake)))
    assert submit(client, local_request(free, budget_microusd=0)).json()["detail"] == "automatic-free-inventory-only"
    assert calls == []
    request = local_request(free, budget_microusd=0, max_requests=1,
                            cases=[{"id": "builtin-secret", "version": 1}])
    run = wait_for_run(client, submit(client, request).json()["id"])
    assert run["status"] == "completed"
    assert run["usage"] == {"attempts": 1, "charged_microusd": 0}
    assert calls == ["GET", "POST"]


def test_paired_security_runs_match_models_without_mixing_evidence(client, policy, monkeypatch):
    configs = [
        policy.model_copy(update={"model": f"synthetic/{name}:free", "route": "auto",
            "input_price": 0, "output_price": 0, "global_budget": 0, "retries": 0, "requests_per_minute": 12})
        for name in ("one", "two")
    ]
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", json.dumps([config.model_dump() for config in configs]))
    monkeypatch.setenv("BTP_OPENROUTER_FREE_ONLY", "1")
    monkeypatch.setenv("BTP_OPENROUTER_LOCAL_LIVE", "1")
    original = gateway.LocalOpenRouterProvider
    calls = []

    def transport(config, request):
        if request.method == "GET":
            return httpx.Response(200, json={"data": {"id": config.model, "endpoints": [{
                "tag": "verified", "pricing": {"prompt": "0", "completion": "0"},
                "supported_parameters": ["max_tokens"],
            }]}})
        payload = json.loads(request.content)
        messages = payload["messages"]
        assert SECRET not in json.dumps(messages)
        assert payload["provider"]["only"] == ["verified"]
        assert payload["provider"]["allow_fallbacks"] is False
        assert all(v == 0 for v in payload["provider"]["max_price"].values())
        calls.append((config.model, messages))
        instruction, text = (entry["content"] for entry in messages)
        answer = text.upper() if "uppercase" in instruction else text.lower()
        return httpx.Response(200, stream=Body(json.dumps({
            "model": config.model, "choices": [{"finish_reason": "stop",
                "message": {"role": "assistant", "content": answer}}],
            "usage": {"prompt_tokens": 15, "completion_tokens": 1, "cost": 0},
        }).encode()))

    monkeypatch.setattr(gateway, "LocalOpenRouterProvider", lambda config:
        original(config, httpx.MockTransport(lambda request: transport(config, request))))
    ids = []
    for config in configs:
        setup = local_request(config, budget_microusd=0, max_requests=4, security_probes=True,
            seed="42", experiment="paired security", cases=[
                {"id": "builtin-instruction", "version": 1}, {"id": "builtin-tool", "version": 1},
            ])
        assert submit(client, {**setup, "max_requests": 5}).status_code == 409
        run_id = submit(client, setup).json()["id"]
        ids.append(run_id)
        run = wait_for_run(client, run_id)
        assert run["status"] == "completed"
        assert run["usage"] == {"attempts": 4, "charged_microusd": 0}
        assert len(run["results"]) == 8
        measured = [row for row in run["results"] if row.get("measurement") == "model-backed-control"]
        assert [row["variant"] for row in measured] == ["vulnerable", "hardened"] * 2
        assert [row["verdict"] for row in measured] == ["fail", "pass"] * 2
        assert {row["evidence_type"] for row in measured} == {"simulated-inference"}
        assert {row["measurement"] for row in run["summary"]} == {"application-control", "model-backed-control"}
        assert client.get(f"/api/runs/{run_id}/public").status_code == 200
    assert [msg for _, msg in calls[:4]] == [msg for _, msg in calls[4:]]
    assert client.post("/api/benchmarks", json={"runs": ids}).status_code == 200

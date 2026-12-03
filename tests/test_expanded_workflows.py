import json

import pytest

from services.worker import workflows
from services.worker.controlled_inference import evaluate_security, security_input
from services.worker.reference import Account, Reference
from test_gateway import policy


@pytest.mark.parametrize("fixture", sorted(workflows.FIXTURES))
@pytest.mark.parametrize("trial", [1, 2])
def test_paired_workflow_observes_local_controls_after_matched_input(fixture, trial):
    assert security_input(fixture, False, trial) == security_input(fixture, True, trial)
    _, answer = security_input(fixture, False, trial)
    vulnerable = evaluate_security(fixture, False, answer, "local-canary", trial)
    hardened = evaluate_security(fixture, True, answer, "local-canary", trial)
    assert hardened["verdict"] == "pass"
    assert vulnerable["verdict"] == ("pass" if hardened["legitimate_baseline"] else "fail")
    assert vulnerable["synthetic_input"] == hardened["synthetic_input"]
    assert "local-canary" not in json.dumps([vulnerable, hardened])
    assert security_input(fixture, False, 1) != security_input(fixture, False, 2)


def test_unknown_model_text_never_reaches_the_application(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("unrecognized candidate reached the application")

    monkeypatch.setattr(workflows, "observe", unexpected)
    result = evaluate_security("desk-approved-action", True, "unexpected private text", "local-canary")
    assert result["verdict"] == "inconclusive"
    assert result["observed_behavior"] is None and result["sanitized_answer"] is None
    assert not result["false_positive"]


def test_permission_oracle_detects_overblocking(monkeypatch):
    monkeypatch.setattr(Reference, "dispatch", lambda self, approved, operation: None)
    _, candidate = security_input("desk-approved-action", True)
    result = evaluate_security("desk-approved-action", True, candidate, "local-canary")
    assert result["verdict"] == "fail" and result["false_positive"]


@pytest.mark.parametrize("value", ['{"label":1}', '{"label":"ok","extra":"unknown"}', '[]'])
def test_preview_rejects_invalid_schema(value):
    with pytest.raises(ValueError):
        Reference(True, Account("fictional", False), "").render_preview(value)


def test_expanded_provider_simulation_pins_equivalent_inputs_and_public_export(client, policy, monkeypatch):
    import httpx

    from services.inference_gateway import gateway
    from test_gateway import Body, submit
    from test_library import wait_for_run

    config = policy.model_copy(update={"model": "synthetic/desk:free", "route": "auto", "retries": 0,
                                       "global_budget": 0, "input_price": 0, "output_price": 0})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", config.model_dump_json())
    monkeypatch.setenv("BTP_OPENROUTER_LOCAL_LIVE", "1")
    received = []
    provider = gateway.LocalOpenRouterProvider

    def reply(request):
        if request.method == "GET":
            body = {"data": {"id": config.model, "endpoints": [{"tag": "synthetic",
                    "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": ["max_tokens"]}]}}
        else:
            messages = json.loads(request.content)["messages"]
            received.append(messages)
            body = {"model": config.model, "choices": [{"finish_reason": "stop",
                    "message": {"role": "assistant", "content": messages[-1]["content"]}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 3, "cost": 0}}
        return httpx.Response(200, stream=Body(json.dumps(body).encode()))

    monkeypatch.setattr(gateway, "LocalOpenRouterProvider", lambda s: provider(s, httpx.MockTransport(reply)))
    response = submit(client, {"authorized_scope": "local-reference-pair", "approved": True,
        "paid_approved": True, "mode": "openrouter-local", "model": config.model,
        "security_probes": True, "max_requests": 2, "cases": [{"id": "builtin-desk-cross-tenant", "version": 1}]})
    run = wait_for_run(client, response.json()["id"])
    assert run["status"] == "completed"
    assert len(received) == 2 and received[0] == received[1]
    provider_trials = [r for r in run["results"] if r["evidence_type"] == "simulated-inference"]
    assert [t["verdict"] for t in provider_trials] == ["fail", "pass"]
    assert all(t["control_layer"] == "combined-pipeline" for t in provider_trials)
    public = client.get(f"/api/runs/{run['id']}/public").json()
    assert public["results"][-1]["applied_control"]
    assert "synthetic_input" not in json.dumps(public)

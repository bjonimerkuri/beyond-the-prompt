import json

import pytest
from httpx import Response

from services.inference_gateway import diagnostics, gateway
from test_gateway import SECRET, paid, policy, submit
from test_library import wait_for_run

MODEL = "recursive/flint-v1.1:free"


def completion():
    return {"model": MODEL, "choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": "3", "reasoning": None, "reasoning_details": None,
    }}], "system_fingerprint": None,
        "usage": {"prompt_tokens": 14, "completion_tokens": 1, "cost": 0.0,
                  "completion_tokens_details": None, "cost_details": None}}


def test_completed_answer_accepts_nullable_optional_fields_and_explicit_zero():
    response = completion()
    response["choices"][0]["message"]["reasoning"] = SECRET
    expected = gateway.Completion("3", 14, 1, 0, 17)
    assert gateway.decode(json.dumps(response), 17, MODEL) == expected


@pytest.mark.parametrize(("change", "code"), [
    (lambda r: r.update(model="different/private"), "model-mismatch"),
    (lambda r: r.update(choices=[]), "choices-shape"),
    (lambda r: r["choices"][0].update(finish_reason=None), "finish-missing"),
    (lambda r: r["choices"][0].update(finish_reason="length"), "finish-length"),
    (lambda r: r["choices"][0].update(finish_reason="content_filter"), "finish-incomplete"),
    (lambda r: r["choices"][0].update(finish_reason="tool_calls"), "finish-incomplete"),
    (lambda r: r["choices"][0]["message"].update(refusal=SECRET), "finish-incomplete"),
    (lambda r: r["choices"][0]["message"].update(content=None, reasoning=SECRET), "content-missing"),
    (lambda r: r["choices"][0]["message"].update(content=" "), "content-missing"),
    (lambda r: r["choices"][0]["message"].update(content=[{"text": SECRET}]), "content-invalid"),
    (lambda r: r.update(usage=None), "usage-missing"),
    (lambda r: r["usage"].pop("cost"), "cost-missing"),
    (lambda r: r["usage"].update(cost="0"), "cost-invalid"),
    (lambda r: r["usage"].update(prompt_tokens=None), "prompt-tokens"),
    (lambda r: r["usage"].update(completion_tokens=True), "completion-tokens"),
])
def test_incomplete_or_invalid_response_reports_only_fixed_diagnostic(change, code):
    response = completion()
    change(response)
    with pytest.raises(gateway.InvalidCompletion) as failed:
        gateway.decode(json.dumps(response), 17, MODEL)
    assert str(failed.value) == f"provider-response-invalid-{code}"
    diagnostic = diagnostics.describe(str(failed.value))
    assert diagnostic["http_status"] == 200
    assert SECRET not in json.dumps(diagnostic)
    assert "different/private" not in json.dumps(diagnostic)


def test_truncated_200_never_creates_a_successful_observation(client, policy, monkeypatch):
    from services.api.store import connection

    config = policy.model_copy(update={"retries": 0})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", config.model_dump_json())
    monkeypatch.setenv("BTP_OPENROUTER_LOCAL_LIVE", "1")
    model = gateway.LocalOpenRouterProvider

    def fake(request):
        response = completion()
        response["model"] = config.model
        response["choices"][0].update(finish_reason="length")
        response["choices"][0]["message"].update(content=None, reasoning=SECRET)
        return Response(200, json=response)

    import httpx
    from test_gateway import Body

    # Mirror the streamed HTTP transport used by the adapter.
    def transport(request):
        return Response(200, stream=Body(fake(request).content))

    monkeypatch.setattr(gateway, "LocalOpenRouterProvider",
                        lambda setting: model(setting, httpx.MockTransport(transport)))
    request = {**paid(config), "mode": "openrouter-local", "max_requests": 1}
    run_id = submit(client, request).json()["id"]
    run = wait_for_run(client, run_id)
    assert run["status"] == "failed" and run["progress"] == {"done": 2, "total": 3}
    assert run["provider_error"]["http_status"] == 200
    assert "completion limit was reached" in run["provider_error"]["message"]
    assert SECRET not in json.dumps(run)
    with connection() as db:
        assert tuple(db.execute("SELECT status, charged FROM usage WHERE run_id = ?", (run_id,)).fetchone()) == (
            "provider-response-invalid-finish-length", config.estimate,
        )

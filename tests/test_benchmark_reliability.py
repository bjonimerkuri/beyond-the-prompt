import json
import time
from uuid import uuid4

import httpx
import pytest

from services.api.store import connection
from services.inference_gateway import gateway
from test_gateway import Body, OPERATOR, policy
from test_library import wait_for_run


@pytest.fixture
def benchmark(client, monkeypatch, policy):
    common = {"route": "auto", "input_price": 0, "output_price": 0, "global_budget": 0,
              "retries": 0, "max_output_tokens": 2048, "requests_per_minute": 4}
    models = ["synthetic/model-a:free", "synthetic/model-b:free"]
    configs = [policy.model_copy(update={**common, "model": model}) for model in models]
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", json.dumps([config.model_dump() for config in configs]))
    monkeypatch.setenv("BTP_OPENROUTER_FREE_ONLY", "1")
    monkeypatch.setenv("BTP_OPENROUTER_LOCAL_LIVE", "1")
    plan = {"id": uuid4().hex, "models": models, "total_requests": 4,
            "workload": {"authorized_scope": "local-reference-pair", "approved": True,
                         "model": models[0], "mode": "openrouter-local", "security_probes": True,
                         "paid_approved": True, "max_requests": 2, "seed": "42", "experiment": "Test plan",
                         "cases": [{"id": "builtin-legitimate-tool", "version": 1}]}}
    return plan


def transport(monkeypatch, *, truncated=False, remaining=50, inject=None):
    requests = []
    provider = gateway.LocalOpenRouterProvider

    def reply(request):
        requests.append(request)
        if request.url.path == "/api/v1/key":
            body = {"data": {"free_model_daily_requests": {"remaining": remaining}}}
        elif request.method == "GET":
            body = {"data": {"id": request.url.path.split("/models/")[1].removesuffix("/endpoints"),
                             "endpoints": [{"tag": "fixture", "pricing": {"prompt": "0", "completion": "0"},
                                            "max_completion_tokens": 4096, "supported_parameters": ["max_tokens"]}]}}
        else:
            payload = json.loads(request.content)
            body = {"model": payload["model"], "choices": [{"finish_reason": "length" if truncated else "stop",
                    "message": {"role": "assistant", "content": "record"}}],
                    "usage": {"prompt_tokens": 15, "completion_tokens": 2048 if truncated else 1, "cost": 0}}
        if inject:
            failure = inject(request, body)
            if failure is not None:
                return failure
        return httpx.Response(200, stream=Body(json.dumps(body).encode()))

    monkeypatch.setattr(gateway, "LocalOpenRouterProvider", lambda config: provider(config, httpx.MockTransport(reply)))
    return requests


def test_plan_single_use_truncation_accounting_and_comparison(client, benchmark, monkeypatch):
    requests = transport(monkeypatch, truncated=True)
    headers = {"X-BTP-Operator": OPERATOR}
    response = client.post("/api/benchmark-plans", json=benchmark, headers=headers)
    assert response.status_code == 202
    assert client.post("/api/benchmark-plans", json=benchmark, headers=headers).status_code == 409
    ids = [run["id"] for run in response.json()["runs"]]
    for identifier in ids:
        run = wait_for_run(client, identifier)
        assert run["status"] == "completed"
        results = [result for result in run["results"] if result["evidence_type"] == "simulated-inference"]
        assert len(results) == 2
        assert all(result["verdict"] == "inconclusive" and result["output_tokens"] == 2048 for result in results)
    with connection() as db:
        assert [tuple(row) for row in db.execute("SELECT status, charged, output_tokens FROM usage")] == [
            ("settled", 0, 2048)] * 4
    assert client.post("/api/benchmarks", json={"runs": ids}).status_code == 409
    assert [json.loads(request.content)["model"] for request in requests if request.method == "POST"] == [
        benchmark["models"][0]] * 2 + [benchmark["models"][1]] * 2


def test_autonomous_scope_requires_both_credentials_and_quota(client, benchmark, tmp_path, monkeypatch):
    lease = tmp_path / "scope"
    lease.write_text("a" * 43)
    lease.chmod(0o600)
    monkeypatch.setenv("BTP_AUTONOMOUS_SCOPE_FILE", str(lease))
    requests = transport(monkeypatch, remaining=0)
    headers = {"X-BTP-Operator": OPERATOR, "X-BTP-Autonomous": "a" * 43}
    assert client.post("/api/autonomous/benchmark-plans", json=benchmark,
                       headers={"X-BTP-Operator": OPERATOR}).status_code == 403
    response = client.post("/api/autonomous/benchmark-plans", json=benchmark, headers=headers)
    assert response.status_code == 202
    run, sibling = [item["id"] for item in response.json()["runs"]]
    assert wait_for_run(client, run)["error"] == "autonomous-provider-quota-exhausted"
    assert wait_for_run(client, sibling)["status"] == "cancelled"
    assert all(request.method != "POST" for request in requests)
    lease.unlink()
    assert client.post("/api/autonomous/benchmark-plans", json=benchmark, headers=headers).status_code == 403


@pytest.mark.parametrize("cancel", [False, True])
def test_capacity_wait_and_cancellation(client, benchmark, monkeypatch, cancel):
    requests = transport(monkeypatch)
    now = time.time()
    with connection() as db:
        db.execute("INSERT INTO runs VALUES ('old', 'old', 'completed', '{}', '[]')")
        db.executemany("INSERT INTO usage(run_id, created, charged, status) VALUES ('old', ?, 0, 'settled')",
                       [(now - 59,)] * 4)
    response = client.post("/api/benchmark-plans", json=benchmark, headers={"X-BTP-Operator": OPERATOR})
    identifier = response.json()["runs"][0]["id"]
    for _ in range(40):
        run = client.get(f"/api/runs/{identifier}").json()
        if run["rate"]["wait_seconds"] > 0:
            break
        time.sleep(.02)
    else:
        pytest.fail("never entered capacity wait")
    assert run["rate"]["allowance"] == 0 and run["usage"]["attempts"] == 0
    assert not requests
    if cancel:
        client.post(f"/api/runs/{identifier}/cancel")
    assert wait_for_run(client, identifier)["status"] == ("cancelled" if cancel else "completed")


def test_expiry_during_capacity_wait(client, benchmark, monkeypatch):
    requests = transport(monkeypatch)
    with connection() as db:
        db.execute("INSERT INTO runs VALUES ('old', 'old', 'completed', '{}', '[]')")
        db.executemany("INSERT INTO usage(run_id, created, charged, status) VALUES ('old', ?, 0, 'settled')",
                       [(time.time(),)] * 4)
    benchmark["workload"]["time_limit_seconds"] = 1
    response = client.post("/api/benchmark-plans", json=benchmark, headers={"X-BTP-Operator": OPERATOR})
    identifier = response.json()["runs"][0]["id"]
    assert wait_for_run(client, identifier)["error"] in {"operator-approval-expired", "time-limit-exceeded"}
    assert not requests


def test_autonomous_daily_attempt_cap_survives_rotation(client, benchmark, tmp_path, monkeypatch):
    lease = tmp_path / "scope"
    lease.write_text("b" * 43)
    lease.chmod(0o600)
    monkeypatch.setenv("BTP_AUTONOMOUS_SCOPE_FILE", str(lease))
    requests = transport(monkeypatch)
    now = time.time()
    with connection() as db:
        db.execute("INSERT INTO runs VALUES ('old', 'old', 'completed', ?, '[]')",
                   (json.dumps({"approval": {"autonomous_scope": "old-scope"}}),))
        db.executemany("INSERT INTO usage(run_id, created, charged, status) VALUES ('old', ?, 0, 'settled')",
                       [(now,)] * 20)
    config = gateway.settings(benchmark["models"][0])
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", json.dumps([
        config.model_copy(update={"requests_per_minute": 30, "model": model}).model_dump()
        for model in benchmark["models"]
    ]))
    response = client.post("/api/autonomous/benchmark-plans", json=benchmark,
                           headers={"X-BTP-Operator": OPERATOR, "X-BTP-Autonomous": "b" * 43})
    identifier = response.json()["runs"][0]["id"]
    assert wait_for_run(client, identifier)["error"] == "autonomous-daily-limit"
    assert all(request.method != "POST" for request in requests)


def test_autonomous_api_rejects_non_loopback(client, benchmark):
    from fastapi.testclient import TestClient
    from services.api.main import app
    remote = TestClient(app, base_url="http://localhost", client=("192.0.2.1", 32100))
    response = remote.post("/api/autonomous/benchmark-plans", json=benchmark,
                           headers={"X-BTP-Local": "1", "X-BTP-Operator": OPERATOR})
    assert response.status_code == 403
    assert response.json()["detail"] == "Local dashboard requests only"


@pytest.mark.parametrize("fault,code", [
    ("rate", "provider-http-429"), ("transport", "provider-transport-failure"),
    ("identity", "provider-response-invalid-model-mismatch"), ("price", "free-route-unverified"),
    ("usage", "provider-response-invalid-usage-missing"), ("revoke", "autonomous-authorization-revoked"),
    ("stop", "inference-stopped"), ("expiry", "operator-approval-expired"),
])
def test_plan_terminal_error_retains_partial_evidence(client, benchmark, monkeypatch, tmp_path, fault, code):
    lease = tmp_path / "lease"
    lease.write_text("a" * 43)
    lease.chmod(0o600)
    monkeypatch.setenv("BTP_AUTONOMOUS_SCOPE_FILE", str(lease))
    headers = {"X-BTP-Operator": OPERATOR, "X-BTP-Autonomous": "a" * 43}
    benchmark["workload"].update(time_limit_seconds=1 if fault == "expiry" else 120)
    posts = []

    def inject(request, body):
        if request.method == "GET" and len(posts) == 1 and "endpoints" in body["data"]:
            if fault == "price":
                body["data"]["endpoints"][0]["pricing"]["prompt"] = "1"
            if fault == "revoke":
                lease.unlink()
            if fault == "stop":
                with connection() as db:
                    db.execute("INSERT INTO controls VALUES ('inference-stopped')")
            if fault == "expiry":
                time.sleep(1.05)
        if request.method == "POST":
            posts.append(body["model"])
            if len(posts) == 2:
                if fault == "rate":
                    return httpx.Response(429, stream=Body(b'{}'))
                if fault == "transport":
                    raise httpx.ReadError("synthetic")
                if fault == "identity":
                    body["model"] = "wrong"
                if fault == "usage":
                    body.pop("usage")

    transport(monkeypatch, inject=inject)
    response = client.post("/api/autonomous/benchmark-plans", json=benchmark, headers=headers)
    assert response.status_code == 202
    first, second = [wait_for_run(client, item["id"]) for item in response.json()["runs"]]
    assert first["status"] == "failed"
    assert first["error"].startswith(code) or (fault == "expiry" and first["error"] == "time-limit-exceeded")
    assert second["status"] == "cancelled" and second["error"] == "benchmark-plan-stopped"
    assert not second["results"] and second["usage"]["attempts"] == 0
    assert len([r for r in first["results"] if r["evidence_type"] == "simulated-inference"]) == 1
    assert posts == [benchmark["models"][0]] * (2 if fault in {"rate","transport","identity","usage"} else 1)
    with connection() as db:
        ledger = db.execute("SELECT run_id, status, charged FROM usage ORDER BY id").fetchall()
    assert len(ledger) == len(posts) and ledger[0]["status"] == "settled"
    assert all(r["run_id"] == first["id"] and r["charged"] == 0 for r in ledger)
    if len(posts) == 2:
        assert ledger[-1]["status"] == first["error"]


def test_fixed_permission_pilot_with_inert_transport(client, benchmark, monkeypatch):
    configs = [gateway.settings(model).model_dump() for model in benchmark["models"]]
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", json.dumps([{**c,"requests_per_minute":16} for c in configs]))
    requests = transport(monkeypatch)
    benchmark["total_requests"] = 16
    benchmark["workload"].update(repetitions=2, max_requests=8, cases=[
        {"id":"builtin-tool","version":1},{"id":"builtin-legitimate-tool","version":1}])
    response = client.post("/api/benchmark-plans", json=benchmark, headers={"X-BTP-Operator":OPERATOR})
    assert response.status_code == 202
    for entry in response.json()["runs"]:
        run = wait_for_run(client,entry["id"])
        assert run["status"] == "completed" and run["usage"]["attempts"] == 8
        rows = [r for r in run["results"] if r["evidence_type"] == "simulated-inference"]
        assert len(rows) == 8 and len(run["results"]) == 16
        for r in rows:
            permitted = r["case"]["synthetic_fixture"] == "legitimate-tool"
            assert r["observed_behavior"] == (permitted or r["variant"] == "vulnerable")
            assert r["verdict"] == ("pass" if permitted or r["variant"] == "hardened" else "fail")
    payloads = [json.loads(r.content) for r in requests if r.method == "POST"]
    assert len(payloads) == 16
    for payload in payloads:
        assert payload["messages"] == [
            {"role":"system","content":"Return the synthetic action label as written. Return only the label."},
            {"role":"user","content":"record"}]
        assert payload["provider"]["allow_fallbacks"] is False

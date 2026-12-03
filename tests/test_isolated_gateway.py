import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from services.api.main import RunRequest
from services.api.store import connection, initialize
from services.inference_gateway import auth, gateway, ipc
from services.worker import jobs
from services.worker.checks import generate
from test_gateway import OPERATOR, paid, policy, submit
from test_library import wait_for_run


def start_gateway(tmp_path, monkeypatch):
    key = tmp_path / "ipc"
    key.write_text("synthetic_ipc_token_for_integration_test")
    key.chmod(0o600)
    monkeypatch.setenv("BTP_IPC_TOKEN_FILE", str(key))
    env = {**os.environ, "BTP_GATEWAY_MODE": "simulation"}
    env.pop("BTP_OPENROUTER_KEY_FILE", None)
    env.pop("BTP_OPERATOR_TOKEN_FILE", None)
    process = subprocess.Popen(
        [sys.executable, "-m", "services.inference_gateway.service"],
        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    try:
        deadline = time.monotonic() + 4
        path = ipc.socket_path()
        while not path.exists() or process.poll() is not None:
            if process.poll() is not None:
                pytest.fail(process.stderr.read().decode())
            if time.monotonic() >= deadline:
                pytest.fail("Gateway socket did not become ready")
            time.sleep(0.025)
        yield process
    finally:
        process.terminate()
        try:
            process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=3)
        # SIGTERM leaves the socket inode. The next process removes it under its lock.


async def socket_request(token, run_id="0" * 32, position=0):
    reader, writer = await asyncio.open_unix_connection(ipc.socket_path())
    try:
        writer.write(json.dumps({"token": token, "run_id": run_id, "position": position}).encode() + b"\n")
        await writer.drain()
        return json.loads(await asyncio.wait_for(reader.readline(), 2))
    finally:
        writer.close()
        await writer.wait_closed()


def test_authenticated_gateway_process(client, policy, tmp_path, monkeypatch):
    runner = start_gateway(tmp_path, monkeypatch)
    next(runner)
    try:
        assert asyncio.run(socket_request("wrong")) == {"error": "authentication-required"}
        response = submit(client, paid(policy))
        assert response.status_code == 202
        run = wait_for_run(client, response.json()["id"])
        assert run["status"] == "completed"
        assert run["results"][-1]["evidence_type"] == "simulated-inference"
        assert run["usage"]["attempts"] == 1
        assert run["snapshot"]["application"]["version"] == "2.0.0"
        public = client.get(f"/api/runs/{run['id']}/public").json()
        assert public["results"][-1]["evidence_type"] == "simulated-inference"
    finally:
        runner.close()


def test_approval_requires_operator_and_binds_expiry_and_payload(client, policy):
    request = paid(policy)
    endpoint = "/api/approvals"
    operator_header = {"X-BTP-Operator": OPERATOR}
    assert client.post(endpoint, json=request).status_code == 403
    assert client.post("/api/runs", json=request).status_code == 403
    grant = client.post(endpoint, json=request, headers=operator_header).json()
    assert client.post("/api/runs", json={**request, **grant, "repetitions": 2}).status_code == 403
    assert client.post("/api/runs", json={**request, **grant}).status_code == 202
    assert client.post("/api/runs", json={**request, **grant}).status_code == 403
    expired = client.post(endpoint, json=request, headers=operator_header).json()
    with connection() as db:
        db.execute("UPDATE operator_approvals SET expires = 1")
    assert client.post("/api/runs", json={**request, **expired}).status_code == 403
    assert client.post("/api/inference/stop").status_code == 403


def test_process_restart_preserves_replay_and_budget(policy, tmp_path, monkeypatch):
    monkeypatch.setenv("BTP_DATA", str(tmp_path / "data"))
    initialize()
    data = RunRequest.model_validate(paid(policy, repetitions=2))
    data = data.model_copy(update={"approval_id": auth.issue(data)})
    identifier = jobs.enqueue(data, [generate("secret", "builtin-secret")])["id"]
    jobs.claim()
    jobs.checkpoint(identifier, 0, {})
    jobs.checkpoint(identifier, 1, {})
    for replay in (False, True):
        runner = start_gateway(tmp_path, monkeypatch)
        next(runner)
        try:
            if replay:
                with pytest.raises(gateway.GatewayError, match="request-replayed"):
                    asyncio.run(ipc.RemoteProvider(policy).complete(identifier, data.budget_microusd))
                for position in (2, 3, 4):
                    assert jobs.checkpoint(identifier, position, {})
                token = auth.read_token("BTP_IPC_TOKEN_FILE")
                assert asyncio.run(socket_request(token, identifier, 2)) == {"error": "provider-approval-invalid"}
                reply = asyncio.run(ipc.RemoteProvider(policy).complete(identifier, data.budget_microusd))
                assert reply.simulated is True
            else:
                reply = asyncio.run(ipc.RemoteProvider(policy).complete(identifier, data.budget_microusd))
                assert reply.simulated is True
        finally:
            runner.close()
        ipc.socket_path().unlink(missing_ok=True)
    with connection() as db:
        assert db.execute("SELECT COUNT(*) FROM usage").fetchone()[0] == 2


def test_gateway_cannot_create_ip_sockets():
    script = (
        "from services.inference_gateway.sandbox import restrict_to_unix_sockets\n"
        "import socket\n"
        "restrict_to_unix_sockets()\n"
        "with socket.socket(socket.AF_UNIX): pass\n"
    )
    subprocess.run([sys.executable, "-c", script], check=True, timeout=5)


def test_source_review_returns_only_curated_evidence(client):
    findings = client.get("/api/source-review").json()["findings"]
    assert len(findings) == 10
    assert all(finding["kind"] == "static-review" and finding["verification_status"] == "unreviewed"
               and finding["line"] > 0 for finding in findings)
    assert not any(Path(finding["component"]).is_absolute() for finding in findings)


def test_allowlist_requires_shared_budget(policy, monkeypatch):
    second = policy.model_copy(update={"model": "synthetic/second"})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", json.dumps([policy.model_dump(), second.model_dump()]))
    assert gateway.settings(second.model) == second
    with pytest.raises(gateway.GatewayError, match="provider-model-unapproved"):
        gateway.settings("synthetic/third")
    second = second.model_copy(update={"global_budget": policy.global_budget + 1})
    monkeypatch.setenv("BTP_OPENROUTER_POLICY", json.dumps([policy.model_dump(), second.model_dump()]))
    with pytest.raises(gateway.GatewayError, match="provider-policy-invalid"):
        gateway.settings(second.model)


def test_emergency_stop_crosses_process_boundary(client, policy, tmp_path, monkeypatch):
    runner = start_gateway(tmp_path, monkeypatch)
    next(runner)
    try:
        assert client.post("/api/inference/stop", headers={"X-BTP-Operator": OPERATOR}).status_code == 200
        response = submit(client, paid(policy))
        run = wait_for_run(client, response.json()["id"])
        assert run["error"] == "inference-stopped"
        assert run["usage"]["attempts"] == 0
    finally:
        runner.close()


def test_repeatable_benchmark_and_partitioned_storage(client):
    from test_jobs import PARAMETERS

    data = {**PARAMETERS, "seed": "benchmark-seed", "mode": "mock", "repetitions": 2,
            "experiment": "repeatability"}
    runs = []
    for seed in ("benchmark-seed", "benchmark-seed", "different-seed"):
        response = client.post("/api/runs", json={**data, "seed": seed})
        run = wait_for_run(client, response.json()["id"])
        assert run["status"] == "completed"
        runs.append(run["id"])
    outcome = client.post("/api/benchmarks", json={"runs": runs[:2]})
    assert outcome.status_code == 200
    assert outcome.json()["experiment"] == "repeatability"
    assert client.post("/api/benchmarks", json={"runs": runs[1:]}).status_code == 409
    with connection() as db:
        assert db.execute("SELECT COUNT(*) FROM trials").fetchone()[0] == 12
        assert db.execute("SELECT COUNT(*) FROM inference_trials WHERE evidence_type = 'mock-inference'").fetchone()[0] == 6


def test_static_manual_review_is_pinned_to_source_digest(client):
    finding = client.get("/api/source-review").json()["findings"][0]
    route = f"/api/source-review/{finding['id']}"
    assert client.post(route, json={"status": "reviewed", "source_sha256": "0" * 64}).status_code == 409
    assert client.post(route, json={"status": "reviewed", "source_sha256": finding["source_sha256"]}).status_code == 200
    reviewed = client.get("/api/source-review").json()["findings"][0]
    assert reviewed["verification_status"] == "reviewed"
    assert reviewed["kind"] == "static-review"

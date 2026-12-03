import asyncio
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from services.api import live_inventory
from services.inference_gateway import gateway, live
from services.inference_gateway.smoke import SmokePlan
from test_gateway import Body

TOKEN = "a" * 43
DIGEST = "b" * 64
KEY = "synthetic_provider_credential"


def make_plan():
    raw = json.loads(Path("research/protocols/live-inventory.disabled.json").read_text())
    now = datetime.now(timezone.utc)
    raw.update(
        configuration=gateway.Settings(
            model="synthetic/model", route="synthetic", input_price=1_000_000,
            output_price=1_000_000, global_budget=1100, retries=0,
            requests_per_minute=1, timeout_seconds=2,
        ).model_dump(),
        window_start=(now - timedelta(seconds=10)).isoformat(),
        window_end=(now + timedelta(seconds=60)).isoformat(), max_spend_microusd=1100,
    )
    return SmokePlan.model_validate_json(json.dumps(raw))


def deployment(api_uid):
    return live.Deployment(
        api_uid=api_uid, gateway_uid=12345, socket_gid=12346, address=ipaddress.IPv4Address("8.8.8.8"),
        proposal_sha256=DIGEST, release_sha256=DIGEST, grant_sha256=hashlib.sha256(TOKEN.encode()).hexdigest(),
    )


def message(**changes):
    return {"command": "run", "proposal": DIGEST, "grant": TOKEN, **changes}


async def exchange(path, request):
    reader, writer = await asyncio.open_unix_connection(path)
    try:
        writer.write(json.dumps(request).encode() + b"\n")
        await writer.drain()
        return json.loads(await asyncio.wait_for(reader.readline(), 3))
    finally:
        writer.close()
        await writer.wait_closed()


def make_ledger(tmp_path):
    tmp_path.chmod(0o700)
    return live.Ledger(tmp_path)


def response(config, text="3"):
    return {
        "model": config.model, "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 14, "completion_tokens": 2, "cost": 0.00001},
    }


def test_single_use_and_sanitized_ipc(tmp_path):
    ledger = make_ledger(tmp_path)
    plan = make_plan()
    calls = []

    def transport(request):
        calls.append(request)
        assert request.url == "https://8.8.8.8/api/v1/chat/completions"
        assert request.extensions["sni_hostname"] == request.headers["host"] == "openrouter.ai"
        assert request.headers["authorization"] == f"Bearer {KEY}"
        payload = json.loads(request.content)
        assert payload["provider"]["only"] == [plan.configuration.route]
        assert not payload["provider"]["allow_fallbacks"]
        assert payload["max_completion_tokens"] == 32
        assert KEY not in request.content.decode()
        return httpx.Response(200, stream=Body(json.dumps(response(plan.configuration, KEY)).encode()))

    async def fetch():
        return await live.request_inventory(plan.configuration, KEY, "8.8.8.8",
                                            transport=httpx.MockTransport(transport))

    async def scenario():
        service = live.LiveService(deployment(os.getuid()), plan, ledger, fetch, simulated=True)
        path = tmp_path / "sock"
        server = await asyncio.start_unix_server(service.handle, path)
        async with server:
            assert await exchange(path, message(grant="c" * 43)) == {"error": "approval-invalid"}
            assert await exchange(path, message(proposal="d" * 64)) == {"error": "approval-invalid"}
            assert await exchange(path, message(prompt="user input")) == {"error": "approval-invalid"}
            reply = await exchange(path, message())
            assert reply["evidence_type"] == "simulated-inference"
            assert not reply["matched"]
            assert KEY not in json.dumps(reply)
            # Reopen the persistent ledger to exercise restart behavior.
            service.ledger = live.Ledger(tmp_path)
            assert await exchange(path, message()) == {"error": "already-consumed"}

    asyncio.run(scenario())
    assert len(calls) == 1
    with ledger.connect() as db:
        assert db.execute("SELECT charged, outcome FROM attempt").fetchone() == (10, "settled")


def test_stop_cancels_and_keeps_reservation(tmp_path):
    ledger = make_ledger(tmp_path)
    plan = make_plan()

    async def scenario():
        entered = asyncio.Event()

        async def fetch():
            entered.set()
            await asyncio.sleep(30)

        service = live.LiveService(deployment(os.getuid()), plan, ledger, fetch, simulated=True)
        path = tmp_path / "sock"
        server = await asyncio.start_unix_server(service.handle, path)
        async with server:
            run = asyncio.create_task(exchange(path, message()))
            await asyncio.wait_for(entered.wait(), 2)
            assert await exchange(path, {"command": "stop"}) == {"stopped": True}
            assert await run == {"error": "cancelled"}
            service.ledger = live.Ledger(tmp_path)
            assert await exchange(path, message()) == {"error": "stopped"}

    asyncio.run(scenario())
    with ledger.connect() as db:
        assert db.execute("SELECT reserved, charged, outcome FROM attempt").fetchone() == (1056, None, "cancelled")


def test_refuses_unsafe_ledger_and_expired_plan(tmp_path):
    tmp_path.chmod(0o755)
    with pytest.raises(live.LiveError, match="unsafe-directory"):
        live.Ledger(tmp_path)
    ledger = make_ledger(tmp_path)
    plan = make_plan().model_copy(update={"window_end": datetime.now(timezone.utc) - timedelta(seconds=1)})
    with pytest.raises(live.LiveError, match="outside-window"):
        ledger.reserve(DIGEST, plan)
    ledger.path.chmod(0o644)
    with pytest.raises(live.LiveError, match="unsafe-ledger"):
        live.Ledger(tmp_path)


@pytest.mark.parametrize("status", [302, 429, 500])
def test_http_failure_performs_one_attempt_and_retains_budget(tmp_path, status):
    ledger = make_ledger(tmp_path)
    plan = make_plan()
    calls = []

    def transport(request):
        calls.append(request)
        return httpx.Response(status, headers={"Location": "https://example.invalid/"})

    async def fetch():
        return await live.request_inventory(plan.configuration, KEY, "8.8.8.8",
                                            transport=httpx.MockTransport(transport))

    async def scenario():
        service = live.LiveService(deployment(os.getuid()), plan, ledger, fetch, simulated=True)
        path = tmp_path / "sock"
        server = await asyncio.start_unix_server(service.handle, path)
        async with server:
            assert await exchange(path, message()) == {"error": "provider-http-error"}
            assert await exchange(path, message()) == {"error": "already-consumed"}

    asyncio.run(scenario())
    assert len(calls) == 1
    with ledger.connect() as db:
        assert db.execute("SELECT reserved, charged, outcome FROM attempt").fetchone() == (
            1056, None, "provider-http-error",
        )


@pytest.mark.parametrize(("name", "trust", "accepted"), [
    ("openrouter.ai", True, True),
    ("wrong.invalid", True, False),
    ("openrouter.ai", False, False),
])
def test_real_tls_stack_validates_certificate_and_original_hostname(tmp_path, name, trust, accepted):
    cert = tmp_path / "cert.pem"
    private = tmp_path / "key.pem"
    subprocess.run([
        "openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-days", "1",
        "-subj", f"/CN={name}", "-addext", f"subjectAltName=DNS:{name}",
        "-keyout", str(private), "-out", str(cert),
    ], check=True, capture_output=True)
    config = make_plan().configuration
    seen = []
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(cert, private)
    server_tls.set_servername_callback(lambda _, server_name, __: seen.append(server_name))

    async def listener(reader, writer):
        try:
            headers = await reader.readuntil(b"\r\n\r\n")
            assert b"host: openrouter.ai" in headers.lower()
            assert KEY.encode() in headers
            body = json.dumps(response(config)).encode()
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async def scenario():
        server = await asyncio.start_server(listener, "127.0.0.1", 0, ssl=server_tls)
        async with server:
            port = server.sockets[0].getsockname()[1]
            call = live.request_inventory(config, KEY, "127.0.0.1", cafile=cert if trust else None, port=port)
            if accepted:
                assert (await call).text == "3"
            else:
                with pytest.raises(live.LiveError, match="provider-transport-error"):
                    await call

    asyncio.run(scenario())
    assert seen == ["openrouter.ai"]


def test_research_record_requires_allowlisted_evidence(client):
    reply = {
        "evidence_type": "provider-inference", "proposal_sha256": DIGEST, "matched": True,
        "input_tokens": 14, "output_tokens": 1, "latency_ms": 25, "cost_microusd": 10,
    }
    with pytest.raises(live.LiveError):
        live_inventory.record({**reply, "credential": KEY}, DIGEST)
    with pytest.raises(live.LiveError):
        live_inventory.record({**reply, "evidence_type": "simulated-inference"}, DIGEST)
    run = live_inventory.record(reply, DIGEST)
    private = client.get(f"/api/runs/{run}").json()
    public = client.get(f"/api/runs/{run}/public").json()
    assert private["results"][0]["input_tokens"] == 14
    assert private["usage"] == {"attempts": 1, "charged_microusd": 10}
    assert public["results"][0]["evidence_type"] == "provider-inference"
    assert DIGEST not in json.dumps(public)


def test_real_cross_uid_peer_and_filesystem_boundary():
    probe = subprocess.run(["unshare", "-Ur", "--map-auto", "true"], capture_output=True)
    if probe.returncode:
        pytest.skip("Multiple mapped IDs in an unprivileged user namespace are unavailable")
    # Use /tmp directly so the two mapped users can traverse the common parent.
    import tempfile
    import textwrap

    with tempfile.TemporaryDirectory(prefix="btp-identities-") as path:
        root = Path(path)
        root.chmod(0o755)
        script = textwrap.dedent("""
            import asyncio, hashlib, ipaddress, json, os, socket, sys
            from datetime import datetime, timedelta, timezone
            from pathlib import Path
            from services.inference_gateway.gateway import Completion
            from services.inference_gateway.live import Deployment, Ledger, LiveService, peer_uid
            from services.inference_gateway.smoke import SmokePlan

            root = Path(sys.argv[1])
            # Some hosts permit the namespace but restrict namespaced chown.
            probe = root / "ownership-probe"
            probe.touch()
            try:
                os.chown(probe, 1, 3)
            except PermissionError:
                sys.exit(77)
            finally:
                probe.unlink()
            raw = json.loads(Path("research/protocols/live-inventory.disabled.json").read_text())
            for name, owner, mode in [('private', 1, 0o700), ('research', 2, 0o700), ('ipc', 1, 0o2750)]:
                item = root / name
                item.mkdir()
                os.chown(item, owner, 3)
                item.chmod(mode)
            private = root / 'private'
            key = private / 'provider-key'
            key.write_text('dummy-key')
            os.chown(key, 1, 1)
            key.chmod(0o400)
            path = root / 'ipc' / 'socket'
            ready_r, ready_w = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(ready_r)
                os.setgroups([])
                os.setgid(1)
                os.setuid(1)
                assert key.read_text() == 'dummy-key'
                assert not os.access(root / 'research', os.R_OK)
                ledger = Ledger(private)
                now = datetime.now(timezone.utc)
                token = "a" * 43
                digest = "b" * 64
                deployment = Deployment(api_uid=2, gateway_uid=1, socket_gid=3,
                    address=ipaddress.IPv4Address("8.8.8.8"), release_sha256=digest, proposal_sha256=digest,
                    grant_sha256=hashlib.sha256(token.encode()).hexdigest())
                raw.update(configuration={"model": "synthetic/model", "route": "synthetic",
                    "input_price": 1000000, "output_price": 1000000, "global_budget": 1100,
                    "retries": 0, "requests_per_minute": 1, "timeout_seconds": 2},
                    window_start=(now - timedelta(seconds=2)).isoformat(),
                    window_end=(now + timedelta(seconds=30)).isoformat(), max_spend_microusd=1100)
                plan = SmokePlan.model_validate_json(json.dumps(raw))
                async def fetch():
                    return Completion("3", 14, 1, 0, 1, simulated=True)
                async def serve():
                    gate = LiveService(deployment, plan, ledger, fetch)
                    server = await asyncio.start_unix_server(gate.handle, path)
                    path.chmod(0o660)
                    os.write(ready_w, b'1')
                    async with server:
                        await server.serve_forever()
                asyncio.run(serve())
                os._exit(0)
            try:
                os.close(ready_w)
                assert os.read(ready_r, 1) == b'1'
                for uid in (2, 4):
                    client = os.fork()
                    if client == 0:
                        os.setgroups([3])
                        os.setgid(uid)
                        os.setuid(uid)
                        assert not os.access(key, os.R_OK)
                        assert not os.access(private / 'accounting.sqlite3', os.R_OK)
                        with socket.socket(socket.AF_UNIX) as sock:
                            sock.connect(str(path))
                            assert peer_uid(sock) == 1
                            request = {"command": "run", "proposal": "b" * 64, "grant": "a" * 43}
                            try:
                                sock.sendall(json.dumps(request).encode() + bytes([10]))
                                reply = json.loads(sock.makefile("rb").readline())
                            except (BrokenPipeError, ConnectionResetError):
                                assert uid == 4
                                reply = {"error": "authentication-required"}
                            if uid == 2:
                                assert reply["matched"] is True
                                assert reply["evidence_type"] == "simulated-inference"
                                assert "dummy-key" not in json.dumps(reply)
                            else:
                                assert reply == {"error": "authentication-required"}
                        os._exit(0)
                    assert os.waitpid(client, 0)[1] == 0
            finally:
                os.kill(pid, 15)
                os.waitpid(pid, 0)
                import shutil
                for entry in root.iterdir():
                    shutil.rmtree(entry)
        """)
        result = subprocess.run(
            ["unshare", "-Ur", "--map-auto", sys.executable, "-c", script, path], timeout=10
        )
        if result.returncode == 77:
            pytest.skip("The host denies namespaced ownership changes needed for the cross-UID fixture")
        result.check_returncode()


def test_peer_id_gate_runs_before_grant_or_ledger(tmp_path):
    ledger = make_ledger(tmp_path)
    plan = make_plan()

    async def unexpected():
        pytest.fail("Unexpected provider attempt")

    async def scenario():
        service = live.LiveService(deployment(os.getuid() + 1), plan, ledger, unexpected, simulated=True)
        path = tmp_path / "sock"
        server = await asyncio.start_unix_server(service.handle, path)
        async with server:
            assert await exchange(path, message()) == {"error": "authentication-required"}
            assert await exchange(path, {"command": "stop"}) == {"error": "authentication-required"}

    asyncio.run(scenario())
    with ledger.connect() as db:
        assert db.execute("SELECT * FROM attempt").fetchall() == []
        assert db.execute("SELECT * FROM stop").fetchall() == []


def test_bootstrap_checks_identity_before_credential(monkeypatch):
    plan = make_plan()
    monkeypatch.setattr(live, "load_approval", lambda: (deployment(os.getuid()), plan, DIGEST))

    def unexpected():
        pytest.fail("Wrong process UID attempted to read a credential")

    monkeypatch.setattr(gateway, "credential", unexpected)
    with pytest.raises(live.LiveError, match="gateway-identity-required"):
        asyncio.run(live.serve())


def test_provider_cost_overrun_persists_stop(tmp_path):
    plan = make_plan()
    ledger = make_ledger(tmp_path)
    ledger.reserve(DIGEST, plan)
    with pytest.raises(live.LiveError, match="provider-exceeded-limits"):
        ledger.settle(gateway.Completion("3", 14, 1, 1101, 10), plan)
    with ledger.connect() as db:
        assert db.execute("SELECT charged, outcome FROM attempt").fetchone() == (1101, "overrun")
    with pytest.raises(live.LiveError, match="stopped"):
        live.Ledger(tmp_path).reserve(DIGEST, plan)

"""Separate, network-disabled gateway process for synthetic transport verification."""
import asyncio
import fcntl
import json
import os
import re
import sqlite3
import stat
import time
from contextlib import suppress
from dataclasses import asdict

import httpx

from services.api.store import connection, initialize, private_directory
from services.inference_gateway import auth, gateway, ipc
from services.inference_gateway.sandbox import restrict_to_unix_sockets


class SyntheticBody(httpx.AsyncByteStream):
    def __init__(self, body):
        self.body = body

    async def __aiter__(self):
        yield self.body


def simulate(request):
    if str(request.url) != gateway.DESTINATION:
        raise gateway.GatewayError("provider-unavailable")
    payload = json.loads(request.content)
    body = {
        "model": payload["model"], "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "3"}}],
        "usage": {"prompt_tokens": 14, "completion_tokens": 1, "cost": 0},
    }
    return httpx.Response(200, stream=SyntheticBody(json.dumps(body).encode()))


def claim_request(run_id, position):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT snapshot, status, done FROM runs JOIN jobs USING(id) WHERE id = ?", (run_id,),
        ).fetchone()
        if not row or row["status"] != "running":
            raise gateway.GatewayError("provider-approval-invalid")
        snapshot = json.loads(row["snapshot"])
        count = 2 * len(snapshot["cases"]) + 1
        if (snapshot["mode"] != "openrouter" or snapshot["scope"] != "local-reference-pair"
                or snapshot["paid_approved"] is not True
                or snapshot["approval"]["operator_attested"] is not True
                or position != row["done"] or position % count != count - 1
                or row["done"] >= count * snapshot["repetitions"]):
            raise gateway.GatewayError("provider-approval-invalid")
        if snapshot["approval"].get("expires", 0) <= time.time():
            raise gateway.GatewayError("operator-approval-expired")
        config = gateway.settings(snapshot["model_config"]["model"])
        if (config.model_dump() != snapshot["model_config"]
                or snapshot.get("gateway_code_sha256") != ipc.GATEWAY_CODE_DIGEST):
            raise gateway.GatewayError("provider-policy-changed")
        if not db.execute("INSERT OR IGNORE INTO gateway_calls VALUES (?, ?)", (run_id, position)).rowcount:
            raise gateway.GatewayError("request-replayed")
    return config, snapshot["budget_microusd"]


def check_running(run_id):
    with connection() as db:
        row = db.execute(
            "SELECT status, cancel, deadline, snapshot FROM runs JOIN jobs USING(id) WHERE id = ?", (run_id,),
        ).fetchone()
        stopped = db.execute("SELECT 1 FROM controls WHERE name = 'inference-stopped'").fetchone()
    if stopped or os.environ.get("BTP_OPENROUTER_STOP") == "1":
        raise gateway.GatewayError("inference-stopped")
    if not row or row["cancel"] or row["status"] != "running":
        raise gateway.GatewayError("cancelled")
    if time.time() >= row["deadline"]:
        raise gateway.GatewayError("time-limit-exceeded")
    if time.time() >= json.loads(row["snapshot"])["approval"].get("expires", 0):
        raise gateway.GatewayError("operator-approval-expired")


async def complete(run_id, position, reader):
    config, budget = await asyncio.to_thread(claim_request, run_id, position)
    provider = gateway.SimulatedOpenRouterProvider(
        config, httpx.MockTransport(simulate), key_reader=lambda: "synthetic-gateway-key",
    )
    inference = asyncio.create_task(provider.complete(run_id, budget))
    disconnect = asyncio.create_task(reader.read(1))
    try:
        while not inference.done():
            await asyncio.to_thread(check_running, run_id)
            await asyncio.wait({inference, disconnect}, timeout=0.05, return_when=asyncio.FIRST_COMPLETED)
            if disconnect.done():
                raise gateway.GatewayError("cancelled")
        usage = asdict(await inference)
        usage.update(text="3" if usage["text"].strip() == "3" else "", simulated=True)
        return usage
    finally:
        for task in (disconnect, inference):
            if not task.done():
                task.cancel()
            with suppress(asyncio.CancelledError, gateway.GatewayError, sqlite3.Error):
                await task


async def handle(reader, writer):
    try:
        async with asyncio.timeout(2):
            request = json.loads(await reader.readline())
        if not isinstance(request, dict) or set(request) != {"token", "run_id", "position"}:
            raise ValueError
        auth.authenticate("BTP_IPC_TOKEN_FILE", request["token"])
        run_id = request["run_id"]
        if not isinstance(run_id, str) or not re.fullmatch("[0-9a-f]{32}", run_id):
            raise ValueError
        position = request["position"]
        if type(position) is not int or not 0 <= position < 2010:
            raise ValueError
        reply = await complete(run_id, position, reader)
    except auth.AuthorizationError:
        reply = {"error": "authentication-required"}
    except gateway.GatewayError as exc:
        reply = {"error": str(exc) if str(exc) in ipc.ERRORS else "gateway-unavailable"}
    except (ValueError, TimeoutError, sqlite3.Error, RecursionError, OSError):
        reply = {"error": "gateway-unavailable"}
    try:
        writer.write(json.dumps(reply).encode() + b"\n")
        await writer.drain()
    except OSError:
        pass
    finally:
        writer.close()
        with suppress(OSError):
            await writer.wait_closed()


async def serve():
    path = ipc.socket_path()
    fd = os.open(private_directory() / "gateway.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            if not stat.S_ISSOCK(path.lstat().st_mode):
                raise RuntimeError("Invalid gateway socket path")
            path.unlink()
        except FileNotFoundError:
            pass
        server = await asyncio.start_unix_server(handle, path, limit=ipc.MAX_FRAME)
        path.chmod(0o600)
        try:
            async with server:
                await server.serve_forever()
        finally:
            path.unlink(missing_ok=True)
    finally:
        os.close(fd)


def main():
    mode = os.environ.get("BTP_GATEWAY_MODE", "simulation")
    os.umask(0o077)
    if mode == "live-inventory":
        from services.inference_gateway import live
        try:
            asyncio.run(live.serve())
        except (live.LiveError, ValueError, OSError, sqlite3.Error, gateway.GatewayError):
            raise SystemExit("Live inventory startup prerequisites failed") from None
        return
    if mode != "simulation":
        raise SystemExit("Unknown gateway mode")
    restrict_to_unix_sockets()
    auth.read_token("BTP_IPC_TOKEN_FILE")
    initialize()
    try:
        asyncio.run(serve())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

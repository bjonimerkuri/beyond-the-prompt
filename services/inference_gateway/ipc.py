"""Bounded authenticated Unix-socket client for the fixed inventory workload."""
import asyncio
import hashlib
import json
from pathlib import Path

from services.api.store import connection, private_directory
from services.inference_gateway import auth, diagnostics, gateway

MAX_FRAME = 2048
ERRORS = {
    "provider-unavailable", "provider-transport-failure", "provider-response-invalid",
    "budget-exhausted", "rate-limited", "inference-stopped", "estimate-exceeded",
    "provider-policy-changed", "provider-disabled", "provider-policy-invalid", "provider-model-unapproved",
    "operator-approval-expired", "provider-approval-invalid", "request-replayed",
    "time-limit-exceeded", "cancelled", "provider-credential-unavailable",
    "gateway-unavailable", "authentication-required",
}


def gateway_code_digest():
    modules = ("auth.py", "gateway.py", "ipc.py", "sandbox.py", "service.py")
    return hashlib.sha256(b"".join(
        hashlib.sha256(Path(__file__).with_name(name).read_bytes()).digest() for name in modules
    )).hexdigest()


GATEWAY_CODE_DIGEST = gateway_code_digest()


def current_position(run_id):
    with connection() as db:
        row = db.execute("SELECT done FROM jobs WHERE id = ?", (run_id,)).fetchone()
    if not row:
        raise gateway.GatewayError("provider-approval-invalid")
    return row["done"]


def socket_path():
    return private_directory() / "inference.sock"


class RemoteProvider:
    def __init__(self, config):
        self.config = config

    async def complete(self, run_id: str, budget: int) -> gateway.Completion:
        try:
            token = auth.read_token("BTP_IPC_TOKEN_FILE")
            position = await asyncio.to_thread(current_position, run_id)
            limit = (self.config.retries + 1) * (self.config.timeout_seconds + 1) + 3
            async with asyncio.timeout(limit):
                reader, writer = await asyncio.open_unix_connection(socket_path(), limit=MAX_FRAME)
                try:
                    writer.write(json.dumps({"token": token, "run_id": run_id, "position": position}).encode() + b"\n")
                    await writer.drain()
                    reply = json.loads(await reader.readline())
                finally:
                    writer.close()
                    await writer.wait_closed()
            if "error" in reply:
                code = reply["error"]
                raise gateway.GatewayError(code if code in ERRORS or diagnostics.describe(code) else "gateway-unavailable")
            if reply["text"] not in ("3", "") or reply["simulated"] is not True:
                raise ValueError
            for key in ("input_tokens", "output_tokens", "latency_ms", "cost_microusd"):
                if type(reply[key]) is not int or not 0 <= reply[key] <= 1_000_000_000:
                    raise ValueError
            return gateway.Completion(**reply)
        except (OSError, ValueError, TimeoutError, TypeError, KeyError, auth.AuthorizationError):
            raise gateway.GatewayError("gateway-unavailable") from None

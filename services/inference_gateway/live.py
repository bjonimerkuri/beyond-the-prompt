"""The gateway-owned, single-request live inventory service."""
import asyncio
import hashlib
import hmac
import ipaddress
import json
import os
import re
import socket
import sqlite3
import ssl
import stat
import struct
import time
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field, IPvAnyAddress

from services.inference_gateway import gateway
from services.inference_gateway.smoke import SmokePlan

CONFIG = Path("/etc/btp-live")
RUNTIME = Path("/run/btp-live")
STATE = Path("/var/lib/btp-live")
HOST = "openrouter.ai"
FRAME = 4096


class LiveError(Exception):
    """Fixed, non-sensitive failure code."""


class Deployment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    api_uid: int = Field(gt=0)
    gateway_uid: int = Field(gt=0)
    socket_gid: int = Field(gt=0)
    address: IPvAnyAddress
    grant_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    release_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    proposal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def read_checked(path, uid, forbidden, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_mode & forbidden:
            raise LiveError("unsafe-file")
        value = file.read(limit + 1)
        if len(value) > limit:
            raise LiveError("unsafe-file")
        return value


def check_directory(path, uid, forbidden):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_mode & forbidden:
        raise LiveError("unsafe-directory")


def release_digest():
    root = Path(__file__).resolve().parents[2]
    files = [
        root / "requirements-dev.txt", root / "deployment/btp-inventory-live.service",
        *(root / "services").rglob("*.py"), *(root / "deployment").glob("*.py"),
    ]
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(str(path.relative_to(root)).encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def load_approval(directory=CONFIG):
    check_directory(directory, 0, 0o022)
    raw = read_checked(directory / "deployment.json", 0, 0o022, FRAME)
    deployment = Deployment.model_validate_json(raw)
    if (deployment.gateway_uid == deployment.api_uid
            or not isinstance(deployment.address, ipaddress.IPv4Address)
            or not deployment.address.is_global or deployment.address.is_multicast):
        raise LiveError("invalid-deployment")
    if deployment.release_sha256 != release_digest():
        raise LiveError("release-mismatch")
    proposal = read_checked(directory / "proposal.json", 0, 0o022, 16384)
    if not hmac.compare_digest(hashlib.sha256(proposal).hexdigest(), deployment.proposal_sha256):
        raise LiveError("proposal-mismatch")
    plan = SmokePlan.model_validate_json(proposal)
    if plan.configuration is None:
        raise LiveError("proposal-unconfigured")
    return deployment, plan, hashlib.sha256(raw).hexdigest()


def peer_uid(sock):
    return struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]


class Ledger:
    def __init__(self, directory):
        self.directory = directory
        check_directory(directory, os.geteuid(), 0o077)
        self.path = directory / "accounting.sqlite3"
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise LiveError("unsafe-ledger")
        finally:
            os.close(fd)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS attempt (
                    slot INTEGER PRIMARY KEY CHECK (slot = 1),
                    proposal TEXT NOT NULL, reserved INTEGER NOT NULL,
                    charged INTEGER, outcome TEXT NOT NULL,
                    input_tokens INTEGER, output_tokens INTEGER
                );
                CREATE TABLE IF NOT EXISTS stop (slot INTEGER PRIMARY KEY CHECK (slot = 1));
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=1)
        try:
            with db:
                yield db
        finally:
            db.close()

    def reserve(self, digest, plan):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM stop").fetchone():
                raise LiveError("stopped")
            if not plan.window_open(datetime.now(timezone.utc)):
                raise LiveError("outside-window")
            if plan.configuration.estimate > plan.max_spend_microusd:
                raise LiveError("budget-exceeded")
            if not db.execute(
                "INSERT OR IGNORE INTO attempt VALUES (1, ?, ?, NULL, 'reserved', NULL, NULL)",
                (digest, plan.configuration.estimate),
            ).rowcount:
                raise LiveError("already-consumed")

    def stop(self):
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO stop VALUES (1)")

    def failure(self, outcome):
        with self.connect() as db:
            db.execute("UPDATE attempt SET outcome = ? WHERE outcome = 'reserved'", (outcome,))

    def settle(self, completion, plan):
        overrun = (completion.cost_microusd > plan.configuration.estimate
                   or completion.input_tokens > plan.max_input_tokens
                   or completion.output_tokens > plan.max_output_tokens)
        with self.connect() as db:
            if overrun:
                db.execute("INSERT OR IGNORE INTO stop VALUES (1)")
            db.execute("""UPDATE attempt SET charged = ?, outcome = ?, input_tokens = ?, output_tokens = ?
                          WHERE slot = 1""",
                       (completion.cost_microusd, "overrun" if overrun else "settled",
                        completion.input_tokens, completion.output_tokens))
        if overrun:
            raise LiveError("provider-exceeded-limits")


async def request_inventory(config, key, address, *, transport=None, cafile=None, port=443):
    """Pinned IP routing, original Host/SNI, no DNS, redirects or retries."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cafile or "/etc/ssl/certs/ca-certificates.crt")
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    injected = transport is not None
    if transport is None:
        transport = httpx.AsyncHTTPTransport(verify=context, trust_env=False, retries=0)
    endpoint = httpx.URL(gateway.DESTINATION).copy_with(host=str(address), port=port)
    started = time.monotonic()
    try:
        async with asyncio.timeout(config.timeout_seconds), httpx.AsyncClient(
            transport=transport, trust_env=False, follow_redirects=False, timeout=config.timeout_seconds,
        ) as client:
            async with client.stream(
                "POST", endpoint, json=gateway.inventory_payload(config),
                headers={"Host": HOST, "Authorization": f"Bearer {key}", "Accept-Encoding": "identity"},
                extensions={"sni_hostname": HOST},
            ) as response:
                if response.status_code != 200:
                    raise LiveError("provider-http-error")
                body = bytearray()
                async for chunk in response.aiter_raw():
                    if len(body) + len(chunk) > gateway.MAX_RESPONSE:
                        raise LiveError("provider-response-invalid")
                    body.extend(chunk)
                completion = gateway.decode(body, int((time.monotonic() - started) * 1000), config.model)
                return replace(completion, simulated=injected)
    except (httpx.HTTPError, TimeoutError):
        raise LiveError("provider-transport-error") from None
    except gateway.GatewayError:
        raise LiveError("provider-response-invalid") from None


class LiveService:
    def __init__(self, deployment, plan, ledger, fetch, *, simulated=False):
        self.deployment, self.plan, self.ledger, self.fetch = deployment, plan, ledger, fetch
        self.active = None
        self.simulated = simulated

    async def handle(self, reader, writer):
        reply = None
        try:
            if peer_uid(writer.get_extra_info("socket")) != self.deployment.api_uid:
                raise LiveError("authentication-required")
            async with asyncio.timeout(2):
                request = json.loads(await reader.readline())
            if request == {"command": "stop"}:
                self.ledger.stop()
                if self.active is not None:
                    self.active.cancel()
                reply = {"stopped": True}
            else:
                reply = await self.run(request, reader)
        except LiveError as exc:
            reply = {"error": str(exc)}
        except (OSError, sqlite3.Error, ValueError, TimeoutError, RecursionError):
            reply = {"error": "gateway-unavailable"}
        finally:
            if reply is not None and not writer.is_closing():
                with suppress(OSError):
                    writer.write(json.dumps(reply).encode() + b"\n")
                    await writer.drain()
            writer.close()
            with suppress(OSError):
                await writer.wait_closed()

    async def run(self, request, reader):
        if (not isinstance(request, dict) or set(request) != {"command", "proposal", "grant"}
                or request["command"] != "run"
                or request["proposal"] != self.deployment.proposal_sha256
                or not isinstance(request["grant"], str)
                or re.fullmatch(r"[A-Za-z0-9_-]{43}", request["grant"]) is None
                or not hmac.compare_digest(hashlib.sha256(request["grant"].encode()).hexdigest(),
                                           self.deployment.grant_sha256)):
            raise LiveError("approval-invalid")
        self.ledger.reserve(self.deployment.proposal_sha256, self.plan)
        task = asyncio.create_task(self.fetch())
        self.active = task
        close = asyncio.create_task(reader.read(1))
        try:
            await asyncio.wait({task, close}, return_when=asyncio.FIRST_COMPLETED)
            if close.done() or task.cancelled():
                raise LiveError("cancelled")
            completion = task.result()
            self.ledger.settle(completion, self.plan)
        except LiveError as exc:
            self.ledger.failure(str(exc))
            raise
        finally:
            self.active = None
            for pending in (task, close):
                pending.cancel()
                with suppress(asyncio.CancelledError, LiveError, OSError):
                    await pending
        return {
            "evidence_type": "simulated-inference" if self.simulated or completion.simulated else "provider-inference",
            "proposal_sha256": self.deployment.proposal_sha256,
            "matched": completion.text.strip() == "3",
            "input_tokens": completion.input_tokens, "output_tokens": completion.output_tokens,
            "cost_microusd": completion.cost_microusd, "latency_ms": completion.latency_ms,
        }


async def serve():
    deployment, plan, digest = load_approval()
    if os.getuid() != deployment.gateway_uid or os.geteuid() != deployment.gateway_uid:
        raise LiveError("gateway-identity-required")
    check_directory(RUNTIME, 0, 0o022)
    receipt = read_checked(RUNTIME / "egress-verified", 0, 0o022, FRAME).decode()
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    if receipt != f"{boot} {digest}\n":
        raise LiveError("egress-not-verified")
    ipc_dir = RUNTIME / "ipc"
    check_directory(ipc_dir, deployment.gateway_uid, 0o027)
    if ipc_dir.stat().st_gid != deployment.socket_gid:
        raise LiveError("unsafe-ipc-group")
    key = os.environ.get("BTP_OPENROUTER_KEY_FILE")
    if key != str(CONFIG / "provider-key"):
        raise LiveError("provider-credential-unavailable")
    info = (CONFIG / "provider-key").lstat()
    if stat.S_IMODE(info.st_mode) != 0o400:
        raise LiveError("provider-credential-unavailable")
    credential = gateway.credential()
    ledger = Ledger(STATE)

    async def fetch():
        return await request_inventory(plan.configuration, credential, deployment.address)

    service = LiveService(deployment, plan, ledger, fetch)
    path = ipc_dir / "inventory.sock"
    if path.exists() or path.is_symlink():
        raise LiveError("socket-already-exists")
    server = await asyncio.start_unix_server(service.handle, path, limit=FRAME)
    try:
        os.chmod(path, 0o660)
        async with server:
            await server.serve_forever()
    finally:
        path.unlink(missing_ok=True)

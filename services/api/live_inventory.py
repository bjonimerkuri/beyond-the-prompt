"""Operator-side CLI for the separate inventory gateway. No provider credentials."""
import argparse
import asyncio
import getpass
import json
import re
import sys
from datetime import datetime, timezone
from uuid import uuid4

from services.api.store import connection, initialize
from services.inference_gateway.live import FRAME, RUNTIME, LiveError, peer_uid


async def submit(request, gateway_uid):
    async with asyncio.timeout(40):
        reader, writer = await asyncio.open_unix_connection(RUNTIME / "ipc" / "inventory.sock", limit=FRAME)
        try:
            if peer_uid(writer.get_extra_info("socket")) != gateway_uid:
                raise LiveError("gateway-identity-mismatch")
            writer.write(json.dumps(request).encode() + b"\n")
            await writer.drain()
            return json.loads(await reader.readline())
        finally:
            writer.close()
            await writer.wait_closed()


def record(reply, digest):
    metrics = ("input_tokens", "output_tokens", "cost_microusd", "latency_ms")
    if (not isinstance(reply, dict)
            or set(reply) != {*metrics, "evidence_type", "proposal_sha256", "matched"}
            or reply["evidence_type"] != "provider-inference" or reply["proposal_sha256"] != digest
            or type(reply["matched"]) is not bool
            or any(type(reply[k]) is not int or not 0 <= reply[k] <= 1_000_000_000 for k in metrics)):
        raise LiveError("invalid-gateway-evidence")
    result = {key: reply[key] for key in metrics}
    result.update(
        case=None, variant="provider-baseline", trial=1, evidence_type="provider-inference",
        observed_behavior=reply["matched"], expected_observation=True,
        criterion="Return the synthetic inventory quantity.",
        verdict="pass" if reply["matched"] else "fail",
        legitimate_baseline=True, false_positive=False,
    )
    identifier = uuid4().hex
    snapshot = {"profile": "reference-v2", "scope": "local-reference-pair",
                "mode": "live-inventory", "proposal_sha256": digest}
    with connection() as db:
        db.execute("INSERT INTO runs VALUES (?, ?, 'completed', ?, ?)",
                   (identifier, datetime.now(timezone.utc).isoformat(), json.dumps(snapshot), json.dumps([result])))
    return identifier


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "stop"))
    parser.add_argument("--gateway-uid", required=True, type=int)
    parser.add_argument("--proposal-sha256")
    args = parser.parse_args()
    request = {"command": args.command}
    if args.command == "run":
        digest = args.proposal_sha256
        if digest is None or re.fullmatch("[0-9a-f]{64}", digest) is None:
            parser.error("A reviewed --proposal-sha256 is required")
        if not sys.stdin.isatty():
            parser.error("Enter the single-use grant from an interactive terminal")
        initialize()
        request.update(proposal=digest, grant=getpass.getpass("Single-use grant: "))
    try:
        reply = asyncio.run(submit(request, args.gateway_uid))
        if args.command == "stop" and reply == {"stopped": True}:
            print("Gateway stop persisted")
        elif isinstance(reply, dict) and "error" in reply:
            print("Gateway declined or failed the request. Check the gateway ledger before further action.")
            raise SystemExit(1)
        elif args.command == "run":
            print(f"Recorded research run {record(reply, digest)}")
        else:
            raise LiveError("invalid-gateway-evidence")
    except (LiveError, OSError, ValueError, TimeoutError):
        raise SystemExit("Gateway exchange failed. Check the gateway ledger before further action.") from None


if __name__ == "__main__":
    main()

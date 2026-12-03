"""Submit a fixed local benchmark plan using owner-only credentials."""
import argparse
import json
import os
from pathlib import Path

import httpx

from services.inference_gateway.auth import AuthorizationError, read_token

CONFIG = Path.home() / ".config" / "btp-local"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--execute", action="store_true", help="Authorize and queue the exact plan")
    args = parser.parse_args()
    plan = json.loads(args.plan.read_bytes())
    if not args.execute:
        print(json.dumps(plan, indent=2))
        return

    os.environ.setdefault("BTP_OPERATOR_TOKEN_FILE", str(CONFIG / "operator-token"))
    os.environ.setdefault("BTP_AUTONOMOUS_SCOPE_FILE", str(CONFIG / "autonomous-scope"))
    try:
        headers = {
            "X-BTP-Local": "1", "X-BTP-Operator": read_token("BTP_OPERATOR_TOKEN_FILE"),
            "X-BTP-Autonomous": read_token("BTP_AUTONOMOUS_SCOPE_FILE"),
        }
        with httpx.Client(trust_env=False, follow_redirects=False, timeout=10) as client:
            response = client.post("http://127.0.0.1:8000/api/autonomous/benchmark-plans", headers=headers, json=plan)
    except (AuthorizationError, httpx.HTTPError):
        raise SystemExit("Local benchmark authorization or connection unavailable") from None
    if response.status_code != 202:
        raise SystemExit(f"Local benchmark rejected (HTTP {response.status_code})")
    print(json.dumps(response.json()))


if __name__ == "__main__":
    main()

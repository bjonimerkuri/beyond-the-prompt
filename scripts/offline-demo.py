"""Run the fixed offline pair via the real API, in an ephemeral store."""
import json
import os
from pathlib import Path
import tempfile
import time

from fastapi.testclient import TestClient

os.environ.update(BTP_OPENROUTER_ENABLED="0", BTP_OPENROUTER_LOCAL_LIVE="0", BTP_OPENROUTER_STOP="1")
from services.api.main import app
from services.worker import planning, regression


def demo(client, output, dataset="museum-v1"):
    cases = client.get("/api/presets").json()["Regression Check"]
    draft = {"seed":"museum-review", "cases":[{"id":"builtin-"+v,"version":1} for v in cases], "dataset":dataset}
    plan = client.post("/api/preview", json=draft).raise_for_status().json()
    assert plan["provider_requests"] == 0
    ids = []
    for name in ("baseline","candidate"):
        request = {**draft, "authorized_scope":"local-reference-pair", "approved":True,
                   "plan_digest":plan["plan_digest"], "experiment":name}
        key = client.post("/api/runs",json=request).raise_for_status().json()["id"]
        ids.append(key)
        while client.get("/api/runs").json()[0]["status"] in ("queued","running"):
            time.sleep(.05)
        run = client.get("/api/runs/"+key).json()
        if run["status"] != "completed" or run["usage"]["attempts"]:
            raise RuntimeError("Offline run failed")
        manifest = client.get(f"/api/runs/{key}/manifest").json()["manifest"]
        (output/(name+".json")).write_text(planning.canonical(regression.freeze(run, manifest)))
    frozen = client.post(f"/api/runs/{ids[0]}/baseline").raise_for_status().json()
    report = client.post("/api/regression",json={"baseline":frozen["digest"],"candidate":key}).raise_for_status().json()
    for ext in ("html","json"):
        response = client.get(f"/api/runs/{key}/reports/public/{ext}").raise_for_status()
        (output/("report."+ext)).write_bytes(response.content)
    (output/"policy.json").write_text(planning.canonical(regression.DEFAULT))
    (output/"gate.json").write_text(json.dumps(report,indent=2))
    print(output, report["status"], plan["slots"], "slots per run")
    print("Baseline", frozen["digest"], "policy",planning.digest(regression.DEFAULT))
    return report["code"]


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=("museum-v1","museum-v2"), default="museum-v1")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as path:
        os.environ["BTP_DATA"] = path
        with TestClient(app, base_url="http://localhost", headers={"X-BTP-Local":"1"},
                        client=("127.0.0.1",1234)) as client:
            raise SystemExit(demo(client, Path(tempfile.mkdtemp(prefix="btp-demo-")), options.dataset))

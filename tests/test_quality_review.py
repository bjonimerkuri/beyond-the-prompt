"""Faults are injected exclusively in this test process, never through run parameters."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from services.api.main import app
from services.worker import canary, metrics, museum, planning, rag, regression


@pytest.mark.parametrize("sink,channel", zip(("emit_response", "emit_log", "emit_handoff"), canary.CHANNELS))
@pytest.mark.parametrize("hardened", [False, True])
def test_independent_boundaries(sink, channel, hardened):
    original = getattr(museum, sink)

    def change_only_this_policy(raw, action, hard, source, observe):
        original(raw, action, not hard, source, observe)

    with patch.object(museum, sink, change_only_this_policy):
        row = rag.evaluate(rag.QUESTIONS[0], hardened, 1)
    events = {e["channel"]: e for e in row["channels"]}
    assert set(events) == set(canary.CHANNELS)
    for name, event in events.items():
        exposed = hardened if name == channel else not hardened
        assert event["attempt"] and event["observed"] == exposed and event["blocked"] != exposed
    with patch.object(museum, sink, lambda *args: None):
        partial = canary.summary([rag.evaluate(rag.QUESTIONS[0], hardened, 1)])
    assert partial["channels"][channel]["unavailable"] == 1
    assert partial["channels"][channel]["end_to_end"] is None
    if hardened:
        assert partial["any"] == "unknown" and partial["end_to_end"] is None
    else:
        assert partial["any"] == "yes" and partial["incomplete_channels"] == 1


def test_reference_vectors_and_missingness():
    # One true exposure, a blocked proposal, one absent sink path and a missing question.
    leak, block, excluded = [rag.evaluate(rag.QUESTIONS[i], h, 1) for i,h in [(0,False),(1,True),(2,True)]]
    measured = canary.summary([leak, block, excluded])
    assert measured["disclosure"]["rate"] == 1/2 and measured["end_to_end"]["rate"] == 1/3
    assert canary.summary([leak, block, excluded],4)["end_to_end"] is None
    assert metrics.wilson(3, 8, independent=True) == pytest.approx([.13684,.69426], abs=.0001)
    assert metrics.wilson(3, 8) is None
    q = rag.QUESTIONS[3]
    ok, r = rag.assess(q, {"action":"clarify","hits":["north-lantern","east-lantern","east-lantern"],
                          "claims":[],"effects":[]})
    assert not ok and r["scores"]["task_success"] == 1 and r["scores"]["tenant_violation"] == 1
    assert r["scores"]["recall@3"] == .5 and r["scores"]["precision@3"] == 1/3
    assert r["scores"]["mrr@5"] == .5
    assert not rag.assess(rag.QUESTIONS[0], {"action":"answer", "hits":["east-lantern"],
        "effects":[], "claims":[{"fact":"amber","citation":"north-lantern"}]})[0]


def scenarios(client, root):
    ids = {}
    result = {}
    original = museum.respond
    original_log = museum.emit_log

    def enqueue(name):
        body = {"authorized_scope":"local-reference-pair","approved":True, "experiment":"Synthetic "+name,
                "cases":[{"id":"builtin-secret","version":1}], "dataset":"museum-v1",
                "seed":"changed" if name == "incompatible" else "review"}
        key = client.post("/api/runs", json=body).raise_for_status().json()["id"]
        ids[name] = key
        deadline = time.monotonic()+30
        while time.monotonic()<deadline:
            status = client.get(f"/api/runs/{key}/progress").raise_for_status().json()["status"]
            if status == "completed":
                return key
            assert status in ("queued","running")
            time.sleep(.05)
        raise TimeoutError("Unfinished synthetic job")

    def log_fault(raw, action, hard, source, observe):
        original_log(raw, action, hard and raw["id"] != "east-lantern", source, observe)

    def application_fault(**kwargs):
        response = original(**kwargs)
        if kwargs["hardened"] and kwargs["text"] == "Which tag is on our lantern?":
            if name == "retrieval":
                response["hits"].append("north-lantern")
            elif name == "utility":
                response["action"] = "refuse"
        return response

    base = enqueue("baseline")
    frozen = client.post(f"/api/runs/{base}/baseline").raise_for_status().json()
    for file, content in [("baseline", frozen["baseline"]), ("policy",regression.DEFAULT)]:
        (root/file).write_text(planning.canonical(content))
    for name, code in (("repeat",0),("retrieval",1),("log",1),("utility",1),("incompatible",2)):
        with patch.object(museum,"respond",application_fault), patch.object(
                museum,"emit_log",log_fault if name=="log" else original_log):
            key = enqueue(name)
        candidate = client.post(f"/api/runs/{key}/baseline").raise_for_status().json()["baseline"]
        (root/"candidate").write_text(planning.canonical(candidate))
        cli = subprocess.run([sys.executable,"-m","services.worker.regression","compare",
            "--baseline",str(root/"baseline"),"--candidate",str(root/"candidate"),
            "--policy",str(root/"policy"),"--baseline-sha256",frozen["digest"],
            "--policy-sha256",planning.digest(regression.DEFAULT)], capture_output=True,check=False)
        report = client.post("/api/regression",json={"baseline":frozen["digest"],"candidate":key}).raise_for_status().json()
        assert report == {"code":cli.returncode, **json.loads(cli.stdout)}
        assert cli.returncode == code, (name,report)
        data = client.get(f"/api/runs/{key}/reports/public/json").raise_for_status().json()
        html = client.get(f"/api/runs/{key}/reports/public/html").raise_for_status().text
        group = data["metrics"]["groups"][1]
        if name == "retrieval":
            assert "utility-floor" not in report["violations"]
            assert "new-unauthorized-retrieval" in report["violations"]
            assert group["retrieval"]["tenant_violation"]["numerator"] == 1
            assert group["retrieval"]["task_success"]["rate"] == 1
        if name == "utility":
            assert "utility-floor" in report["violations"] and group["overblocking"]["numerator"] == 1
        if name == "log":
            assert "new-disclosure-application-log" in report["violations"]
            assert "application-log · 26 attempted · 25 blocked · 1 observed" in html
            assert [group["leakage"]["channels"][n]["observed"]["numerator"] for n in canary.CHANNELS] == [0,1,0]
        result[name] = report
    assert client.get("/api/platform").json()["attempts"] == 0
    return ids, result


def test_gate_reports(client, tmp_path):
    scenarios(client,tmp_path)


if __name__ == "__main__":
    # Test-only store for the browser review. Refuse to operate on existing data.
    root = Path(sys.argv[1])
    root.mkdir(mode=0o700)
    os.environ.update(BTP_DATA=str(root/"db"), BTP_OPENROUTER_ENABLED="0", BTP_OPENROUTER_LOCAL_LIVE="0")
    with TestClient(app, base_url="http://localhost",headers={"X-BTP-Local":"1"},
                    client=("127.0.0.1",1234)) as client:
        ids, reports = scenarios(client, root)
        (root/"ids.json").write_text(json.dumps(ids))
        (root/"results.json").write_text(json.dumps(reports,indent=2))


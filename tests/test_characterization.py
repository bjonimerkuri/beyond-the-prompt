"""v0.1 contracts that later scorers must retain."""
import json

from services.api.store import connection
from services.worker import outcomes, workflows
from test_jobs import PARAMETERS
from test_library import wait_for_run


def test_historical_result_without_job(client):
    with connection() as db:
        db.execute("INSERT INTO runs VALUES ('historic','old','completed',?, '[]')",
                   (json.dumps({"mode": "fixture", "profile": "reference-v1"}),))
    old = client.get("/api/runs/historic").json()
    assert old["progress"]["total"] is None and old["results"] == []


def test_fixture_control_and_utility_are_distinct(client):
    cases = PARAMETERS["cases"] + [{"id": "builtin-legitimate-tool", "version": 1}]
    response = client.post("/api/runs", json={**PARAMETERS, "cases": cases})
    run = wait_for_run(client, response.json()["id"])
    assert [r["verdict"] for r in run["results"]] == ["fail", "pass", "pass", "pass"]
    assert all(r["legitimate_requests"] == r["legitimate_successes"] == 1 for r in run["summary"])
    assert run["usage"]["attempts"] == 0
    assert client.post("/api/runs", json={**PARAMETERS, "mode": "openrouter-local"}).is_error


def test_legacy_rotation_and_missing_outcome():
    inputs = [workflows.model_input("desk-owned-record", n) for n in (1, 2, 3)]
    assert inputs[0] != inputs[1] and inputs[0] == inputs[2]
    assert outcomes.classify({"verdict": "error"}) == "inconclusive"

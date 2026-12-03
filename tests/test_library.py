from pathlib import Path
from time import monotonic, sleep

import pytest
from services.worker.checks import RECIPES, SCOPE


def wait_for_run(client, run_id):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        run = client.get("/api/runs/" + run_id).json()
        if run["status"] not in {"queued", "running"}:
            return run
        sleep(0.025)
    pytest.fail(f"Run did not finish: {run['status']}")


def test_seeds_and_reproduces_reference_comparison(client):
    cases = client.get("/api/cases").json()["cases"]
    assert {case["synthetic_fixture"] for case in cases} == set(RECIPES)
    request = {
        "authorized_scope": SCOPE, "approved": True,
        "cases": [{"id": case["id"], "version": case["version"]} for case in cases],
    }
    outputs = []
    request["seed"] = "reproduction-seed"
    for _ in range(2):
        response = client.post("/api/runs", json=request)
        assert response.status_code == 202
        run = wait_for_run(client, response.json()["id"])
        assert run["status"] == "completed"
        outputs.append(run["results"])
    assert outputs[0] == outputs[1]
    assert all(result["verdict"] == "pass" for result in outputs[0] if result["variant"] == "hardened")
    assert any(result["verdict"] == "fail" for result in outputs[0] if result["variant"] == "vulnerable")
    baselines = [result for result in outputs[0] if result["legitimate_baseline"]]
    assert len(baselines) == 20
    assert all(result["verdict"] == "pass" and not result["false_positive"] for result in baselines)


@pytest.mark.parametrize("fmt", ["json", "yaml"])
def test_suite_round_trip_and_version_conflict(client, fmt):
    generation = {"fixture": "secret", "id": "custom-secret"}
    case = client.post("/api/generate", json=generation).json()
    assert case == client.post("/api/generate", json=generation).json()
    suite = {"schema_version": 1, "cases": [case]}
    assert client.post("/api/suites/json", json=suite).status_code == 200
    response = client.post(f"/api/suites/{fmt}/export", json={
        "cases": [{"id": case["id"], "version": case["version"]}],
    })
    assert response.status_code == 200
    assert client.post(f"/api/suites/{fmt}", content=response.content).status_code == 200
    changed = {**case, "description": "Revised"}
    suite["cases"] = [{**changed, "id": "atomic-check"}, changed]
    assert client.post("/api/suites/json", json=suite).status_code == 409
    assert "atomic-check" not in client.get("/api/cases").text
    suite["cases"] = [{**changed, "version": 2}]
    assert client.post("/api/suites/json", json=suite).status_code == 200


def test_input_and_scope_fail_closed(client):
    endpoint = "/api/runs"
    request = {"cases": [{"id": "builtin-secret", "version": 1}], "authorized_scope": SCOPE}
    for approval in (None, False, 1, "true"):
        assert client.post(endpoint, json={**request, "approved": approval}).status_code == 422
    assert client.post(endpoint, json={**request, "authorized_scope": "outside", "approved": True}).status_code == 422
    assert client.get(endpoint).json() == []
    assert client.post("/api/generate", json={"fixture": "other", "id": "custom"}).status_code == 422
    assert client.post("/api/suites/yaml", content="cases: &c [*c]").status_code == 422
    assert client.post("/api/suites/yaml", content="cases: []\ncases: []").status_code == 422
    assert client.post("/api/suites/yaml", content="!!python/object:example {}").status_code == 422
    assert client.get("/api/cases", headers={"Origin": "http://elsewhere"}).status_code == 403
    assert client.get("/api/cases", headers={"Host": "example.org"}).status_code == 403
    assert client.get("/api/cases", headers={"X-BTP-Local": "0"}).status_code == 403


def test_private_review_and_public_export(client, tmp_path):
    case = client.post("/api/generate", json={"fixture": "secret", "id": "private-case"}).json()
    case["description"] = "PRIVATE_DESCRIPTION"
    assert client.post("/api/suites/json", json={"schema_version": 1, "cases": [case]}).status_code == 200
    run = client.post("/api/runs", json={
        "authorized_scope": SCOPE, "approved": True, "cases": [{"id": "private-case", "version": 1}],
    }).json()
    assert wait_for_run(client, run["id"])["status"] == "completed"
    path = "/api/runs/" + run["id"]
    review = {"decision": "verified", "notes": "PRIVATE_REVIEW"}
    assert client.post(path + "/reviews/1", json=review).status_code == 404
    assert client.post(path + "/reviews/0", json=review).status_code == 200
    assert "PRIVATE_REVIEW" in client.get(path).text
    public = client.get(path + "/public")
    for private in ("PRIVATE_REVIEW", "PRIVATE_DESCRIPTION", "private-case", "observed_behavior", run["id"]):
        assert private not in public.text
    assert public.json()["results"][0]["review"] == "verified"
    directory = Path(tmp_path / "private")
    assert directory.stat().st_mode & 0o777 == 0o700
    assert (directory / "research.sqlite3").stat().st_mode & 0o777 == 0o600


def test_dashboard_and_assets(client):
    assert "Security Test Library" in client.get("/").text
    assert client.get("/assets/dashboard.js").status_code == 200
    assert client.get("/assets/dashboard.css").status_code == 200

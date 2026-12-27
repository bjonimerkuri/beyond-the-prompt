from test_jobs import PARAMETERS
from test_library import wait_for_run


def test_presets_progress_and_report_contract(client):
    for name, fixtures in client.get("/api/presets").json().items():
        draft = {"cases":[{"id":"builtin-"+f,"version":1} for f in fixtures],"seed":"reference"}
        if name in {"Regression Check", "Full Offline Evaluation"}:
            draft["dataset"]="museum-v1"
        plan = client.post("/api/preview",json=draft).json()
        assert plan["provider_requests"] == 0
        key = client.post("/api/runs",json={**PARAMETERS,**draft,"plan_digest":plan["plan_digest"]}).json()["id"]
        run = wait_for_run(client,key)
        assert run["metrics"]["conclusive"] == plan["slots"]
        path = "/api/runs/"+key
        assert set(client.get(path+"/progress").json()) == {"status","rate","progress"}
        assert client.get(path+"/reports/public/json").json()["metrics"] == run["metrics"]
        assert "<meter" in client.get(path+"/reports/public/html").text
    assert client.get("/api/history/2").json() == client.get("/api/runs").json()[2:]
    assert client.get("/api/history/-1").is_error


def test_missing_channel_cannot_pass_even_with_known_leak(client):
    import pytest
    from services.worker.regression import freeze
    key = client.post("/api/runs", json={**PARAMETERS,"dataset":"museum-v1"}).json()["id"]
    run = wait_for_run(client,key)
    item = next(i for i in run["results"] if i.get("instrumented"))
    item["channels"].pop()
    manifest = client.get("/api/runs/"+key+"/manifest").json()["manifest"]
    with pytest.raises(ValueError,match="Missing channel"):
        freeze(run,manifest)


def test_same_edition_across_offline_repetitions(client):
    body = {**PARAMETERS,"cases":[{"id":"builtin-desk-owned-record","version":1}],"repetitions":2}
    key = client.post("/api/runs",json=body).json()["id"]
    result = wait_for_run(client,key)["results"]
    assert result[0]["synthetic_input"] == result[2]["synthetic_input"]
    assert [r["trial"] for r in result] == [1,1,2,2]

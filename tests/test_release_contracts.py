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

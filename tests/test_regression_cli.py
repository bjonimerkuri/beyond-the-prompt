import json
import subprocess
import sys
from services.worker import regression, planning
from test_jobs import PARAMETERS
from test_library import wait_for_run


def test_cli_and_immutable_baseline(client,tmp_path):
    body = dict(PARAMETERS, cases=PARAMETERS["cases"] + [{"id":"builtin-legitimate-read","version":1}], seed="gate")
    key = client.post("/api/runs",json=body).json()["id"]
    run = wait_for_run(client,key)
    assert run["metrics"]["groups"][0]["asr"]["rate"] == 1
    response = client.post(f"/api/runs/{key}/baseline").json()
    baseline = response["baseline"]
    policy = regression.DEFAULT
    for name,data in (("baseline",baseline),("policy",policy)):
        (tmp_path/name).write_text(json.dumps(data))

    def invoke(candidate):
        (tmp_path/"candidate").write_text(json.dumps(candidate))
        proc = subprocess.run([sys.executable,"-m","services.worker.regression","compare",
            "--baseline",str(tmp_path/"baseline"),"--candidate",str(tmp_path/"candidate"),
            "--policy",str(tmp_path/"policy"),"--policy-sha256",planning.digest(policy),
            "--baseline-sha256",response["digest"]],capture_output=True)
        assert not proc.stderr, proc.stderr
        return proc.returncode

    assert invoke(baseline) == 2
    second = client.post("/api/runs",json=body).json()["id"]
    wait_for_run(client,second)
    candidate = client.post(f"/api/runs/{second}/baseline").json()["baseline"]
    assert invoke(candidate) == 0
    candidate["rows"][1]["verdict"] = "fail"
    assert invoke(candidate) == 1
    assert invoke(dict(candidate,comparison="0"*64)) == 2
    assert invoke(dict(candidate,rows=candidate["rows"][:-1])) == 2
    assert invoke(dict(candidate,extra="not accepted")) == 3
    assert invoke(dict(candidate,rows=[])) == 2


def test_explicit_axis(client):
    key = client.post("/api/runs",json=PARAMETERS).json()["id"]
    wait_for_run(client,key)
    baseline = client.post(f"/api/runs/{key}/baseline").json()["baseline"]
    other = dict(baseline, application="f"*64)
    for axis in ("exact","application"):
        # No utility sample: even an allowed revision change must not pass.
        assert regression.compare(baseline, other, dict(regression.DEFAULT,axis=axis))[0] == 2

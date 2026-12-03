import asyncio
import json
import sqlite3
import threading
import time

import pytest
from fastapi.testclient import TestClient

from services.api.main import RunRequest, app
from services.api.store import connection, initialize
from services.inference_gateway import gateway
from services.worker import jobs
from services.worker.checks import SCOPE, generate
from test_library import wait_for_run

PARAMETERS = {
    "authorized_scope": SCOPE, "approved": True,
    "cases": [{"id": "builtin-secret", "version": 1}],
}


def test_mock_run_progress_and_summary(client):
    response = client.post("/api/runs", json={**PARAMETERS, "mode": "mock", "repetitions": 3})
    assert response.status_code == 202
    run = wait_for_run(client, response.json()["id"])
    assert run["progress"] == {"done": 9, "total": 9}
    assert run["snapshot"]["model_config"] == {"model": "mock-inventory-v1"}
    assert [event["state"] for event in run["events"]] == ["queued", "running", "completed"]
    assert {(group["evidence_type"], group["sample_size"]) for group in run["summary"]} == {
        ("mock-inference", 3), ("deterministic-fixture", 3),
    }
    assert run["usage"] == {"attempts": 0, "charged_microusd": 0}


def test_remote_peer_denied_even_with_local_host(tmp_path, monkeypatch):
    monkeypatch.setenv("BTP_DATA", str(tmp_path / "private"))
    with TestClient(app, base_url="http://localhost", headers={"X-BTP-Local": "1"},
                    client=("192.0.2.8", 9000)) as browser:
        assert browser.get("/api/cases").status_code == 403


def test_resume_checkpoint_after_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("BTP_DATA", str(tmp_path / "private"))
    initialize()
    case = generate("secret", "builtin-secret")
    identifier = jobs.enqueue(RunRequest.model_validate(PARAMETERS), [case])["id"]
    assert jobs.claim()["id"] == identifier
    assert jobs.checkpoint(identifier, 0, {
        "case": case.model_dump(), "variant": "vulnerable", "verdict": "fail",
        "legitimate_baseline": False, "false_positive": False,
    })
    with TestClient(app, base_url="http://localhost", headers={"X-BTP-Local": "1"},
                    client=("127.0.0.1", 9000)) as browser:
        run = wait_for_run(browser, identifier)
        assert run["status"] == "completed"
        assert run["progress"] == {"done": 2, "total": 2}
        assert [event["state"] for event in run["events"]] == [
            "queued", "running", "queued", "running", "completed",
        ]
    with pytest.raises(sqlite3.IntegrityError), connection() as db:
        db.execute("UPDATE runs SET snapshot = '{}'")


def test_terminal_job_deadline_and_queued_cancel(tmp_path, monkeypatch):
    monkeypatch.setenv("BTP_DATA", str(tmp_path / "private"))
    initialize()
    case = generate("secret", "builtin-secret")
    data = RunRequest.model_validate(PARAMETERS)
    first = jobs.enqueue(data, [case])["id"]
    second = jobs.enqueue(data, [case])["id"]
    assert jobs.cancel(first) == "cancelled"
    with connection() as db:
        db.execute("UPDATE jobs SET deadline = ? WHERE id = ?", (time.time() - 1, second))
    asyncio.run(jobs.execute_job(jobs.claim()))
    with connection() as db:
        assert db.execute("SELECT error FROM jobs WHERE id = ?", (second,)).fetchone()[0] == "time-limit-exceeded"
        assert not db.execute("SELECT 1 FROM trials").fetchone()


def test_running_cancel_stops_in_flight_provider(client, monkeypatch):
    entered = threading.Event()
    stopped = threading.Event()

    async def complete(self, run_id, budget):
        entered.set()
        try:
            await asyncio.sleep(30)
        finally:
            stopped.set()

    monkeypatch.setattr(gateway.MockProvider, "complete", complete)
    run_id = client.post("/api/runs", json={**PARAMETERS, "mode": "mock"}).json()["id"]
    assert entered.wait(3)
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 200
    run = wait_for_run(client, run_id)
    assert run["status"] == "cancelled"
    assert stopped.is_set()
    assert run["progress"] == {"done": 2, "total": 3}
    assert client.get(f"/api/runs/{run_id}/public").status_code == 409


def test_checkpoint_failure_preserves_partial_progress(client, monkeypatch):
    checkpoint = jobs.checkpoint

    def fail(run_id, position, result):
        if position == 1:
            raise sqlite3.OperationalError("PRIVATE DB ERROR")
        return checkpoint(run_id, position, result)

    monkeypatch.setattr(jobs, "checkpoint", fail)
    identifier = client.post("/api/runs", json=PARAMETERS).json()["id"]
    run = wait_for_run(client, identifier)
    assert run["status"] == "failed"
    assert run["error"] == "storage-error"
    assert run["progress"]["done"] == 1
    assert "PRIVATE DB ERROR" not in json.dumps(run)


def test_second_worker_fails_closed(client):
    with pytest.raises(RuntimeError, match="already owns"):
        with jobs.worker_lock():
            pytest.fail("Second worker acquired the lock")


def test_incompatible_execution_profile_fails_without_trial(tmp_path, monkeypatch):
    monkeypatch.setenv("BTP_DATA", str(tmp_path / "private"))
    initialize()
    identifier = jobs.enqueue(
        RunRequest.model_validate(PARAMETERS), [generate("secret", "builtin-secret")],
    )["id"]
    monkeypatch.setattr(jobs, "CODE_DIGEST", "different")
    asyncio.run(jobs.execute_job(jobs.claim()))
    with connection() as db:
        state = db.execute("SELECT status, done, error FROM runs JOIN jobs USING(id) WHERE id = ?",
                           (identifier,)).fetchone()
    assert tuple(state) == ("failed", 0, "execution-profile-changed")


def test_legacy_evidence_and_review_survive_database_upgrade(tmp_path, monkeypatch):
    monkeypatch.setenv("BTP_DATA", str(tmp_path / "private"))
    case = generate("secret", "builtin-secret")
    with connection() as db:
        db.executescript("""
            CREATE TABLE cases (id TEXT, version INTEGER, body TEXT, PRIMARY KEY (id, version));
            CREATE TABLE runs (id TEXT PRIMARY KEY, created TEXT, status TEXT, snapshot TEXT, results TEXT);
            CREATE TABLE reviews (run_id TEXT, result_index INTEGER, created TEXT, decision TEXT, notes TEXT);
        """)
        db.execute("INSERT INTO cases VALUES (?, ?, ?)", (case.id, case.version,
                   json.dumps(case.model_dump(), sort_keys=True)))
        result = {
            "case": case.model_dump(), "variant": "vulnerable", "verdict": "fail",
            "legitimate_baseline": False, "false_positive": False,
        }
        snapshot = {"profile": "reference-v1", "scope": SCOPE, "cases": [case.model_dump()]}
        db.execute("INSERT INTO runs VALUES ('legacy', '2025-01-01', 'completed', ?, ?)",
                   (json.dumps(snapshot), json.dumps([result])))
        db.execute("INSERT INTO reviews VALUES ('legacy', 0, '2025-01-01', 'verified', 'private legacy note')")
    with TestClient(app, base_url="http://localhost", headers={"X-BTP-Local": "1"},
                    client=("127.0.0.1", 9000)) as browser:
        assert "private legacy note" in browser.get("/api/runs/legacy").text
        public = browser.get("/api/runs/legacy/public").json()
        assert public["execution_profile"] == "reference-v1"
        assert public["results"][0]["evidence_type"] == "legacy-fixture"
        assert "private legacy note" not in json.dumps(public)

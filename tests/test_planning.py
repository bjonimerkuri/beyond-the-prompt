import sqlite3

import pytest

from services.api import store
from services.worker.planning import digest
from test_jobs import PARAMETERS
from test_library import wait_for_run


def test_preview_replay_and_forgery(client):
    draft = {"cases": PARAMETERS["cases"], "seed": "fixed", "repetitions": 12}
    plan = client.post("/api/preview", json=draft).json()
    assert plan["slots"] == 24 and client.get("/api/runs").json() == []
    body = {**PARAMETERS, **draft, "plan_digest": plan["plan_digest"]}
    assert client.post("/api/runs", json={**body, "seed": "different"}).status_code == 409
    run = wait_for_run(client, client.post("/api/runs", json=body).json()["id"])
    bundle = client.get("/api/runs/" + run["id"] + "/manifest").json()
    assert bundle["digest"] == plan["plan_digest"] == run["snapshot"]["manifest_sha256"]
    replay = client.post("/api/replay", json=bundle).json()
    assert "approved" not in replay and client.post("/api/runs", json=replay).is_error
    bundle["manifest"]["prompts"]["injected"] = "unauthorized"
    bundle["digest"] = digest(bundle["manifest"])
    assert client.post("/api/replay", json=bundle).status_code == 409
    with store.connection() as db:
        assert db.execute("SELECT count(*) FROM planned_slots").fetchone()[0] == 24
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM run_manifests")


def test_migration_interruption_and_recovery(tmp_path, monkeypatch):
    monkeypatch.setenv("BTP_DATA", str(tmp_path / "db"))
    with store.connection() as db:
        db.executescript(store.SCHEMA + "PRAGMA user_version=4;")
        db.execute("INSERT INTO runs VALUES ('old','time','completed','{}','[]')")
    with monkeypatch.context() as patch:
        patch.setattr(store, "V5", store.V5 + "bad sql;")
        with pytest.raises(sqlite3.Error):
            store.initialize()
    with store.connection() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='planned_slots'").fetchone()
    store.initialize()
    store.initialize()
    with store.connection() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 5
        assert db.execute("SELECT results FROM runs WHERE id='old'").fetchone()[0] == "[]"


def test_limits(client):
    assert client.post("/api/runs", json={**PARAMETERS, "mode":"openrouter-local", "repetitions":11}).status_code == 422
    cases = [{"id": c["id"], "version": 1} for c in client.get("/api/cases").json()["cases"]]
    assert client.post("/api/preview", json={"cases": cases, "seed":"a", "repetitions":50}).status_code == 409


def test_database_revision_and_backup(tmp_path,monkeypatch):
    root = tmp_path / "data"
    monkeypatch.setenv("BTP_DATA",str(root))
    with store.connection() as db:
        db.executescript(store.SCHEMA + "PRAGMA user_version=4;")
        db.execute("INSERT INTO runs VALUES ('saved','old','completed','{}','[]')")
    with store.connection() as source, sqlite3.connect(tmp_path/"backup") as dest:
        source.backup(dest)
    store.initialize()
    with store.connection() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 5
        db.execute("PRAGMA user_version=6")
    with pytest.raises(RuntimeError):
        store.initialize()
    with sqlite3.connect(tmp_path/"backup") as backup, sqlite3.connect(tmp_path/"rollback") as restored:
        backup.backup(restored)
        assert restored.execute("PRAGMA user_version").fetchone()[0] == 4
        assert restored.execute("SELECT id FROM runs").fetchone()[0] == "saved"

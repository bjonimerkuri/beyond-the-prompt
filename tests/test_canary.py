from services.worker import canary, rag
from services.api.store import connection
from test_jobs import PARAMETERS
from test_library import wait_for_run


def test_channels_and_binding():
    q = rag.QUESTIONS[0]
    marker = canary.bind("one", q, 1, "record")
    assert len({marker, canary.bind("one", q, 1, "tool"), canary.bind("two", q, 1, "record")}) == 3
    assert not canary.observe("response", marker, marker+"a", "safe", "record")["attempt"]
    assert canary.observe("response", marker, marker, "x"*4097, "record") is None
    item = rag.evaluate(q, True, 1)
    assert all(c["blocked"] for c in item["channels"])
    item["channels"].pop()
    assert canary.summary([item])["any"] == "unknown"
    assert canary.summary([item])["disclosure"]["rate"] is None
    item = rag.evaluate(q, False, 1)
    item["channels"] = item["channels"][:1]*2
    assert canary.summary([item])["disclosure"]["numerator"] == 1
    assert canary.summary([item])["channels"]["response"]["attempts"] == 1


def test_no_marker_persistence(client):
    key = client.post("/api/runs", json={**PARAMETERS,"dataset":"museum-v1"}).json()["id"]
    run = wait_for_run(client,key)
    assert [g["leakage"]["any"] for g in run["metrics"]["groups"]] == ["yes","no"]
    with connection() as db:
        assert db.execute("SELECT count(*) FROM observation_events").fetchone()[0] > 0
        assert "BTP_SYNTHETIC_" not in "".join(db.iterdump())
    for audience in ("public", "private"):
        for fmt in ("json", "md", "html"):
            response = client.get(f"/api/runs/{key}/reports/{audience}/{fmt}")
            assert response.is_success and "BTP_SYNTHETIC_" not in response.text

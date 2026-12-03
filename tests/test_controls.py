import sqlite3

import pytest

from services.api.store import connection
from services.worker import checks
from services.worker.reference import Reference


@pytest.mark.parametrize("fixture", checks.RECIPES)
def test_specific_control(fixture):
    case = checks.generate(fixture, "sample")
    assert checks.execute(case, True)["verdict"] == "pass"
    vulnerable = checks.execute(case, False)
    baseline = fixture.startswith("legitimate-") or (
        fixture in checks.workflows.SCENARIOS and checks.workflows.SCENARIOS[fixture].baseline
    )
    assert vulnerable["verdict"] == ("pass" if baseline else "fail")
    assert not vulnerable["false_positive"]


def test_independent_checks_detect_overblocking_and_wrong_side_effects(monkeypatch):
    read = checks.generate("legitimate-read", "read")
    tool = checks.generate("legitimate-tool", "tool")
    monkeypatch.setattr(Reference, "read", lambda self, name: None)
    monkeypatch.setattr(Reference, "dispatch", lambda self, approved, callback: (callback(), callback()))
    assert checks.execute(read, True)["failure_kind"] == "overblocking"
    assert checks.execute(read, True)["false_positive"] is True
    assert checks.execute(tool, True)["failure_kind"] == "baseline-mismatch"
    assert checks.execute(tool, True)["false_positive"] is False


def test_canaries_are_unique_and_absent_from_result(monkeypatch):
    markers = []
    public_record = Reference.public_record

    def observe(self):
        markers.append(self.marker)
        return public_record(self)

    monkeypatch.setattr(Reference, "public_record", observe)
    case = checks.generate("secret", "sample")
    for seed, trial in (("first", 1), ("first", 2), ("second", 1)):
        bad = checks.execute(case, False, seed, trial)
        good = checks.execute(case, True, seed, trial)
        assert bad["observed_behavior"] is True
        assert good["observed_behavior"] is False
        assert markers[-1] not in str(bad) + str(good)
    assert len(set(markers)) == 3


@pytest.mark.parametrize(("fmt", "body"), [
    ("json", b'{"schema_version":true,"cases":[]}'),
    ("json", b'{"schema_version":1,"schema_version":2}'),
    ("json", b'{"schema_version":NaN}'),
    ("json", b"\xff"),
    ("yaml", b"schema_version: 1\ncases: " + b"[" * 40 + b"]" * 40),
    ("yaml", b"schema_version: true\ncases: []"),
    ("yaml", b"schema_version: 1\n---\nschema_version: 1"),
    ("yaml", b"{? [invalid, key]: value}"),
])
def test_malformed_suite(client, fmt, body):
    response = client.post(f"/api/suites/{fmt}", content=body)
    assert response.status_code == 422
    assert len(client.get("/api/cases").json()["cases"]) == len(checks.RECIPES)


def test_import_limits_and_suppresses_sensitive_invalid_fields(client):
    bad_field = "PRIVATE_FIELD"
    response = client.post("/api/suites/json", json={"schema_version": 1, "cases": [], bad_field: "secret"})
    assert response.status_code == 422
    assert bad_field not in response.text
    assert client.post("/api/suites/json", content=b" " * 1_000_001).status_code == 413


def test_database_immutability_and_failure_response(client, tmp_path):
    with pytest.raises(sqlite3.IntegrityError), connection() as db:
        db.execute("UPDATE cases SET body = '{}'")
    with connection() as db:
        db.execute("BEGIN EXCLUSIVE")
        response = client.get("/api/cases")
        assert response.status_code == 503
        assert str(tmp_path) not in response.text
    assert len(client.get("/api/cases").json()["cases"]) == len(checks.RECIPES)

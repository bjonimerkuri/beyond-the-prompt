import json

from test_library import wait_for_run


def test_registration_is_immutable_metadata_and_cannot_authorize_execution(client):
    record = {"id": "fictional-catalog", "name": "Fictional catalog", "repository_url": "https://example.invalid/catalog",
              "pinned_commit": "a" * 40, "license": "MIT", "architecture": "Synthetic test metadata",
              "authorized_scope": "Fictional test declaration"}
    assert client.post("/api/applications", json={**record, "repository_url": "https://user:pass@example.invalid/catalog"}).status_code == 422
    assert client.post("/api/applications", json={**record, "pinned_commit": "main"}).status_code == 422
    assert client.post("/api/applications", json=record).json()["execution"] == "registration only"
    assert client.post("/api/applications", json=record).status_code == 409
    assert client.get("/api/runs").json() == []


def test_review_dossier_requires_evidence_and_exports_only_sanitized_fields(client):
    request = {"authorized_scope": "local-reference-pair", "approved": True, "mode": "fixture", "seed": "42",
               "cases": [{"id": f"builtin-{case}", "version": 1} for case in ("desk-cross-tenant", "desk-owned-record")]}
    original, retest = [wait_for_run(client, client.post("/api/runs", json=request).json()["id"]) for _ in range(2)]
    payload = {"source_id": "tenant-policy", "original": original["id"], "retest": retest["id"],
               "severity_justification": "PRIVATE scoped impact rationale", "limitations": "PRIVATE case notes"}
    assert client.post("/api/research-findings", json=payload).status_code == 409
    source = next(item for item in client.get("/api/source-review").json()["findings"] if item["id"] == "tenant-policy")
    assert client.post("/api/source-review/tenant-policy", json={"source_sha256": source["source_sha256"],
                                                               "status": "reviewed"}).status_code == 200
    assert client.post(f"/api/runs/{original['id']}/reviews/0", json={"decision": "verified", "notes": "PRIVATE notes"}).status_code == 200
    assert client.post("/api/research-findings", json=payload).status_code == 409
    assert client.post("/api/retests", json={"original": original["id"], "retest": retest["id"]}).status_code == 200
    response = client.post("/api/research-findings", json=payload)
    assert response.status_code == 201
    finding = response.json()
    assert len(finding["before"]) == len(finding["after"]) == 4
    assert "PRIVATE" in client.get(f"/api/runs/{original['id']}/reports/private/json").text
    public = client.get(f"/api/research-findings/{finding['id']}/disclosure").json()
    assert "PRIVATE" not in json.dumps(public)
    assert original["id"] not in json.dumps(public)
    index = client.get("/api/research-findings/presentation").json()
    assert index == [{"id": finding["id"], "application": finding["application"], "fixture": finding["fixture"]}]

import pytest

from test_jobs import PARAMETERS
from test_library import wait_for_run


def run_fixture(client, seed="reports-test"):
    response = client.post("/api/runs", json={**PARAMETERS, "seed": seed})
    assert response.status_code == 202
    identifier = response.json()["id"]
    assert wait_for_run(client, identifier)["status"] == "completed"
    return identifier


@pytest.mark.parametrize("fmt", ("md", "json", "html"))
def test_reports_use_public_projection_and_inert_private_markup(client, fmt):
    identifier = run_fixture(client)
    note = "<script>PRIVATE_UNPUBLISHED</script>"
    assert client.post(f"/api/runs/{identifier}/reviews/0", json={
        "decision": "verified", "notes": note,
    }).status_code == 200
    path = f"/api/runs/{identifier}/reports"
    public = client.get(f"{path}/public/{fmt}")
    private = client.get(f"{path}/private/{fmt}")
    assert public.status_code == private.status_code == 200
    assert "PRIVATE_UNPUBLISHED" not in public.text
    assert identifier not in public.text
    assert "deterministic-fixture" in public.text
    assert "PRIVATE_UNPUBLISHED" in private.text
    assert "synthetic canary" in public.text
    assert "attachment" in private.headers["content-disposition"]
    if fmt == "html":
        assert note not in private.text
        assert "&lt;script&gt;PRIVATE_UNPUBLISHED&lt;/script&gt;" in private.text


def test_retest_requires_compatible_distinct_completed_runs(client):
    first, second = run_fixture(client), run_fixture(client)
    different = run_fixture(client, "different-seed")
    for invalid in (first, different):
        assert client.post("/api/retests", json={"original": first, "retest": invalid}).status_code == 409
    pair = {"original": first, "retest": second}
    for _ in range(2):
        assert client.post("/api/retests", json=pair).status_code == 200
    assert len(client.get("/api/retests").json()) == 1
    assert second in client.get(f"/api/runs/{first}/reports/private/json").text
    assert second not in client.get(f"/api/runs/{first}/reports/public/json").text


def test_platform_status_never_includes_credentials(client, monkeypatch):
    monkeypatch.setenv("BTP_OPENROUTER_KEY_FILE", "/private/path/credential-name")
    monkeypatch.setenv("BTP_OPERATOR_TOKEN_FILE", "/private/path/operator-token")
    settings = client.get("/api/platform")
    assert settings.status_code == 200
    assert settings.json()["live_enabled"] is False
    assert "/private/path" not in settings.text


def test_markdown_cells_keep_authored_links_and_line_breaks_inert():
    from services.api.reports import render_report

    authored = "![fixture](https://example.test/image)\r\nsecond | cell"
    report, _ = render_report({"results": [
        {"variant": "hardened", "verdict": "pass", "criterion": authored},
    ]}, "public", "md")
    cell_row = report.split("## Report data")[0]
    assert "![fixture]" not in cell_row
    assert "https://" not in cell_row
    assert "&#33;&#91;fixture&#93;&#40;https&#58;&#47;&#47;example&#46;test&#47;image&#41; second &#124; cell" in cell_row

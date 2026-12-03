import pytest
from fastapi.testclient import TestClient

from services.api.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BTP_DATA", str(tmp_path / "private"))
    monkeypatch.delenv("BTP_OPENROUTER_ENABLED", raising=False)
    monkeypatch.delenv("BTP_OPENROUTER_LOCAL_LIVE", raising=False)
    with TestClient(app, base_url="http://localhost", headers={"X-BTP-Local": "1"},
                    client=("127.0.0.1", 32100)) as browser:
        yield browser

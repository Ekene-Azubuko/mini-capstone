from fastapi.testclient import TestClient

from app.main import app


def test_console_serves_index() -> None:
    client = TestClient(app)

    response = client.get("/console")

    assert response.status_code == 200
    assert "Voice Profile Console" in response.text


def test_console_serves_assets() -> None:
    client = TestClient(app)

    response = client.get("/console/assets/app.js")

    assert response.status_code == 200
    assert "loadLiveStatus" in response.text

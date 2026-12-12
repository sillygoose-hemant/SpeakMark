from fastapi.testclient import TestClient

from app.main import create_app


def test_health_reports_ok_and_locales():
    client = TestClient(create_app())
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["locales"] == ["en-GB", "en-US", "en-IN", "de-DE"]

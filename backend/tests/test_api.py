import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.auth import new_invite
from app.config import get_settings
from app.db import UserData, engine
from app.main import create_app


@pytest.fixture
def mock_client(monkeypatch):
    monkeypatch.setenv("SPEAKMARK_MOCK", "1")
    get_settings.cache_clear()
    return TestClient(create_app())


def test_profile_roundtrip_is_encrypted_at_rest(mock_client):
    prof = mock_client.get("/api/profile").json()
    assert prof["preferred_name"] == "Maria"  # demo profile in mock mode
    prof["facts"] = [{"label": "Card ending", "value": "9911", "sensitive": True}]
    assert mock_client.put("/api/profile", json=prof).status_code == 200
    assert mock_client.get("/api/profile").json()["facts"][0]["value"] == "9911"
    with Session(engine()) as db:
        row = db.get(UserData, "local")
        assert row is not None and b"9911" not in row.profile_enc


def test_introductions_default_from_profile_and_save(mock_client):
    intros = mock_client.get("/api/introductions?locale=en-GB").json()
    assert intros["standard"].startswith("Hi, I'm Maria. My speech is affected by a stroke")
    assert "doesn't record" in intros["standard"]
    de = mock_client.get("/api/introductions?locale=de-DE").json()
    assert "nimmt nichts auf" in de["standard"]
    body = {**intros, "short": "Hi, I'm Maria. My phone talks for me."}
    mock_client.put("/api/introductions", json=body)
    assert mock_client.get("/api/introductions").json()["short"].endswith("talks for me.")


def test_starters_endpoint_for_each_locale(mock_client):
    for loc in ["en-GB", "en-US", "en-IN", "de-DE"]:
        data = mock_client.get(f"/api/starters?locale={loc}&mode=people").json()
        assert len(data["starters"]) == 4


def test_auth_required_without_mock(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setenv("SPEAKMARK_COOKIE_SECURE", "0")
    get_settings.cache_clear()
    client = TestClient(create_app())
    assert client.get("/api/profile").status_code == 401
    with Session(engine()) as db:
        code = new_invite(db, "tom@example.com")
    bad = client.post("/api/auth/login", json={"email": "tom@example.com", "passcode": "secret12"})
    assert bad.status_code == 401
    ok = client.post(
        "/api/auth/login",
        json={"email": "Tom@example.com", "passcode": "secret12", "invite_code": code},
    )
    assert ok.status_code == 200
    assert client.get("/api/profile").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/profile").status_code == 401
    again = client.post(
        "/api/auth/login", json={"email": "tom@example.com", "passcode": "secret12"}
    )
    assert again.status_code == 200
    # invite codes are single use
    other = TestClient(create_app())
    reuse = other.post(
        "/api/auth/login",
        json={"email": "tom@example.com", "passcode": "wrong-pass", "invite_code": code},
    )
    assert reuse.status_code == 401


def test_data_from_another_key_is_ignored_not_fatal(mock_client, monkeypatch):
    from cryptography.fernet import Fernet

    from app import crypto

    prof = mock_client.get("/api/profile").json()
    prof["preferred_name"] = "Tom"
    mock_client.put("/api/profile", json=prof)
    monkeypatch.setenv("SPEAKMARK_DATA_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    crypto.fernet.cache_clear()
    # falls back to defaults (the demo profile in mock mode) instead of a 500
    assert mock_client.get("/api/profile").json()["preferred_name"] == "Maria"
    with mock_client.websocket_connect("/ws/session") as ws:
        ws.send_text('{"type": "hello", "locale": "en-GB"}')
        assert '"ready"' in ws.receive_text()

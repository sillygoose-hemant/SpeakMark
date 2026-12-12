import pytest
from cryptography.fernet import Fernet

from app import crypto, db
from app.config import get_settings


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Every test gets its own SQLite file and Fernet key; no real OpenRouter key."""
    monkeypatch.setenv("SPEAKMARK_DB_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("SPEAKMARK_DATA_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.delenv("SPEAKMARK_REQUIRE_AUTH", raising=False)
    get_settings.cache_clear()
    db.engine.cache_clear()
    crypto.fernet.cache_clear()
    yield
    get_settings.cache_clear()
    db.engine.cache_clear()
    crypto.fernet.cache_clear()

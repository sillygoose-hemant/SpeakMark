"""SQLite via SQLModel. Multi-user from the start (brief §19)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Field, Session, SQLModel, create_engine

from app.config import get_settings


def now() -> datetime:
    return datetime.now(UTC)


class User(SQLModel, table=True):
    id: str = Field(primary_key=True)
    email: str = Field(index=True, unique=True)
    passcode_hash: str = ""
    is_admin: bool = False
    created_at: datetime = Field(default_factory=now)


class Invite(SQLModel, table=True):
    code: str = Field(primary_key=True)
    email: str = Field(index=True)
    created_at: datetime = Field(default_factory=now)
    used_at: datetime | None = None


class AuthSession(SQLModel, table=True):
    token_hash: str = Field(primary_key=True)
    user_id: str = Field(index=True)
    created_at: datetime = Field(default_factory=now)
    expires_at: datetime


class UserData(SQLModel, table=True):
    """Encrypted JSON blobs per user: profile, introductions, goals, preferences."""

    user_id: str = Field(primary_key=True)
    profile_enc: bytes | None = None
    intros_enc: bytes | None = None
    goals_enc: bytes | None = None
    prefs_enc: bytes | None = None
    settings_json: str = "{}"
    updated_at: datetime = Field(default_factory=now)


class VoiceProfile(SQLModel, table=True):
    """Biometric data (encrypted): ECAPA voiceprint and trigger-sound templates."""

    user_id: str = Field(primary_key=True)
    voiceprint_enc: bytes
    templates_enc: bytes | None = None
    threshold: float
    embedder: str
    consent_at: datetime
    created_at: datetime = Field(default_factory=now)


class UsageRecord(SQLModel, table=True):
    """Per-call usage and cost. Never contains conversation content."""

    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)
    day: str = Field(index=True)  # YYYY-MM-DD (UTC)
    kind: str  # stt | llm | tts
    model: str
    ms: float
    cost: float = 0.0
    ok: bool = True
    at: datetime = Field(default_factory=now)


@lru_cache
def engine() -> Engine:
    url = get_settings().speakmark_db_url
    if url.startswith("sqlite:///"):
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    eng = create_engine(url, connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(eng)
    return eng


def get_db() -> Iterator[Session]:
    with Session(engine()) as s:
        yield s

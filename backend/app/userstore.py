"""Read and write a user's encrypted profile, introductions, goals and settings."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.crypto import decrypt_json, encrypt_json
from app.db import UserData, VoiceProfile, now
from app.profile import DEMO_PROFILE, DEMO_PROFILE_DE, GoalTemplate, Introductions, Profile


def _row(db: Session, user_id: str) -> UserData:
    """The user's row, created if needed (safe when two sessions race to create it)."""
    row = db.get(UserData, user_id)
    if row is None:
        db.add(UserData(user_id=user_id))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        row = db.get(UserData, user_id)
        assert row is not None
    return row


def demo_profile(locale: str) -> Profile:
    return (DEMO_PROFILE_DE if locale.startswith("de") else DEMO_PROFILE).model_copy(deep=True)


def get_profile(db: Session, user_id: str, *, mock: bool = False, locale: str = "en-GB") -> Profile:
    row = db.get(UserData, user_id)
    data = decrypt_json(row.profile_enc) if row else None
    if data is None:
        return demo_profile(locale) if mock else Profile(locale=locale)
    return Profile.model_validate(data)


def put_profile(db: Session, user_id: str, profile: Profile) -> None:
    row = _row(db, user_id)
    row.profile_enc = encrypt_json(profile.model_dump())
    row.updated_at = now()
    db.commit()


def get_intros(db: Session, user_id: str, locale: str) -> Introductions:
    row = db.get(UserData, user_id)
    data = decrypt_json(row.intros_enc, {}) if row else {}
    return Introductions.model_validate(data.get(locale, {}))


def put_intros(db: Session, user_id: str, locale: str, intros: Introductions) -> None:
    row = _row(db, user_id)
    data = decrypt_json(row.intros_enc, {}) or {}
    data[locale] = intros.model_dump()
    row.intros_enc = encrypt_json(data)
    db.commit()


def get_goals(db: Session, user_id: str) -> list[GoalTemplate]:
    row = db.get(UserData, user_id)
    return (
        [GoalTemplate.model_validate(g) for g in decrypt_json(row.goals_enc, []) or []]
        if row
        else []
    )


def put_goals(db: Session, user_id: str, goals: list[GoalTemplate]) -> None:
    row = _row(db, user_id)
    row.goals_enc = encrypt_json([g.model_dump() for g in goals])
    db.commit()


def get_settings_json(db: Session, user_id: str) -> dict[str, Any]:
    row = db.get(UserData, user_id)
    return json.loads(row.settings_json) if row else {}


def put_settings_json(db: Session, user_id: str, data: dict[str, Any]) -> None:
    row = _row(db, user_id)
    row.settings_json = json.dumps(data)
    db.commit()


def get_prefs(db: Session, user_id: str) -> dict[str, dict[str, int]]:
    row = db.get(UserData, user_id)
    return decrypt_json(row.prefs_enc, {}) if row else {}


def put_prefs(db: Session, user_id: str, prefs: dict[str, dict[str, int]]) -> None:
    row = _row(db, user_id)
    row.prefs_enc = encrypt_json(prefs)
    db.commit()


def voice_profile(db: Session, user_id: str) -> VoiceProfile | None:
    return db.get(VoiceProfile, user_id)

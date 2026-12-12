"""REST endpoints (brief §23) other than auth, models, voice and TTS preview."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app import usage, userstore
from app.auth import CurrentUser, Db
from app.config import LOCALES, get_settings
from app.content import default_starters, phrases
from app.intros import template_intros, with_defaults
from app.profile import GoalTemplate, Introductions, Profile
from app.providers import hub
from app.providers.base import ProviderError

router = APIRouter(prefix="/api", tags=["user"])


@router.get("/settings")
def get_settings_(user: CurrentUser, db: Db) -> dict[str, Any]:
    return userstore.get_settings_json(db, user.id)


@router.put("/settings")
def put_settings(body: dict[str, Any], user: CurrentUser, db: Db) -> dict[str, Any]:
    allowed = {k: v for k, v in body.items() if isinstance(k, str) and len(k) < 40}
    userstore.put_settings_json(db, user.id, allowed)
    return allowed


@router.get("/profile")
def get_profile(user: CurrentUser, db: Db, locale: str = "en-GB") -> Profile:
    return userstore.get_profile(db, user.id, mock=get_settings().mock, locale=locale)


@router.put("/profile")
def put_profile(profile: Profile, user: CurrentUser, db: Db) -> Profile:
    userstore.put_profile(db, user.id, profile)
    return profile


class IntrosOut(Introductions):
    locale: str


@router.get("/introductions")
def get_introductions(user: CurrentUser, db: Db, locale: str = "en-GB") -> IntrosOut:
    profile = userstore.get_profile(db, user.id, mock=get_settings().mock, locale=locale)
    saved = userstore.get_intros(db, user.id, locale)
    return IntrosOut(locale=locale, **with_defaults(saved, profile, locale).model_dump())


class IntrosIn(Introductions):
    locale: str = "en-GB"


@router.put("/introductions")
def put_introductions(body: IntrosIn, user: CurrentUser, db: Db) -> IntrosOut:
    intros = Introductions(
        short=body.short, standard=body.standard, first_meeting=body.first_meeting
    )
    userstore.put_intros(db, user.id, body.locale, intros)
    return IntrosOut(locale=body.locale, **intros.model_dump())


class DraftIn(BaseModel):
    locale: str = "en-GB"
    profile: Profile | None = None


@router.post("/introductions/draft")
async def draft_introductions(body: DraftIn, user: CurrentUser, db: Db) -> IntrosOut:
    settings = get_settings()
    profile = body.profile or userstore.get_profile(
        db, user.id, mock=settings.mock, locale=body.locale
    )
    drafts = template_intros(profile, body.locale).model_dump()
    if not settings.mock and usage.check(user.id)[0]:
        try:
            polished = await hub.for_user(user.id).draft_intros(  # type: ignore[union-attr]
                {"name": profile.display_name, "cause": profile.cause}, drafts, body.locale
            )
            drafts = {k: (polished.get(k) or v) for k, v in drafts.items()}
        except (ProviderError, ValueError):
            pass  # templates are a fine fallback
    return IntrosOut(locale=body.locale, **drafts)


class GoalsIn(BaseModel):
    goals: list[GoalTemplate] = Field(default_factory=list, max_length=20)


@router.get("/goals")
def get_goals(user: CurrentUser, db: Db) -> GoalsIn:
    return GoalsIn(goals=userstore.get_goals(db, user.id))


@router.put("/goals")
def put_goals(body: GoalsIn, user: CurrentUser, db: Db) -> GoalsIn:
    userstore.put_goals(db, user.id, body.goals)
    return body


@router.get("/starters")
def starters(
    locale: str = Query("en-GB"), mode: str = Query("people"), variant: int = 0
) -> dict[str, Any]:
    if locale not in LOCALES:
        locale = get_settings().speakmark_default_locale
    if mode not in ("people", "automated_system"):
        mode = "people"
    return {
        "locale": locale,
        "mode": mode,
        "starters": default_starters(locale, mode, variant),
        "floor_phrase": phrases(locale)["floor_phrase"],
    }

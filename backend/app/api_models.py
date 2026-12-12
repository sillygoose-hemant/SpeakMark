"""Model discovery, voices and TTS preview endpoints (brief §12.1, §23)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import usage
from app.auth import CurrentUser
from app.config import get_models_config, get_settings
from app.providers import hub
from app.providers.base import ProviderError

router = APIRouter(prefix="/api", tags=["models"])
TASKS = ("stt", "understand", "generate", "escalate", "tts")


def _info() -> dict[str, Any]:
    settings = get_settings()
    cfg = get_models_config()
    if settings.mock:
        return {
            "mock": True,
            "refreshed_at": None,
            "tasks": {t: {"active": ["mock"], "missing": []} for t in TASKS},
        }
    p = hub.shared_openrouter()
    missing = p.missing()
    return {
        "mock": False,
        "refreshed_at": p.discovery.at,
        "error": p.discovery.error,
        "tasks": {t: {"active": p.chain(t), "missing": missing[t]} for t in TASKS},
        "stt_overrides": {k: v.chain for k, v in cfg.stt_overrides.items()},
    }


@router.get("/models")
def models(_: CurrentUser) -> dict[str, Any]:
    return _info()


@router.post("/models/refresh")
async def refresh(_: CurrentUser) -> dict[str, Any]:
    if not get_settings().mock:
        await hub.shared_openrouter().discover(force=True)
    return _info()


@router.get("/voices")
def voices(_: CurrentUser, locale: str = "en-GB") -> dict[str, Any]:
    if get_settings().mock:
        return {"voices": []}
    return {"voices": hub.shared_openrouter().voices_for(locale)}


class PreviewIn(BaseModel):
    text: str = Field(max_length=120)
    locale: str = "en-GB"
    voice: str | None = None


@router.post("/tts/preview")
async def tts_preview(body: PreviewIn, user: CurrentUser) -> StreamingResponse:
    if get_settings().mock:
        raise HTTPException(404, "No voices in demo mode.")
    allowed, _ = usage.check(user.id)
    if not allowed:
        raise HTTPException(429, "Daily limit reached.")
    providers = hub.for_user(user.id)
    stream = providers.tts(body.text, body.locale, body.voice)
    try:
        first = await anext(stream)
    except (ProviderError, StopAsyncIteration) as e:
        raise HTTPException(502, "Voice preview failed.") from e

    async def body_iter():
        yield first
        async for chunk in stream:
            yield chunk

    return StreamingResponse(body_iter(), media_type="audio/mpeg")

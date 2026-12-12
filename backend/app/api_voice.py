"""Voice enrollment and voice-data endpoints (brief §23)."""

from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from app import userstore
from app.auth import CurrentUser, Db
from app.db import UserData
from app.session.audio import decode, resample
from app.speaker import store
from app.speaker.embed import get_embedder
from app.speaker.enroll import WORDS, build_model, enrollments

router = APIRouter(prefix="/api", tags=["voice"])
MAX_CLIP_BYTES = 2_000_000


class StartIn(BaseModel):
    locale: str = "en-GB"
    consent: bool = False


@router.post("/voice/enroll/start")
def start(body: StartIn, user: CurrentUser) -> dict:
    if not body.consent:
        raise HTTPException(400, "Explicit consent is needed to store a voiceprint.")
    s = enrollments.start(user.id, body.locale)
    return {"enroll_id": s.id, "steps": s.steps(), "words": list(WORDS)}


@router.post("/voice/enroll/clip")
async def clip(
    request: Request,
    user: CurrentUser,
    enroll_id: str = Query(...),
    kind: Literal["trigger", "phrase", "word"] = Query(...),
    label: str = Query(..., max_length=20),
    fmt: Literal["wav", "pcm16"] = Query("pcm16"),
) -> dict:
    s = enrollments.get(user.id, enroll_id)
    if s is None:
        raise HTTPException(404, "Enrollment not found. Please start again.")
    data = await request.body()
    if not data or len(data) > MAX_CLIP_BYTES:
        raise HTTPException(400, "Recording missing or too long.")
    audio, sr = decode(data, fmt)
    return s.add(kind, label, resample(audio, sr))


@router.post("/voice/enroll/undo")
def undo(user: CurrentUser, enroll_id: str = Query(...)) -> dict:
    s = enrollments.get(user.id, enroll_id)
    if s is None:
        raise HTTPException(404, "Enrollment not found.")
    return {"count": s.undo()}


class FinishIn(BaseModel):
    enroll_id: str


@router.post("/voice/enroll/finish")
async def finish(body: FinishIn, user: CurrentUser, db: Db) -> dict:
    s = enrollments.get(user.id, body.enroll_id)
    if s is None:
        raise HTTPException(404, "Enrollment not found.")
    try:
        model = await asyncio.to_thread(build_model, s, get_embedder())
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    finally:
        enrollments.drop(body.enroll_id)  # audio is discarded either way
    store.save(db, user.id, model)
    return {
        "threshold": round(model.threshold, 3),
        "clips": len(s.clips),
        "embedder": model.embedder,
        "slots": sorted(model.templates),
    }


@router.get("/voice/status")
def status(user: CurrentUser, db: Db) -> dict:
    row = userstore.voice_profile(db, user.id)
    if row is None:
        return {"enrolled": False}
    return {
        "enrolled": True,
        "threshold": round(row.threshold, 3),
        "embedder": row.embedder,
        "created_at": row.created_at.isoformat(),
    }


@router.delete("/voice")
def delete_voice(user: CurrentUser, db: Db) -> dict:
    deleted = store.delete(db, user.id)
    return {"deleted": deleted}


@router.delete("/preferences")
def delete_preferences(user: CurrentUser, db: Db) -> dict:
    row = db.get(UserData, user.id)
    if row is not None:
        row.prefs_enc = None
        db.add(row)
        db.commit()
    return {"deleted": True}

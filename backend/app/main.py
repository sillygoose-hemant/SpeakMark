"""FastAPI application factory."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket

from app import api, api_models, api_voice, auth
from app.config import LOCALES, get_settings
from app.db import engine
from app.providers import hub
from app.session.endpoint import session
from app.speaker.embed import get_embedder

log = logging.getLogger("speakmark")


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.mock:
            log.warning("Mock mode: no OpenRouter calls (set OPENROUTER_API_KEY to go live).")
        else:
            asyncio.create_task(hub.shared_openrouter().discover())
            asyncio.create_task(asyncio.to_thread(get_embedder))  # load ECAPA before first use
        yield

    app = FastAPI(title="SpeakMark", version="0.1.0", lifespan=lifespan)
    engine()  # create tables
    app.include_router(auth.router)
    app.include_router(api.router)
    app.include_router(api_models.router)
    app.include_router(api_voice.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "mock": settings.mock, "locales": list(LOCALES)}

    @app.websocket("/ws/session")
    async def ws_session(websocket: WebSocket) -> None:
        await session(websocket)

    return app


app = create_app()

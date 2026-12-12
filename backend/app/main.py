"""FastAPI application factory."""

from __future__ import annotations

import logging

from fastapi import FastAPI, WebSocket

from app import api, auth
from app.config import LOCALES, get_settings
from app.db import engine
from app.session.endpoint import session

log = logging.getLogger("speakmark")


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    app = FastAPI(title="SpeakMark", version="0.1.0")
    engine()  # create tables
    app.include_router(auth.router)
    app.include_router(api.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "mock": settings.mock, "locales": list(LOCALES)}

    @app.websocket("/ws/session")
    async def ws_session(websocket: WebSocket) -> None:
        await session(websocket)

    return app


app = create_app()

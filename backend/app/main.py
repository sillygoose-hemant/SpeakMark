"""FastAPI application factory."""

from __future__ import annotations

import logging

from fastapi import FastAPI

from app.config import LOCALES, get_settings

log = logging.getLogger("speakmark")


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    app = FastAPI(title="SpeakMark", version="0.1.0")

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "mock": settings.mock, "locales": list(LOCALES)}

    return app


app = create_app()

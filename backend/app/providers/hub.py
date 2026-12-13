"""Builds providers for a connection: mock per connection, OpenRouter shared + per-user usage."""

from __future__ import annotations

import logging
from functools import lru_cache

from app import usage
from app.config import get_models_config, get_settings
from app.providers.mock import MockProviders
from app.providers.openrouter import OpenRouterProviders

log = logging.getLogger("speakmark.providers")


@lru_cache
def shared_openrouter() -> OpenRouterProviders:
    return OpenRouterProviders(get_settings(), get_models_config())


def for_user(user_id: str) -> MockProviders | OpenRouterProviders:
    settings = get_settings()
    if settings.mock:
        return MockProviders(settings.speakmark_mock_delay_ms, settings.speakmark_mock_voice)

    def hook(kind: str, model: str, ms: float, cost: float, ok: bool) -> None:
        try:
            usage.record(user_id, kind, model, ms, cost, ok)
        except Exception:  # usage logging must never break a conversation
            log.exception("could not record usage")

    return shared_openrouter().with_usage_hook(hook)

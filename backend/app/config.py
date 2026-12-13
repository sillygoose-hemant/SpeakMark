"""Runtime configuration from environment variables (brief §22) and config/models.yaml."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BACKEND_DIR / "config"

LOCALES = ("en-GB", "en-US", "en-IN", "de-DE")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"), extra="ignore"
    )

    openrouter_api_key: str = ""
    openrouter_app_url: str = "https://speakmark.example.com"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    speakmark_mock: bool = False
    speakmark_mock_delay_ms: int = 600
    speakmark_mock_voice: bool = True  # demo mode speaks with the browser's own voice
    speakmark_dev: bool = False
    speakmark_data_key: str = ""
    speakmark_db_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'speakmark.db'}"
    speakmark_default_locale: str = "en-GB"
    speakmark_require_auth: bool | None = None  # default: required unless in mock mode
    speakmark_cookie_secure: bool = True
    speaker_required_streak: int = 2
    speaker_timeout_s: float = 60.0
    speaker_cluster_sim: float = 0.6
    speaker_max_clusters: int = 6
    user_daily_cost_cap_usd: float = 2.00
    user_rpm_limit: int = 30
    log_level: str = "info"

    @property
    def mock(self) -> bool:
        return self.speakmark_mock or not self.openrouter_api_key

    @property
    def require_auth(self) -> bool:
        if self.speakmark_require_auth is not None:
            return self.speakmark_require_auth
        return not self.mock


class TaskModels(BaseModel):
    primary: str
    fallback: list[str] = Field(default_factory=list)
    provider_sort: str | None = None

    @property
    def chain(self) -> list[str]:
        return [self.primary, *self.fallback]


class ModelsConfig(BaseModel):
    stt: TaskModels
    understand: TaskModels
    generate: TaskModels
    escalate: TaskModels
    tts: TaskModels
    voices: dict[str, str] = Field(default_factory=dict)
    stt_overrides: dict[str, TaskModels] = Field(default_factory=dict)
    timeouts: dict[str, float] = Field(default_factory=lambda: {"stt": 6.0, "llm": 5.0, "tts": 6.0})


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_models_config() -> ModelsConfig:
    raw: dict[str, Any] = yaml.safe_load((CONFIG_DIR / "models.yaml").read_text())
    return ModelsConfig.model_validate(raw)

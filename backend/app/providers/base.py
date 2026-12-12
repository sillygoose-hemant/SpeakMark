"""Interface for speech-to-text, the turn LLM and text-to-speech."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

from app.llm.turn import TurnContext
from app.schemas.turn import TurnResult


@dataclass
class STTResult:
    text: str
    confidence: float
    model: str
    ms: float


@dataclass
class LLMResult:
    result: TurnResult
    raw: str
    model: str
    ms: float
    cost: float = 0.0


class ProviderError(RuntimeError):
    def __init__(self, code: str, message: str, retryable: bool = True) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class Providers(Protocol):
    name: str
    tts_format: str  # "mp3" or "none" (mock: nothing to play)

    async def transcribe(self, wav: bytes, locale: str, keyterms: list[str]) -> STTResult: ...

    async def turn(self, ctx: TurnContext, escalate: bool = False) -> LLMResult: ...

    def tts(self, text: str, locale: str, voice: str | None) -> AsyncIterator[bytes]: ...

    async def goal_steps(self, goal: str, locale: str, mode: str) -> list[str]: ...

"""Mock providers (SPEAKMARK_MOCK=1): scripted results first, simple rules otherwise."""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from collections.abc import AsyncIterator, Callable

from app.content import default_starters, phrases
from app.llm.turn import TurnContext
from app.providers.base import LLMResult, STTResult
from app.schemas.turn import KEYS, Option, TurnResult


def make_options(texts: list[str], **flags) -> list[Option]:
    return [Option(key=k, text=t, speakable=t, **flags) for k, t in zip(KEYS, texts, strict=True)]


class MockProviders:
    name = "mock"
    tts_format = "none"

    def __init__(self, delay_ms: int = 600, device_voice: bool = True) -> None:
        self.delay = delay_ms / 1000
        # No server audio in demo mode: ask the browser to speak with its own voice.
        self.device_voice = device_voice
        self.scripted: deque[TurnResult] = deque()
        self.transcripts: deque[str] = deque()
        self.calls: list[TurnContext] = []
        self.starter_variant = 0
        # Set by MockDriver: returns the scripted result for this context, if any.
        self.script_result: Callable[[TurnContext], TurnResult | None] | None = None

    async def _wait(self, factor: float = 1.0) -> None:
        if self.delay:
            await asyncio.sleep(self.delay * factor)

    async def transcribe(self, wav: bytes, locale: str, keyterms: list[str]) -> STTResult:
        t0 = time.perf_counter()
        await self._wait(0.3)
        text = self.transcripts.popleft() if self.transcripts else ""
        return STTResult(text, 0.9 if text else 0.0, "mock/stt", (time.perf_counter() - t0) * 1e3)

    async def turn(self, ctx: TurnContext, escalate: bool = False) -> LLMResult:
        t0 = time.perf_counter()
        self.calls.append(ctx)
        await self._wait()
        result = self.script_result(ctx) if self.script_result else None
        if result is None:
            result = self.scripted.popleft() if self.scripted else self.rules(ctx)
        ms = (time.perf_counter() - t0) * 1e3
        return LLMResult(
            result, json.dumps(result.model_dump(), ensure_ascii=False), "mock/llm", ms
        )

    def rules(self, ctx: TurnContext) -> TurnResult:
        p = phrases(ctx.locale)["generic"]
        if ctx.event == "starters":
            self.starter_variant += 1
            texts = default_starters(ctx.locale, ctx.mode, self.starter_variant)
            return TurnResult(
                kind="starter", utterance_type="none", addressed_to_owner="n/a",
                needs_reply=False, intent="start", confidence=1, options=make_options(texts),
            )  # fmt: skip
        if ctx.event == "join_in":
            return TurnResult(
                kind="contribution", utterance_type="none", addressed_to_owner="n/a",
                needs_reply=False, intent="join in", confidence=0.8,
                options=make_options(p["contribution"]),
            )  # fmt: skip
        if ctx.event == "expand":
            words = (ctx.latest or "").strip().rstrip(".!?")
            words = words[:1].upper() + words[1:]
            texts = [t.format(words=words) for t in p["expand"]]
            return TurnResult(
                kind="expansion", utterance_type="none", addressed_to_owner="n/a",
                needs_reply=False, intent="expand", confidence=0.7, options=make_options(texts),
            )  # fmt: skip
        text = (ctx.latest or "").strip()
        question = text.endswith("?")
        return TurnResult(
            kind="reply",
            utterance_type="question" if question else "statement",
            addressed_to_owner="yes" if question else "unsure",
            needs_reply=question,
            intent="question" if question else "statement",
            confidence=0.6,
            options=make_options(p["reply_question" if question else "reply_statement"]),
        )

    async def tts(self, text: str, locale: str, voice: str | None) -> AsyncIterator[bytes]:
        if not self.device_voice:  # simulate speaking time instead
            await self._wait(min(2.0, 0.3 + len(text) / 80))
        return
        yield b""  # pragma: no cover — makes this an async generator

    async def goal_steps(self, goal: str, locale: str, mode: str) -> list[str]:
        return []

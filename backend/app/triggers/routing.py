"""What did the owner just say? A trigger sound (A/K/M/U) or simple words (brief §9.2).

Rule: if options are showing, the utterance is 0.25–1.2 s and the letter matcher is
confident (≥ 0.7, margin ≥ 0.15) → select. A plausible but unsure letter → `need_confirm`
(one tap confirms). Anything else → simple words: STT, "I heard: …", then expansion.
While the pill is grey, voice actions are disabled (tapping still works).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

import numpy as np

from app.providers.base import ProviderError
from app.schemas import ws
from app.triggers.matcher import LetterMatcher, is_trigger_length

if TYPE_CHECKING:
    from app.session.conversation import Conversation, Route

log = logging.getLogger("speakmark.triggers")
UNCLEAR_BELOW = 0.6
COMMON_WORDS = {
    "en": ["yes", "no", "good", "help", "thanks", "please", "pain", "water", "toilet"],
    "de": ["ja", "nein", "gut", "Hilfe", "danke", "bitte", "Schmerzen", "Wasser", "Toilette"],
}


class OwnerVoice:
    def __init__(
        self,
        matcher: LetterMatcher | None,
        persist_templates: Callable[[], None] | None = None,
    ) -> None:
        self.matcher = matcher
        self.persist_templates = persist_templates
        self.pending: tuple[str, str, np.ndarray] | None = None  # set_id, key, audio
        self._grey_notice_sent = False

    def install(self, conv: Conversation) -> None:
        conv.owner_handler = self
        conv.on_selected = self.on_selected

    async def __call__(
        self, conv: Conversation, audio: np.ndarray, duration: float, route: Route
    ) -> None:
        if not conv.listen_me:
            await conv.pipeline("owner", detail="listen to me is off")
            return
        if not conv.status.verified:
            # Calm, once: "Voice not recognised — tap a reply instead."
            if not self._grey_notice_sent:
                self._grey_notice_sent = True
                await conv.send(ws.Error(code="voice_disabled", message="voice not verified"))
            return
        self._grey_notice_sent = False

        current = conv.current
        if (
            current is not None
            and conv.options_showing
            and is_trigger_length(duration)
            and self.matcher is not None
            and self.matcher.ready
        ):
            m = await asyncio.to_thread(self.matcher.match, audio, route.embedding)
            await conv.pipeline(
                "letter", detail=f"{m.best_key} conf {m.confidence:.2f} margin {m.margin:.2f}"
            )
            if m.select:
                await conv.select(current.set_id, m.best_key, via="voice", confidence=m.confidence)  # type: ignore[arg-type]
                return
            if m.plausible:
                self.pending = (current.set_id, m.best_key, audio)
                await conv.send(
                    ws.NeedConfirm(
                        set_id=current.set_id,
                        best_key=m.best_key,
                        confidence=m.confidence,  # type: ignore[arg-type]
                    )
                )
                return

        await self.simple_words(conv, audio)

    async def simple_words(self, conv: Conversation, audio: np.ndarray) -> None:
        from app.session.audio import float_to_wav

        if not await conv.usage_ok():
            return
        lang = "de" if conv.locale.startswith("de") else "en"
        await conv.send(ws.Busy(on=True, reason="stt"))
        try:
            stt = await conv.providers.transcribe(
                float_to_wav(audio), conv.locale, COMMON_WORDS[lang]
            )
        except ProviderError:
            stt = None
        finally:
            await conv.send(ws.Busy(on=False))
        text = stt.text if stt else ""
        confidence = stt.confidence if stt else 0.0
        if stt is not None:
            await conv.pipeline("stt", stt.ms, model=stt.model, detail="owner words")
        await conv.send(ws.HeardSimpleWords(text=text, confidence=confidence))
        if text:
            await conv.expand(text, heard=True, unclear=confidence < UNCLEAR_BELOW)

    def on_selected(self, conv: Conversation, set_id: str, key: str, via: str) -> None:
        """A tap that confirms a `need_confirm` guess teaches the matcher (with consent)."""
        pending, self.pending = self.pending, None
        if pending is None or self.matcher is None or via == "voice":
            return
        p_set, p_key, audio = pending
        if p_set == set_id and p_key == key and conv.settings.adapt_templates:
            self.matcher.add_template(key, audio)
            if self.persist_templates is not None:
                try:
                    self.persist_templates()
                except Exception:
                    log.exception("could not save adapted templates")

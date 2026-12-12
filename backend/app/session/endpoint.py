"""/ws/session: one Conversation per WebSocket connection (brief §14)."""

from __future__ import annotations

import asyncio
import logging

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlmodel import Session

from app import usage, userstore
from app.auth import user_for_websocket
from app.config import get_settings
from app.db import engine
from app.mock.driver import SCRIPT_NAMES, MockDriver, inject
from app.preferences import PreferenceStore
from app.providers import hub
from app.providers.mock import MockProviders
from app.schemas import ws
from app.session.conversation import Conversation, UserContext
from app.speaker import store as voice_store
from app.speaker.embed import get_embedder
from app.speaker.router import VoiceRouter
from app.speaker.status import SpeakerStatusMachine, StatusConfig
from app.triggers.matcher import LetterMatcher
from app.triggers.routing import OwnerVoice

log = logging.getLogger("speakmark.ws")


def status_config() -> StatusConfig:
    s = get_settings()
    return StatusConfig(required_streak=s.speaker_required_streak, timeout_s=s.speaker_timeout_s)


def load_voice(user_id: str, mock: bool) -> tuple[VoiceRouter, OwnerVoice] | None:
    """Voice ID needs a voiceprint; in mock mode it stays off (the dev panel simulates it)."""
    if mock:
        return None
    s = get_settings()
    with Session(engine()) as db:
        model = voice_store.load(db, user_id)
    router = VoiceRouter(
        model,
        get_embedder(),
        cluster_sim=s.speaker_cluster_sim,
        max_clusters=s.speaker_max_clusters,
    )
    matcher = LetterMatcher(model.templates, model.letter_embs) if model else None

    def persist() -> None:
        if model is None or matcher is None:
            return
        model.templates = matcher.templates
        with Session(engine()) as db:
            voice_store.save_templates(db, user_id, model)

    return router, OwnerVoice(matcher, persist)


def load_user(user_id: str, locale: str, mock: bool) -> UserContext:
    """Profile, introductions and goals for this user. Mock mode falls back to the demo."""
    with Session(engine()) as db:
        profile = userstore.get_profile(db, user_id, mock=mock, locale=locale)
        intros = userstore.get_intros(db, user_id, locale)
        goals = userstore.get_goals(db, user_id)
        vp = userstore.voice_profile(db, user_id)
    prefs = PreferenceStore(user_id)
    return UserContext(
        user_id=user_id,
        profile=profile,
        intros=intros,
        goals=goals,
        has_voice_profile=vp is not None or mock,
        voice_threshold=vp.threshold if vp else (0.6 if mock else None),
        preference_hints=prefs.hints,
        record_choice=prefs.record,
    )


async def session(websocket: WebSocket) -> None:
    settings = get_settings()
    await websocket.accept()
    lock = asyncio.Lock()

    closed = False

    async def send_json(msg: ws.Msg) -> None:
        nonlocal closed
        if closed:
            return
        try:
            async with lock:
                await websocket.send_text(msg.model_dump_json())
        except (WebSocketDisconnect, RuntimeError, OSError):
            closed = True  # the browser went away mid-send; the receive loop will end

    async def send_bytes(data: bytes) -> None:
        nonlocal closed
        if closed:
            return
        try:
            async with lock:
                await websocket.send_bytes(data)
        except (WebSocketDisconnect, RuntimeError, OSError):
            closed = True

    try:
        hello = ws.Hello.model_validate_json(await websocket.receive_text())
    except (ValidationError, WebSocketDisconnect):
        await websocket.close(code=4400)
        return

    mock = settings.mock
    dev = settings.speakmark_dev or hello.settings.dev
    account = user_for_websocket(dict(websocket.cookies))
    if account is None:
        await send_json(ws.Error(code="unauthorized", message="Please sign in."))
        await websocket.close(code=4401)
        return
    user = load_user(account.id, hello.locale, mock)
    status = SpeakerStatusMachine(
        status_config(), has_profile=user.has_voice_profile, threshold=user.voice_threshold
    )
    providers = hub.for_user(account.id)
    conv = Conversation(
        send_json=send_json,
        send_bytes=send_bytes,
        providers=providers,
        user=user,
        status=status,
        mock=mock,
        dev=dev,
        locale=hello.locale,
    )
    voice = await asyncio.to_thread(load_voice, account.id, mock)
    if voice is not None:
        router, owner_voice = voice
        conv.router = router
        conv.voice_router = router
        owner_voice.install(conv)
    if settings.require_auth:
        conv.usage_check = lambda: usage.check(account.id)
    driver = (
        MockDriver(conv, providers, settings.speakmark_mock_delay_ms)
        if isinstance(providers, MockProviders)
        else None
    )
    if mock:
        status.force("verified")
    await conv.start(hello, list(SCRIPT_NAMES) if mock else [])

    pending: ws.Utterance | None = None
    try:
        while True:
            frame = await websocket.receive()
            if frame["type"] == "websocket.disconnect":
                break
            if (text := frame.get("text")) is None:
                data = frame.get("bytes")
                if pending is not None and data:
                    await conv.handle_utterance(pending, data)
                pending = None
                continue
            try:
                msg = ws.client_message_adapter.validate_json(text)
            except ValidationError as e:
                await send_json(ws.Error(code="bad_message", message=str(e.errors()[:1])))
                continue
            if isinstance(msg, ws.Utterance):
                pending = msg  # the binary frame follows
                continue
            if isinstance(msg, ws.MockScript | ws.MockNext | ws.MockInject):
                if not (mock or dev):
                    await send_json(ws.Error(code="forbidden", message="Mock controls are off."))
                elif isinstance(msg, ws.MockScript) and driver:
                    conv.spawn(driver.start(msg.name))
                elif isinstance(msg, ws.MockNext) and driver:
                    conv.spawn(driver.next())
                elif isinstance(msg, ws.MockInject):
                    conv.spawn(inject(conv, msg))
                continue
            conv.spawn(conv.handle(msg))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await conv.close()

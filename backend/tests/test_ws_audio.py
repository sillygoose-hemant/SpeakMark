"""Phase 2 acceptance with OpenRouter mocked: an audio fixture → STT → LLM → 4 options → TTS.

The real-provider latency check (< 2 s p50) is `scripts/live_check.py`, which needs a key.
"""

import json
import time
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.config import get_settings
from app.providers import hub
from app.session.audio import decode, resample
from app.speaker.embed import get_embedder

FIX = Path(__file__).parent / "fixtures"
BASE = "https://openrouter.ai/api/v1"


def options(texts):
    return [
        {"key": k, "text": t, "speakable": t, "pii_hidden": False, "sensitive": False}
        for k, t in zip("AKMU", texts, strict=True)
    ]


REPLY = {
    "kind": "reply",
    "utterance_type": "question",
    "addressed_to_owner": "yes",
    "needs_reply": True,
    "intent": "how are you",
    "confidence": 0.9,
    "detected_name": None,
    "menu_items": [],
    "options": options(["I'm well, thanks.", "Not bad. You?", "Quite tired.", "Sorry, repeat?"]),
}
MENU = {
    **REPLY,
    "kind": "menu",
    "utterance_type": "prompt",
    "intent": "main menu",
    "menu_items": ["Balances", "Cards", "Report fraud"],
    "options": options(["Cards", "Balances", "Report fraud", "Please repeat that."]),
}


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setenv("SPEAKMARK_REQUIRE_AUTH", "0")
    get_settings.cache_clear()
    hub.shared_openrouter.cache_clear()
    get_embedder()  # warm (the app preloads it at startup)
    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{BASE}/models").mock(return_value=httpx.Response(200, json={"data": []}))
        mock.get(f"{BASE}/audio/speech/models").mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        yield mock
    hub.shared_openrouter.cache_clear()


def pcm(name: str) -> tuple[bytes, int]:
    audio, sr = decode((FIX / name).read_bytes(), "wav")
    audio = resample(audio, sr)
    return (audio * 32767).astype("<i2").tobytes(), int(len(audio) / 16)


def run(live, fixture: str, transcript: str, llm: dict):
    stt = live.post(f"{BASE}/audio/transcriptions").mock(
        return_value=httpx.Response(200, json={"text": transcript, "usage": {"cost": 0.0001}})
    )
    chat = live.post(f"{BASE}/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "model": "openai/gpt-oss-120b",
                "choices": [{"message": {"content": json.dumps(llm)}}],
                "usage": {"cost": 0.0003},
            },
        )
    )
    tts = live.post(f"{BASE}/audio/speech").mock(
        return_value=httpx.Response(200, content=b"ID3" + b"\0" * 2000)
    )
    from app.main import create_app

    client = TestClient(create_app())
    with client.websocket_connect("/ws/session") as ws:
        ws.send_text(json.dumps({"type": "hello", "locale": "en-GB"}))
        data, ms = pcm(fixture)
        ws.send_text(json.dumps({"type": "mic", "on": True}))
        t0 = time.perf_counter()
        ws.send_text(
            json.dumps({"type": "utterance", "id": "u1", "duration_ms": ms, "sample_rate": 16000})
        )
        ws.send_bytes(data)
        got = None
        transcript_seen = None
        for _ in range(100):
            msg = ws.receive()
            if msg.get("text") is None:
                continue
            m = json.loads(msg["text"])
            if m["type"] == "transcript":
                transcript_seen = m
            if m["type"] == "options" and m["kind"] != "starter":
                got = m
                break
        elapsed = time.perf_counter() - t0
        assert got is not None
        assert [o["key"] for o in got["options"]] == ["A", "K", "M", "U"]
        assert transcript_seen["text"] == transcript
        assert transcript_seen["speaker"]["label"] == "Person 1"
        # choosing plays audio
        ws.send_text(json.dumps({"type": "select", "set_id": got["set_id"], "key": "A"}))
        audio = b""
        for _ in range(100):
            msg = ws.receive()
            if msg.get("bytes"):
                audio += msg["bytes"]
            elif msg.get("text") and json.loads(msg["text"])["type"] == "tts_done":
                break
        assert audio.startswith(b"ID3")
    stt_body = json.loads(stt.calls[0].request.content)
    assert stt_body["provider"] == {"data_collection": "deny"}
    assert json.loads(chat.calls[0].request.content)["provider"]["data_collection"] == "deny"
    assert json.loads(tts.calls[0].request.content)["provider"] == {"data_collection": "deny"}
    return got, elapsed


def test_person_asking_how_are_you(live):
    got, elapsed = run(live, "how_are_you_en.wav", "How are you?", REPLY)
    assert got["kind"] == "reply" and got["addressed_to"] == "p1"
    assert elapsed < 2.0


def test_ivr_prompt(live):
    got, elapsed = run(live, "ivr_en.wav", "Welcome to Northbank. For cards, press 3.", MENU)
    assert got["kind"] == "menu"
    assert elapsed < 2.0


def test_usage_is_recorded_without_content(live):
    from sqlmodel import Session, select

    from app.db import UsageRecord, engine

    run(live, "how_are_you_en.wav", "How are you?", REPLY)
    with Session(engine()) as db:
        rows = db.exec(select(UsageRecord)).all()
    kinds = {r.kind for r in rows}
    assert {"stt", "llm", "tts"} <= kinds
    assert sum(r.cost for r in rows) == pytest.approx(0.0004)
    for r in rows:
        assert "How are you" not in r.model

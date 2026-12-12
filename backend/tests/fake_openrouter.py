"""A tiny stand-in for OpenRouter used by browser tests (no key, no network).

    uv run uvicorn tests.fake_openrouter:app --port 8767
STT always hears "How are you?"; the LLM returns four replies; TTS returns a short mp3.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import Response

app = FastAPI()
MP3 = (Path(__file__).parent / "fixtures" / "beep.mp3").read_bytes()
calls: list[dict] = []


def opts(texts: list[str]) -> list[dict]:
    return [
        {"key": k, "text": t, "speakable": t, "pii_hidden": False, "sensitive": False}
        for k, t in zip("AKMU", texts, strict=True)
    ]


@app.get("/api/v1/models")
def models() -> dict:
    return {"data": [{"id": "openai/gpt-oss-120b"}, {"id": "openai/whisper-large-v3-turbo"}]}


@app.get("/api/v1/audio/speech/models")
def speech_models() -> dict:
    return {"data": []}


@app.post("/api/v1/audio/transcriptions")
async def stt(request: Request) -> dict:
    body = await request.json()
    calls.append({"kind": "stt", "provider": body.get("provider")})
    return {"text": "How are you?", "usage": {"cost": 0.0001}}


@app.post("/api/v1/chat/completions")
async def chat(request: Request) -> dict:
    body = await request.json()
    calls.append({"kind": "llm", "provider": body.get("provider")})
    result = {
        "kind": "reply",
        "utterance_type": "question",
        "addressed_to_owner": "yes",
        "needs_reply": True,
        "intent": "how are you",
        "confidence": 0.9,
        "detected_name": None,
        "menu_items": [],
        "options": opts(
            ["I'm well, thank you.", "Not bad. And you?", "A bit tired today.", "Sorry, repeat?"]
        ),
    }
    return {
        "model": "openai/gpt-oss-120b",
        "choices": [{"message": {"content": json.dumps(result)}}],
        "usage": {"cost": 0.0002},
    }


@app.post("/api/v1/audio/speech")
async def speech(request: Request) -> Response:
    body = await request.json()
    calls.append({"kind": "tts", "provider": body.get("provider")})
    return Response(MP3, media_type="audio/mpeg")


@app.get("/calls")
def get_calls() -> list[dict]:
    return calls

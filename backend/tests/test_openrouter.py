import asyncio
import json

import httpx
import numpy as np
import pytest
import respx

from app.config import ModelsConfig, Settings
from app.llm.service import run_turn
from app.llm.turn import ContextTurn, TurnContext
from app.profile import DEMO_PROFILE
from app.providers.base import ProviderError
from app.providers.openrouter import OpenRouterProviders, pick_voice
from app.schemas.ws import Style
from app.session.audio import float_to_wav

BASE = "https://openrouter.test/api/v1"

MODELS = ModelsConfig.model_validate(
    {
        "stt": {"primary": "stt/a", "fallback": ["stt/b"]},
        "understand": {"primary": "llm/a", "fallback": ["llm/b"], "provider_sort": "latency"},
        "generate": {"primary": "llm/a", "fallback": ["llm/b"], "provider_sort": "latency"},
        "escalate": {"primary": "llm/big"},
        "tts": {"primary": "tts/a", "fallback": ["tts/b"]},
        "voices": {"en-GB": "auto", "de-DE": "auto"},
    }
)

GOOD = {
    "kind": "reply",
    "utterance_type": "question",
    "addressed_to_owner": "yes",
    "needs_reply": True,
    "intent": "greeting",
    "confidence": 0.9,
    "detected_name": None,
    "menu_items": [],
    "options": [
        {"key": k, "text": t, "speakable": t, "pii_hidden": False, "sensitive": False}
        for k, t in zip(
            "AKMU",
            ["I'm well, thanks.", "Not bad. You?", "A bit tired.", "Sorry, repeat that?"],
            strict=True,
        )
    ],
}


def chat_response(content: dict | str, model: str = "llm/a") -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(
        200,
        json={
            "model": model,
            "choices": [{"message": {"content": text}}],
            "usage": {"cost": 0.0002},
        },
    )


def providers(usage_log=None) -> OpenRouterProviders:
    s = Settings(openrouter_api_key="sk-test", openrouter_base_url=BASE)
    return OpenRouterProviders(
        s, MODELS, on_usage=(lambda *a: usage_log.append(a)) if usage_log is not None else None
    )


def ctx(**kw) -> TurnContext:
    base = dict(
        event="other_turn",
        mode="people",
        locale="en-GB",
        style=Style(),
        turns=[ContextTurn("Person 1", "Hello there.")],
        latest="How are you, Maria?",
        latest_speaker="Person 1",
        profile=DEMO_PROFILE,
    )
    base.update(kw)
    return TurnContext(**base)


@respx.mock
async def test_chat_request_shape_privacy_and_cost_logging():
    route = respx.post(f"{BASE}/chat/completions").mock(return_value=chat_response(GOOD))
    log: list = []
    res = await run_turn(providers(log), ctx())
    assert [o.key for o in res.result.options] == ["A", "K", "M", "U"]
    body = json.loads(route.calls[0].request.content)
    assert body["models"] == ["llm/a", "llm/b"]
    assert body["provider"] == {"sort": "latency", "data_collection": "deny"}
    assert body["temperature"] == 0.3
    rf = body["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    assert rf["json_schema"]["name"] == "speakmark_turn"
    headers = route.calls[0].request.headers
    assert headers["X-Title"] == "SpeakMark" and headers["HTTP-Referer"]
    assert log[0][0] == "llm" and log[0][3] == pytest.approx(0.0002)


@respx.mock
async def test_timeout_moves_to_next_fallback():
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body["models"])
        if body["models"][0] == "llm/a":
            raise httpx.ReadTimeout("slow")
        return chat_response(GOOD, "llm/b")

    respx.post(f"{BASE}/chat/completions").mock(side_effect=handler)
    res = await run_turn(providers(), ctx())
    assert calls == [["llm/a", "llm/b"], ["llm/b"]]
    assert res.model == "llm/b"


@respx.mock
async def test_invalid_output_retries_once_then_escalates():
    bad = {**GOOD, "options": GOOD["options"][:3]}
    seen = []

    def handler(request):
        body = json.loads(request.content)
        seen.append(body["models"][0])
        return chat_response(GOOD if body["models"] == ["llm/big"] else bad)

    respx.post(f"{BASE}/chat/completions").mock(side_effect=handler)
    res = await run_turn(providers(), ctx())
    assert seen == ["llm/a", "llm/a", "llm/big"]
    assert len(res.result.options) == 4


@respx.mock
async def test_grey_request_never_contains_profile_values():
    route = respx.post(f"{BASE}/chat/completions").mock(return_value=chat_response(GOOD))
    await run_turn(providers(), ctx(profile_allowed=False, latest="What's your postcode?"))
    sent = route.calls[0].request.content.decode()
    for value in ["4821", "SW1A", "14 March 1974", "Lopez"]:
        assert value not in sent
    await run_turn(providers(), ctx(profile_allowed=True))
    assert "4821" in route.calls[1].request.content.decode()


@respx.mock
async def test_grey_options_are_scrubbed_even_if_the_model_leaks():
    leaky = json.loads(json.dumps(GOOD))
    leaky["options"][0]["text"] = "It ends in 4821."
    leaky["options"][0]["speakable"] = "It ends in four, eight, two, one."
    respx.post(f"{BASE}/chat/completions").mock(return_value=chat_response(leaky))
    res = await run_turn(providers(), ctx(profile_allowed=False))
    a = res.result.options[0]
    assert a.pii_hidden and "4821" not in a.text and "four" not in a.speakable


@respx.mock
async def test_stt_request_and_fallback():
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if body["model"] == "stt/a":
            return httpx.Response(503, json={"error": {"message": "busy"}})
        return httpx.Response(200, json={"text": "How are you?", "usage": {"cost": 0.0001}})

    respx.post(f"{BASE}/audio/transcriptions").mock(side_effect=handler)
    wav = float_to_wav(np.zeros(16000, dtype=np.float32))
    res = await providers().transcribe(wav, "de-DE", ["Sam", "Billing"])
    assert res.text == "How are you?" and res.model == "stt/b"
    assert calls[0]["language"] == "de"
    assert calls[0]["provider"] == {"data_collection": "deny"}
    assert calls[0]["input_audio"]["format"] == "wav"
    assert "Sam" in calls[0]["prompt"]


@respx.mock
async def test_tts_streams_mp3_with_privacy_and_falls_back():
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if body["model"] == "tts/a":
            return httpx.Response(500)
        return httpx.Response(200, content=b"ID3fakeaudio", headers={"content-type": "audio/mpeg"})

    respx.post(f"{BASE}/audio/speech").mock(side_effect=handler)
    chunks = [c async for c in providers().tts("Hello", "en-GB", None)]
    assert b"".join(chunks) == b"ID3fakeaudio"
    assert all(c["provider"] == {"data_collection": "deny"} for c in calls)
    assert calls[1]["response_format"] == "mp3"


@respx.mock
async def test_all_tts_fail_raises():
    respx.post(f"{BASE}/audio/speech").mock(return_value=httpx.Response(500))
    with pytest.raises(ProviderError):
        _ = [c async for c in providers().tts("Hello", "en-GB", None)]


@respx.mock
async def test_discovery_filters_missing_slugs_and_picks_voices():
    respx.get(f"{BASE}/models", params={"output_modalities": "transcription"}).mock(
        return_value=httpx.Response(200, json={"data": [{"id": "stt/b"}]})
    )
    respx.get(f"{BASE}/models").mock(
        return_value=httpx.Response(200, json={"data": [{"id": "llm/b"}, {"id": "llm/big"}]})
    )
    tts_entry = {
        "id": "tts/a",
        "output_modalities": [
            {
                "supported_parameters": {
                    "voice": {"type": "enum", "values": ["en_paul", "de_anna"]}
                },
                "languages": ["en", "de"],
            }
        ],
    }
    respx.get(f"{BASE}/audio/speech/models").mock(
        return_value=httpx.Response(200, json={"data": [tts_entry]})
    )
    p = providers()
    await p.discover()
    assert p.chain("understand") == ["llm/b"]
    assert p.chain("stt") == ["stt/b"]
    assert p.chain("tts") == ["tts/a"]
    assert p.missing()["understand"] == ["llm/a"]
    assert p.default_voice("tts/a", "de-DE") == "de_anna"
    assert [v["id"] for v in p.voices_for("en-GB")] == ["en_paul", "de_anna"]
    assert pick_voice(tts_entry, "fr-FR") == "en_paul"


async def test_rate_and_cost_limits(monkeypatch):
    from app import usage
    from app.config import get_settings

    monkeypatch.setenv("USER_RPM_LIMIT", "3")
    monkeypatch.setenv("USER_DAILY_COST_CAP_USD", "0.01")
    get_settings.cache_clear()
    usage.reset_rate_window()
    assert [usage.allow_request("u1", now=100 + i) for i in range(4)] == [True, True, True, False]
    assert usage.allow_request("u1", now=170)  # window moved on
    assert usage.check("u2")[0]
    usage.record("u2", "llm", "m", 100, 0.02, True)
    allowed, remaining = usage.check("u2")
    assert not allowed and remaining == 0
    await asyncio.sleep(0)

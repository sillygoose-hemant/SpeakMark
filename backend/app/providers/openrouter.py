"""OpenRouter: model discovery, speech-to-text, the turn LLM and text-to-speech (brief §12).

Every request carries `provider.data_collection = "deny"` so only providers that do not
store prompts are used. Each task walks its fallback chain on timeout or server error.
Usage (model, latency, cost — never content) is reported through `on_usage`.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
from pydantic import ValidationError

from app.config import ModelsConfig, Settings, TaskModels
from app.llm.turn import TurnContext, TurnValidationError, build_messages
from app.providers.base import LLMResult, ProviderError, STTResult
from app.schemas.turn import TURN_JSON_SCHEMA, TurnResult

log = logging.getLogger("speakmark.openrouter")

DISCOVERY_TTL_S = 6 * 3600
PRIVACY = {"data_collection": "deny"}
UsageHook = Callable[[str, str, float, float, bool], None]  # kind, model, ms, cost, ok


@dataclass
class Discovery:
    text: set[str] = field(default_factory=set)
    stt: set[str] = field(default_factory=set)
    tts: dict[str, dict[str, Any]] = field(default_factory=dict)  # id -> model entry
    at: float | None = None
    error: str | None = None

    @property
    def fresh(self) -> bool:
        return self.at is not None and time.time() - self.at < DISCOVERY_TTL_S


def tts_voices(entry: dict[str, Any]) -> tuple[list[str], list[str]]:
    """(voices, languages) from an /audio/speech/models entry."""
    voices: list[str] = []
    langs: list[str] = []
    for mod in entry.get("output_modalities", []):
        if not isinstance(mod, dict):
            continue
        voice = (mod.get("supported_parameters") or {}).get("voice") or {}
        voices += [v for v in voice.get("values", []) if isinstance(v, str)]
        langs += [lang for lang in mod.get("languages", []) if isinstance(lang, str)]
    return voices, langs


def _lang(locale: str) -> str:
    return locale.split("-")[0]


def pick_voice(entry: dict[str, Any], locale: str) -> str | None:
    """Prefer a voice whose id mentions the locale/language, else the first listed."""
    voices, _ = tts_voices(entry)
    if not voices:
        return None
    loc = locale.lower().replace("-", "_")
    lang = _lang(locale).lower()
    for v in voices:
        if loc in v.lower().replace("-", "_"):
            return v
    for v in voices:
        if v.lower().startswith(f"{lang}_") or v.lower().startswith(f"{lang}-"):
            return v
    return voices[0]


class OpenRouterProviders:
    name = "openrouter"
    tts_format = "mp3"

    def __init__(
        self,
        settings: Settings,
        models: ModelsConfig,
        *,
        client: httpx.AsyncClient | None = None,
        on_usage: UsageHook | None = None,
    ) -> None:
        self.settings = settings
        self.models = models
        self.base = settings.openrouter_base_url.rstrip("/")
        self.client = client or httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=3.0))
        self.on_usage = on_usage
        self.discovery = Discovery()
        self._lock = asyncio.Lock()

    @property
    def headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.openrouter_api_key}",
            "HTTP-Referer": self.settings.openrouter_app_url,
            "X-Title": "SpeakMark",
        }

    def _usage(self, kind: str, model: str, ms: float, cost: float, ok: bool) -> None:
        log.info("%s model=%s ms=%.0f cost=%.6f ok=%s", kind, model, ms, cost, ok)
        if self.on_usage:
            self.on_usage(kind, model, ms, cost, ok)

    def with_usage_hook(self, hook: UsageHook) -> OpenRouterProviders:
        """A view of these providers that reports usage for one user (shares discovery)."""
        clone = object.__new__(OpenRouterProviders)
        clone.__dict__.update(self.__dict__)
        clone.on_usage = hook
        return clone

    # ------------------------------------------------------------- discovery

    async def discover(self, force: bool = False) -> Discovery:
        async with self._lock:
            if self.discovery.fresh and not force:
                return self.discovery
            d = Discovery()
            try:
                text, stt, tts = await asyncio.gather(
                    self.client.get(f"{self.base}/models", headers=self.headers),
                    self.client.get(
                        f"{self.base}/models",
                        params={"output_modalities": "transcription"},
                        headers=self.headers,
                    ),
                    self.client.get(f"{self.base}/audio/speech/models", headers=self.headers),
                )
                d.text = {m["id"] for m in text.json().get("data", [])}
                d.stt = {m["id"] for m in stt.json().get("data", [])}
                d.tts = {m["id"]: m for m in tts.json().get("data", [])}
                d.at = time.time()
            except (httpx.HTTPError, ValueError, KeyError) as e:
                d.error = str(e)
                log.warning("model discovery failed: %s — using configured slugs as-is", e)
            self.discovery = d
            for task, missing in self.missing().items():
                if missing:
                    log.warning("configured %s models not offered by OpenRouter: %s", task, missing)
            return d

    def _known(self, task: str) -> set[str] | None:
        d = self.discovery
        if d.at is None:
            return None  # unknown: trust configuration
        return {"stt": d.stt, "tts": set(d.tts)}.get(task, d.text)

    def chain(self, task: str, locale: str | None = None) -> list[str]:
        cfg: TaskModels = getattr(self.models, task)
        if task == "stt" and locale and locale in self.models.stt_overrides:
            cfg = self.models.stt_overrides[locale]
        known = self._known(task)
        chain = [m for m in cfg.chain if known is None or m in known]
        if not chain:
            log.warning("no %s model from config is available; trying configured list", task)
            chain = cfg.chain
        return chain

    def missing(self) -> dict[str, list[str]]:
        out = {}
        for task in ("stt", "understand", "generate", "escalate", "tts"):
            known = self._known(task)
            cfg: TaskModels = getattr(self.models, task)
            out[task] = [] if known is None else [m for m in cfg.chain if m not in known]
        return out

    def voices_for(self, locale: str) -> list[dict[str, str]]:
        out = []
        for model in self.chain("tts"):
            entry = self.discovery.tts.get(model)
            if not entry:
                continue
            voices, langs = tts_voices(entry)
            if langs and not any(_lang(x) == _lang(locale) for x in langs):
                continue
            out += [
                {"id": v, "name": f"{v} ({model.split('/')[0]})", "model": model} for v in voices
            ]
        return out

    def default_voice(self, model: str, locale: str) -> str | None:
        configured = self.models.voices.get(locale, "auto")
        if configured and configured != "auto":
            return configured
        entry = self.discovery.tts.get(model)
        return pick_voice(entry, locale) if entry else None

    # ------------------------------------------------------------- STT

    async def transcribe(self, wav: bytes, locale: str, keyterms: list[str]) -> STTResult:
        body: dict[str, Any] = {
            "input_audio": {"data": base64.b64encode(wav).decode(), "format": "wav"},
            "language": _lang(locale),
            "provider": PRIVACY,
        }
        if keyterms:
            body["prompt"] = ", ".join(dict.fromkeys(k for k in keyterms if k))[:400]
        timeout = self.models.timeouts.get("stt", 6.0)
        errors = []
        for model in self.chain("stt", locale):
            t0 = time.perf_counter()
            try:
                r = await self.client.post(
                    f"{self.base}/audio/transcriptions",
                    json={**body, "model": model},
                    headers=self.headers,
                    timeout=timeout,
                )
                ms = (time.perf_counter() - t0) * 1e3
                if r.status_code >= 400:
                    self._usage("stt", model, ms, 0.0, False)
                    errors.append(f"{model}: HTTP {r.status_code}")
                    if r.status_code in (401, 402):
                        break  # key or credit problem: other models won't help
                    continue
                data = r.json()
                cost = float((data.get("usage") or {}).get("cost") or 0.0)
                self._usage("stt", model, ms, cost, True)
                text = (data.get("text") or "").strip()
                return STTResult(text, 0.9 if text else 0.0, model, ms)
            except (httpx.TimeoutException, httpx.TransportError, ValueError) as e:
                ms = (time.perf_counter() - t0) * 1e3
                self._usage("stt", model, ms, 0.0, False)
                errors.append(f"{model}: {type(e).__name__}")
        raise ProviderError("stt_failed", "; ".join(errors) or "no STT model")

    # ------------------------------------------------------------- LLM

    async def chat_json(
        self, task: str, messages: list[dict], schema: dict, name: str, *, temperature: float = 0.3
    ) -> tuple[str, str, float, float]:
        """POST /chat/completions with a strict JSON schema. Returns (content, model, ms, cost)."""
        cfg: TaskModels = getattr(self.models, task)
        chain = self.chain(task)
        timeout = self.models.timeouts.get("llm", 5.0)
        errors = []
        for i in range(len(chain)):
            models = chain[i:]
            body = {
                "models": models,
                "messages": messages,
                "temperature": temperature,
                "provider": {
                    **({"sort": cfg.provider_sort} if cfg.provider_sort else {}),
                    **PRIVACY,
                },
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": name, "strict": True, "schema": schema},
                },
                "usage": {"include": True},
            }
            t0 = time.perf_counter()
            try:
                r = await self.client.post(
                    f"{self.base}/chat/completions",
                    json=body,
                    headers=self.headers,
                    timeout=timeout,
                )
                ms = (time.perf_counter() - t0) * 1e3
                if r.status_code >= 400:
                    self._usage("llm", models[0], ms, 0.0, False)
                    errors.append(f"{models[0]}: HTTP {r.status_code}")
                    if r.status_code in (401, 402):
                        break
                    continue
                data = r.json()
                model = data.get("model") or models[0]
                cost = float((data.get("usage") or {}).get("cost") or 0.0)
                self._usage("llm", model, ms, cost, True)
                content = data["choices"][0]["message"]["content"] or ""
                return content, model, ms, cost
            except (httpx.TimeoutException, httpx.TransportError) as e:
                ms = (time.perf_counter() - t0) * 1e3
                self._usage("llm", models[0], ms, 0.0, False)
                errors.append(f"{models[0]}: {type(e).__name__}")
            except (ValueError, KeyError, IndexError, TypeError) as e:
                errors.append(f"{models[0]}: bad response {type(e).__name__}")
        raise ProviderError("llm_unavailable", "; ".join(errors) or "no LLM model")

    async def turn(self, ctx: TurnContext, escalate: bool = False) -> LLMResult:
        task = (
            "escalate" if escalate else ("generate" if ctx.event != "other_turn" else "understand")
        )
        content, model, ms, cost = await self.chat_json(
            task, build_messages(ctx), TURN_JSON_SCHEMA, "speakmark_turn"
        )
        try:
            result = TurnResult.model_validate_json(_strip_fences(content))
        except ValidationError as e:
            raise TurnValidationError(f"schema: {e.errors()[:2]}") from e
        return LLMResult(result, content, model, ms, cost)

    async def goal_steps(self, goal: str, locale: str, mode: str) -> list[str]:
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": ["steps"],
            "properties": {
                "steps": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 30},
                    "maxItems": 6,
                }
            },
        }
        messages = [
            {
                "role": "system",
                "content": "List 3 to 5 very short steps (2-4 words each) a person would go "
                "through to reach this goal in a spoken conversation. The last step is 'Done' "
                "in the conversation language. Return JSON.",
            },
            {
                "role": "user",
                "content": json.dumps({"goal": goal, "language": locale, "mode": mode}),
            },
        ]
        content, *_ = await self.chat_json("generate", messages, schema, "goal_steps")
        try:
            return [s for s in json.loads(_strip_fences(content)).get("steps", []) if s][:6]
        except (ValueError, AttributeError):
            return []

    async def draft_intros(self, profile: dict, drafts: dict, locale: str) -> dict[str, str]:
        """Polish template introductions; keep the bystander sentence (§8, §15)."""
        props = {
            k: {"type": "string", "maxLength": 400} for k in ("short", "standard", "first_meeting")
        }
        schema = {
            "type": "object",
            "additionalProperties": False,
            "required": list(props),
            "properties": props,
        }
        messages = [
            {
                "role": "system",
                "content": "Rewrite these three introductions for a person whose speech is "
                "affected, in their language, first person, warm and plain. Keep every fact and "
                "never add new ones. The standard and first_meeting versions must still say that "
                "the app speaks for them, that they understand everything, and that the app "
                "listens to help them reply and does not record. Return JSON.",
            },
            {
                "role": "user",
                "content": json.dumps({"language": locale, "profile": profile, "drafts": drafts}),
            },
        ]
        content, *_ = await self.chat_json("generate", messages, schema, "introductions")
        return json.loads(_strip_fences(content))

    # ------------------------------------------------------------- TTS

    async def tts(self, text: str, locale: str, voice: str | None) -> AsyncIterator[bytes]:
        timeout = self.models.timeouts.get("tts", 6.0)
        errors = []
        for model in self.chain("tts"):
            v = voice or self.default_voice(model, locale)
            body: dict[str, Any] = {
                "model": model,
                "input": text,
                "response_format": "mp3",
                "provider": PRIVACY,
            }
            if v:
                body["voice"] = v
            t0 = time.perf_counter()
            sent = False
            try:
                async with self.client.stream(
                    "POST",
                    f"{self.base}/audio/speech",
                    json=body,
                    headers=self.headers,
                    timeout=httpx.Timeout(timeout, read=timeout),
                ) as r:
                    if r.status_code >= 400:
                        await r.aread()
                        errors.append(f"{model}: HTTP {r.status_code}")
                        self._usage("tts", model, (time.perf_counter() - t0) * 1e3, 0.0, False)
                        if voice and r.status_code == 400:
                            voice = None  # the chosen voice may not exist for the next model
                        continue
                    async for chunk in r.aiter_bytes():
                        if chunk:
                            sent = True
                            yield chunk
                # OpenRouter bills TTS per character; cost arrives in the account, not here.
                self._usage("tts", model, (time.perf_counter() - t0) * 1e3, 0.0, True)
                return
            except (httpx.TimeoutException, httpx.TransportError) as e:
                self._usage("tts", model, (time.perf_counter() - t0) * 1e3, 0.0, False)
                errors.append(f"{model}: {type(e).__name__}")
                if sent:
                    break  # partial audio already played; don't start over
        raise ProviderError("tts_failed", "; ".join(errors) or "no TTS model")


def _strip_fences(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else s
        s = s.rsplit("```", 1)[0]
    return s.strip()

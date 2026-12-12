# SpeakMark

SpeakMark helps a person whose speech is hard for others (or machines) to understand take part in spoken conversations. It listens to the people around them — or to a phone menu or voice assistant — and offers four short things to say. The owner chooses by tapping, by keyboard, or by saying one of four trigger sounds (A, K, M, U), and SpeakMark speaks the sentence aloud.

It is a responsive PWA (phone, tablet, desktop) with a Python backend. The full product brief is in [`docs/BRIEF.md`](docs/BRIEF.md); the plan and decisions are in [`docs/PLAN.md`](docs/PLAN.md) and [`docs/DECISIONS.md`](docs/DECISIONS.md).

> **Not for emergencies.** SpeakMark is not designed for emergency calls (999 / 911 / 112).
>
> **Phone calls:** a web app cannot use the microphone during a normal phone call or play audio into it. Run the call on **another device on speaker** (landline, second phone, laptop) and keep SpeakMark next to it.

## Quick start (development)

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22 with pnpm 9.

```bash
cp .env.example .env          # leave OPENROUTER_API_KEY empty for mock mode
make install
make dev-mock                 # backend :8000 + frontend :5173 in mock mode
```

Open http://localhost:5173. The microphone needs HTTPS or `localhost`.

## Commands

| Command | What it does |
|---|---|
| `make dev` / `make dev-mock` | Run backend and frontend (mock mode needs no API key) |
| `make test` | Backend pytest + frontend Vitest |
| `make e2e` | Playwright (starts its own mock backend and preview server) |
| `make lint` / `make format` | ruff, eslint, prettier, tsc |
| `make types` | Regenerate `frontend/src/types/ws.ts` from the backend schemas |
| `make deploy` | Pilot deployment with Docker Compose + Caddy |

## Live mode (OpenRouter)

1. Put your key in `.env`: `OPENROUTER_API_KEY=sk-or-...` and a Fernet key in `SPEAKMARK_DATA_KEY`.
2. For local development without accounts add `SPEAKMARK_REQUIRE_AUTH=0`.
3. `make dev`, open http://localhost:5173 and tap the microphone.
4. Check models and latency against the real API: `cd backend && uv run python scripts/live_check.py --runs 5` (target: options in < 2 s p50).

Model slugs live only in `backend/config/models.yaml`. At startup (and every 6 h, or `POST /api/models/refresh`) the backend checks them against OpenRouter's model lists, logs any that are missing and falls back to the next one. Every request asks OpenRouter for providers that do not keep data (`provider.data_collection = "deny"`). Each call's model, latency and cost (never content) is stored per user.

## Voice ID

Speaker embeddings use ECAPA (`speechbrain/spkrec-ecapa-voxceleb`, CPU, ~16 ms per utterance), installed with the `ml` extra (`make install` does this; Linux uses CPU-only PyTorch wheels). The model downloads once into `backend/pretrained_models/`. Without the extra, a rough MFCC-statistics embedding is used — fine for UI work, not for real verification or clustering.

## Mock mode and the developer panel

With no `OPENROUTER_API_KEY` (or `SPEAKMARK_MOCK=1`) the backend uses scripted providers: no audio or AI calls, a demo profile ("Maria"), and two scripted conversations. Open the developer panel with `?dev=1` or five taps on the logo, then:

- **▶ Northbank phone menu** — Automated mode: a 7-item menu with paging, card digits (personal detail, shown only when the voice pill is green) and goal progress.
- **▶ GP appointment** — People mode: tap **Introduce me**, Dr. Patel and a nurse talk (one turn not addressed to you), **I want to say something**, then type `me good` and tap **Expand**.
- Simulate the owner or a stranger (e.g. two short "Hello?" sounds turn the pill grey), or a turn by Person 1 / Person 2.

## Keyboard

A / K / M / U choose · Space = microphone · J = I want to say something · I = Introduce me · Esc = close

## Status

- [x] Phase 0 — scaffold, health endpoint, i18n with en-GB, en-US, en-IN, de-DE
- [x] Phase 4 — trigger sounds (MFCC + DTW + embedding matcher with a reject class, confirm flow, adaptive templates with consent), trigger-vs-words routing, simple-words expansion from speech or the Expand button, "I heard: …" + Try again; `scripts/eval_letters.py` and `scripts/eval_expansion.py` (see docs/EVALUATION.md)
- [x] Phase 3 — owner voice: enrollment wizard (A/K/M/U × 5, 3 phrases, 5 words, explicit biometric consent), ECAPA voiceprint with per-owner threshold, green/grey state machine with server-side grey rules, re-verify, Person 1/2/3 clustering, rename suggestions, join-in
- [x] Phase 2 — real audio (getUserMedia + Silero VAD AudioWorklet, 16 kHz PCM over the WebSocket) and OpenRouter (discovery, STT → one LLM call → options → streamed mp3 TTS, fallbacks and timeouts, `data_collection: deny`, latency and cost logging, device-voice fallback); tested with audio fixtures and a fake OpenRouter in Chromium
- [x] Phase 1 — UI shell in mock mode: all screens, themes, text sizes, phone/tablet/desktop layouts, both scripted conversations (Playwright, 4 viewports × en-GB/de-DE × tap/keyboard)

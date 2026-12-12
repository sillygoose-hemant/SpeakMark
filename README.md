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

## Mock mode and the developer panel

With no `OPENROUTER_API_KEY` (or `SPEAKMARK_MOCK=1`) the backend uses scripted providers: no audio or AI calls, a demo profile ("Maria"), and two scripted conversations. Open the developer panel with `?dev=1` or five taps on the logo, then:

- **▶ Northbank phone menu** — Automated mode: a 7-item menu with paging, card digits (personal detail, shown only when the voice pill is green) and goal progress.
- **▶ GP appointment** — People mode: tap **Introduce me**, Dr. Patel and a nurse talk (one turn not addressed to you), **I want to say something**, then type `me good` and tap **Expand**.
- Simulate the owner or a stranger (e.g. two short "Hello?" sounds turn the pill grey), or a turn by Person 1 / Person 2.

## Keyboard

A / K / M / U choose · Space = microphone · J = I want to say something · I = Introduce me · Esc = close

## Status

- [x] Phase 0 — scaffold, health endpoint, i18n with en-GB, en-US, en-IN, de-DE
- [x] Phase 1 — UI shell in mock mode: all screens, themes, text sizes, phone/tablet/desktop layouts, both scripted conversations (Playwright, 4 viewports × en-GB/de-DE × tap/keyboard)

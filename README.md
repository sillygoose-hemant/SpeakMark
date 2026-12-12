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

## Status

- [x] Phase 0 — scaffold, health endpoint, i18n with en-GB, en-US, en-IN, de-DE

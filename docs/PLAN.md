# SpeakMark — implementation plan

Short plan derived from `docs/BRIEF.md`. Phases follow brief §20; each ends with tests green, README updated and a commit.

## Architecture in one paragraph

A React PWA talks to a FastAPI backend over one WebSocket per conversation (`/ws/session`, protocol §14) plus a small REST API (§23). The backend owns everything sensitive: the OpenRouter key, the owner voiceprint and trigger templates (Fernet-encrypted in SQLite), green/grey verification, PII gating and usage limits. Every interaction (an utterance, a tap, typed words) becomes an **event** handled by a per-connection `Conversation` object: it runs the turn pipeline (speaker ID → STT → one LLM call → validation/scrubbing → options) and emits server messages. All provider access goes through one `Providers` interface with two implementations: `OpenRouterProviders` (real) and `MockProviders` (scripted, `SPEAKMARK_MOCK=1`). Mock mode exercises the same WebSocket protocol and UI as production, so Playwright tests cover the real client code.

## Backend layout (`backend/app`)

| Module | Responsibility |
|---|---|
| `config.py` | `pydantic-settings` from env (§22) + `config/models.yaml` |
| `db.py`, `models.py` | SQLModel tables: users, invites, auth sessions, settings, profile, introductions, goals, voice profile, letter templates, preference counts, usage |
| `crypto.py` | Fernet helpers for biometric/profile blobs |
| `auth.py`, `admin.py` | invite codes, email + passcode login, httpOnly cookie; admin CLI |
| `providers/` | `base.py` interface; `openrouter.py` (discovery, STT, chat, TTS, fallbacks, timeouts, cost logging); `mock.py` |
| `llm/turn.py`, `prompts/turn.md` | context building (§13.3), strict schema (§13.2), validation, retry, escalate, PII scrub |
| `session/conversation.py` | per-connection state machine, option sets, previous options, menu paging, starters timer |
| `mock/` | scripted conversations (Northbank, GP) per language |
| `speaker/` | `embed.py` (ECAPA, with a lightweight fallback), `status.py` (green/grey), `cluster.py`, `enroll.py` |
| `triggers/` | MFCC + DTW letter matcher, routing rule (trigger vs simple words) |
| `speakable.py` | locale-aware speakable numbers/dates |
| `usage.py` | per-user RPM + daily cost cap |
| `schemas/ws.py` | WS message models → generated `frontend/src/types/ws.ts` |

## Frontend layout (`frontend/src`)

`store/` (Zustand: session, settings) · `ws/` (typed client) · `audio/` (capture worklet, VAD, player, offline fallbacks) · `components/` (header, pill, transcript, option grid, toolbar, mic, sheets, partner view, dev panel, onboarding) · `i18n/` (4 locales) · `styles/` (tokens + themes ported from the brief §17).

## Phases

0. **Scaffold** — monorepo, Compose, `.env.example`, ruff/eslint/prettier, `make test`, `/api/health`, i18n with 4 locales.
1. **UI shell in mock mode** — all screens/states, themes, text sizes, responsive layouts; scripted Northbank + GP conversations driven by `MockProviders`; Playwright on 4 viewports × en-GB/de-DE, tap + keyboard.
2. **Real audio + OpenRouter** — mic + worklet + VAD, WS audio frames, discovery, STT → LLM → options → TTS streaming, fallbacks, `data_collection: deny`, latency/cost logging.
3. **Owner voice** — enrollment wizard + REST, threshold, status machine, server-side grey rules, clustering, rename suggestions, join-in.
4. **Triggers + expansion** — letter matcher, confirm flow, adaptive templates, routing, expansion from speech/typing, `eval_letters.py`, expansion eval harness.
5. **Pilot polish** — menu paging, preference learning, speakable numbers, Show only, Partner view, PWA/offline, accounts/invites/limits, Caddy deploy, delete voice data, consent texts, axe-core in CI.

## Risks / notes

- `docs/ui-mock.html` was not present in the repository; design is ported from the tokens in brief §17 (see DECISIONS.md D-001).
- ECAPA (speechbrain + torch) is heavy; it is an optional install group so tests and mock mode run without it.
- Several model slugs in §12.2 must be verified at startup; discovery falls back automatically.

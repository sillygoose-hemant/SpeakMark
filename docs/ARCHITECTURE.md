# SpeakMark architecture

## Overview

```
 Browser (React PWA)                                   Backend (FastAPI, one process)
 ┌──────────────────────────────┐   WebSocket /ws/session   ┌─────────────────────────────────────────┐
 │ MicVAD (Silero, AudioWorklet)│ ── utterance + PCM16 ───▶ │ Conversation (one per connection)        │
 │  16 kHz speech segments      │                           │  ├ VoiceRouter: ECAPA embed → owner score │
 │ Zustand stores               │ ◀── transcript, options ─ │  │   → green/grey StatusMachine           │
 │ 4-option grid, transcript,   │ ◀── tts_start + mp3 ──── │  │   → OnlineClusterer (Person N)         │
 │ toolbar, sheets, dev panel   │ ── select/join_in/... ──▶ │  ├ OwnerVoice: LetterMatcher (DTW) or    │
 │ TtsPlayer (MediaSource)      │                           │  │   simple words → expansion             │
 │ Offline: SW cache, Speech-   │   REST /api/*             │  ├ run_turn: one strict-JSON LLM call     │
 │ Recognition, speechSynthesis │ ◀───────────────────────▶ │  │   → validate → retry → escalate        │
 └──────────────────────────────┘                           │  │   → postprocess (PII scrub, speakable) │
                                                            │  └ speak(): streamed TTS, 300 ms pause    │
                                                            │ Providers: OpenRouter | Mock (scripted)   │
                                                            │ SQLite: users, invites, sessions, usage,  │
                                                            │   encrypted profile/intros/goals/prefs,   │
                                                            │   encrypted voice profile                 │
                                                            └─────────────────────────────────────────┘
                                                                         │ HTTPS, data_collection: deny
                                                                         ▼
                                                                    OpenRouter (STT, LLM, TTS)
```

## A turn, end to end

1. **Capture.** `frontend/src/audio/capture.ts` runs `@ricky0123/vad-web` (Silero v5 in an AudioWorklet). Each speech segment (16 kHz Float32) becomes PCM16 and is sent as an `utterance` header plus one binary frame. Capture pauses while the app speaks and resumes 300 ms after.
2. **Queue.** `Conversation.handle_utterance` queues utterances; they are processed one at a time so the transcript keeps its order. Anything that arrives while the app speaks (or within 300 ms) is dropped.
3. **Who spoke.** `speaker/router.py` embeds the audio (ECAPA, ~16 ms on CPU) and scores it against the owner's voiceprint. The score always goes through `speaker/status.py` (green after 2 matches, grey on timeout, failed re-verify, or 2 short failed matches while options show). Owner audio goes to `triggers/routing.py`; anyone else is assigned to an online cluster → `Person N`.
4. **Owner audio.** While grey: ignored (one calm notice). If options show and the clip is 0.25–1.2 s, `triggers/matcher.py` (MFCC+deltas, CMVN, DTW against 5 templates per letter, plus per-letter embeddings, with a "not a letter" class) either selects, asks to confirm, or falls through to **simple words**: STT → `heard_simple_words` → `expand`.
5. **Other people's audio.** STT (OpenRouter, keyterms from the menu and names) → `Conversation.other_turn` → one LLM call (`llm/turn.py` builds the context of §13.3; `llm/service.py` validates against the strict schema, retries once, then escalates) → `postprocess` (exactly A/K/M/U, no duplicates, kind fixed per event, PII scrubbed while grey, speakable numbers) → `turn_info`, maybe `rename_suggestion`, and `options` if addressed to the owner.
6. **Choosing.** Tap, keyboard or voice → `select` → `selection`, owner transcript, then `speak()` streams mp3 from OpenRouter TTS (`tts_start`, binary frames, `tts_done`). If no audio can be produced, `tts_done.local` makes the browser use `speechSynthesis`.

## Privacy boundaries

- The OpenRouter key never leaves the backend. Every OpenRouter request sets `provider.data_collection = "deny"`.
- Embeddings, voiceprints, scores and trigger templates never leave the backend.
- While grey, the LLM request contains no profile and no preference hints (`TurnContext.payload`), and options are scanned for profile values anyway (`scrub_pii`).
- Conversations live only in the `Conversation` object; nothing is written to disk. Usage records hold model, latency and cost only.
- Profile, introductions, goals, preferences and the voice profile are Fernet-encrypted at rest (`SPEAKMARK_DATA_KEY`). Enrollment audio stays in memory until the voiceprint is built.

## Mock mode

`SPEAKMARK_MOCK=1` (or no API key) swaps in `providers/mock.py`. `mock/driver.py` plays YAML scripts (`mock/scripts/*.{en,de}.yaml`) through the real `Conversation`, so the UI and protocol are exercised exactly as in production. The developer panel (`?dev=1`) sends `mock_script`, `mock_next` and `mock_inject` messages.

## Extending (designed for, not built)

- **Custom trigger sounds:** templates are keyed by slot with a `labels` map (`speaker/enroll.py`), so a slot can carry any sound.
- **Telephony (e.g. Twilio):** a phone bridge would be another source of `utterance` frames and a sink for TTS audio on the same `Conversation`.
- **"Did you mean…?" recovery and summaries:** new `Event` types in `llm/turn.py` with their own schemas; summaries would need explicit opt-in storage.
- **Voice cloning:** `speak()` already takes the owner's chosen voice only while verified.
- **More languages:** add a locale to `config.LOCALES`, a content YAML, examples prompt, i18n JSON and expansion cases.

## Testing map

| Layer | Where |
|---|---|
| Status machine, speakable numbers, PII scrubbing, schema/fallbacks/privacy flag (respx), clustering, enrollment, letter matcher, routing, usage limits, admin, preferences | `backend/tests/` (pytest) |
| Store logic, option grid, offline helpers, i18n completeness | `frontend/src/**/*.test.ts(x)` (Vitest) |
| Both scripts × tap/keyboard × en-GB/de-DE × 4 viewports; layout incl. WebKit; audio via fake mic + fake OpenRouter; axe-core; PWA/offline | `frontend/e2e/` (Playwright) |
| Real-provider latency and expansion quality (need a key) | `backend/scripts/live_check.py`, `backend/scripts/eval_expansion.py` |

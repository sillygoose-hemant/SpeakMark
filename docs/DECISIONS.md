# Decisions log

Choices made while building, where the brief left room. Newest at the bottom.

**D-001 — UI mock missing.** `docs/ui-mock.html` was not in the repository when the build started. The visual design is built from the tokens in brief §17 (font, letter colours, status colours, theme gradients, text sizes, motion list) in a style consistent with them. If the mock is added later, compare and adjust `frontend/src/styles/tokens.css` and component CSS.

**D-002 — One `Providers` interface, mock and real.** Mock mode (`SPEAKMARK_MOCK=1`) swaps OpenRouter for a scripted provider behind the same WebSocket protocol, so the frontend has no mock-specific code path except the dev controls. Scripted conversations advance on owner actions; partner turns not addressed to the owner advance after a short delay (`SPEAKMARK_MOCK_DELAY_MS`).

**D-003 — Protocol extensions for mock/dev.** Added client messages `mock_script {name}`, `mock_next {}` and `mock_inject {speaker, text}` (accepted only when mock mode or dev mode is on) to drive scripts and simulate speakers from the developer panel.

**D-004 — ECAPA is optional.** `speechbrain`/`torch` are in the `ml` dependency group. Without them the backend uses a deterministic MFCC-statistics embedding (`speaker/embed.py: FallbackEmbedder`) so tests, CI and mock mode stay light. Production images install `ml`.

**D-005 — React 18 and TypeScript 5.** The brief fixes React 18; TypeScript is pinned to 5.x because the lint toolchain does not support the native TS 7 compiler yet.

**D-006 — Recording-consent law (for legal review).** Recording-consent rules differ by region (e.g., two-party consent in some US states, §201 StGB in Germany). SpeakMark does not record or store conversation audio or transcripts; the pilot relies on the bystander notice in the introduction. This must be reviewed by a lawyer before any public launch.

**D-007 — No Docker on the build machine.** Compose files and `make deploy` are written and linted but were not executed during the build; the app is tested directly with uv/pnpm.

**D-008 — More protocol extensions.** Server messages `ready`, `mode`, `speakers`, `tts_start`, `busy` and `goal`, plus fields on `options` (`needs_reply`, `source_text`, `has_previous`, `unclear`) and `speaker_status` (`threshold`, `last_verified`, `has_profile`, `reason`). Client messages `settings` and `set_locale`. All are marked "ext" in `backend/app/schemas/ws.py`.

**D-009 — Goal progress.** The strict LLM schema (§13.2) has no progress field, so it is left unchanged. Steps come from the saved goal template; free-text goals ask the provider for steps (Phase 2). A step is marked done when its words appear in what was just said or chosen. Mock scripts set progress explicitly.

**D-010 — WebKit e2e is read-only.** On the build machine, headless WebKit never fires `requestAnimationFrame`, so Playwright's click actionability checks time out. The WebKit project therefore runs `@layout` tests that only read the page (grid positions, target sizes, nothing off-screen). Chromium runs all interaction tests at all four viewports.

**D-011 — First sign-in.** An admin creates an invite for an email. The first sign-in takes email + invite code + a new passcode (≥ 6 characters) and creates the account; later sign-ins use email + passcode. Without auth (mock mode or `SPEAKMARK_REQUIRE_AUTH=0`) a single local user is used.

**D-012 — Locale files.** `en-US.json` and `en-IN.json` hold only strings that differ from `en-GB` (spelling, emergency numbers, postcode wording) and are merged over it. A Vitest check makes sure every locale resolves every key and that every static `t("…")` key used in code exists.

**D-013 — Menu paging keeps 4 cards.** A last menu page with fewer than 3 remaining items is padded with "Please repeat the menu." / "Speak to an adviser."; U becomes "Back to the first choices".

**D-014 — "Add a goal" placement.** To keep the mic on screen on short phones (390×664 in Safari), the goal bar only shows once a goal is set; "Add a goal or topic" sits in the empty transcript.

**D-015 — German register.** The German UI uses "Sie". Generated replies follow the owner's style setting (formal → "Sie"; casual may use "du" if the other person does).

**D-016 — Audio fixtures are synthetic.** Phase 2–4 fixtures are generated with macOS `say` (`backend/scripts/make_fixtures.sh`); the browser test feeds one to Chromium's fake microphone and the backend talks to `tests/fake_openrouter.py`. The real-provider latency target (< 2 s p50) is checked with `scripts/live_check.py`, which needs a key and was not run during the build (no key available).

**D-017 — VAD output is the "AudioWorklet 16 kHz PCM" path.** `@ricky0123/vad-web` already runs an AudioWorklet and resamples to 16 kHz; its speech segments are sent as PCM16. Assets (model, worklet, ONNX wasm) are copied to `public/vad/` at build time and served same-origin.

**D-018 — When the server can't speak.** If the daily cap is reached or every TTS model fails before any audio, `tts_done.local = true` tells the browser to use `speechSynthesis`, so the owner is never left silent.

**D-019 — Usage limits.** RPM is an in-memory sliding window per user (fine for one backend process); the daily cap sums `UsageRecord.cost` for today (UTC). TTS cost is not returned by the speech endpoint, so it is logged as 0 and the cap is slightly optimistic.

**D-020 — ECAPA measured on fixtures.** With synthetic voices, ECAPA same-speaker scores are 0.44–0.80 (mean 0.63) and different-speaker scores ≤ 0.32. At the brief's cluster threshold 0.6, 17/18 interleaved turns are clustered correctly (94%; the miss is a spurious new cluster), meeting the ≥ 90% target. The MFCC fallback cannot separate voices (different-speaker mean 0.91), so it is development-only and the clustering/verification tests require ECAPA (CI installs the `ml` extra). Real-voice numbers must be re-measured with pilot recordings.

**D-021 — Status is sent before the transcript.** The router scores each utterance (and sends `speaker_status`) before STT, so the pill updates as soon as possible. Re-verify collects the next 4 utterances or 15 s, passes with ≥ 3 owner matches, and sends `reverify_state` before the new status.

**D-022 — Enrollment audio stays in memory.** Clips live in an in-memory session (30-minute expiry) and are discarded at `finish` (success or failure). Only the voiceprint, threshold and trigger templates (MFCC sequences + per-letter mean embeddings) are stored, Fernet-encrypted.

**D-023 — Trigger matcher baseline (synthetic).** On the synthetic owner (macOS "Aman" voice, 5 templates per letter at different speaking rates, held-out clip at another rate): DTW distance to the right letter 2.2–4.2 vs 5.5–6.6 to the others; embedding similarity 0.77–0.86 vs ≤ 0.62. A fifth "not a letter" class (distance 4.8, similarity 0.6) rejects the words yes/no/good/help/thanks. With temperatures DTW 0.5 / embedding 0.12, all 4 held-out letters are selected and all 5 words rejected; `eval_letters.py` leave-one-out on 24 clips ≥ 90%. **The real accuracy target is set after pilot recordings** (docs/EVALUATION.md).

**D-024 — Unsure letters.** §9.2 says "otherwise treat as simple words" and §11 says "otherwise need_confirm". Both apply: a trigger-length utterance whose best letter is plausible (confidence ≥ 0.45) gets `need_confirm`; anything less confident goes to simple words. Only a tap that confirms the highlighted guess adds a template, and only with the "improve trigger sounds" setting on.

**D-025 — Option-set kind is enforced by event.** join_in → contribution, expand → expansion, starters → starter, whatever the model returns, so headers and behaviour stay right.

**D-026 — Expansion check needs a key.** `scripts/eval_expansion.py` runs 30 cases × 4 locales (en cases for en-GB/en-US/en-IN) and grades with the `escalate` model. It was not run during the build (no key); the grading logic is unit-tested offline. Set `SPEAKMARK_LIVE_EVAL=1` to run it under pytest.

**D-027 — Lighthouse PWA category.** Lighthouse 12 removed the PWA category, so the "PWA ≥ 90" criterion is covered by `e2e/pwa.spec.ts` instead (installable manifest with 192/512/maskable icons, service worker, works offline after the first visit). Lighthouse 12.8 on the built app: performance 99, accessibility 100, best practices 100, SEO 91 → 100 after adding `robots.txt` (which disallows indexing for the private pilot).

**D-028 — Offline fallback scope.** Offline there is no AI: cached starters, quick phrases, typed sentences and generic replies, spoken with `speechSynthesis`; others' speech is shown via the browser's `SpeechRecognition` where available (Chrome, Safari). Expand is unavailable offline and says so. The VAD model is not precached (the offline path doesn't use it).

**D-029 — Preference learning.** Choices are counted per set kind and per intent (not for menus or sensitive options), only while green and with the setting on; a phrasing becomes a hint after 2 picks in that situation (3 overall). Up to 5 hints go to the LLM, only while green.

**D-030 — Layout limits.** At Extra large text on short phones the controls can extend below the fold; the page scrolls. The speaker pill never shrinks: on phones the mode switch shows icons only (the words remain the accessible names).

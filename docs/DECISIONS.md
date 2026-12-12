# Decisions log

Choices made while building, where the brief left room. Newest at the bottom.

**D-001 — UI mock missing.** `docs/ui-mock.html` was not in the repository when the build started. The visual design is built from the tokens in brief §17 (font, letter colours, status colours, theme gradients, text sizes, motion list) in a style consistent with them. If the mock is added later, compare and adjust `frontend/src/styles/tokens.css` and component CSS.

**D-002 — One `Providers` interface, mock and real.** Mock mode (`SPEAKMARK_MOCK=1`) swaps OpenRouter for a scripted provider behind the same WebSocket protocol, so the frontend has no mock-specific code path except the dev controls. Scripted conversations advance on owner actions; partner turns not addressed to the owner advance after a short delay (`SPEAKMARK_MOCK_DELAY_MS`).

**D-003 — Protocol extensions for mock/dev.** Added client messages `mock_script {name}`, `mock_next {}` and `mock_inject {speaker, text}` (accepted only when mock mode or dev mode is on) to drive scripts and simulate speakers from the developer panel.

**D-004 — ECAPA is optional.** `speechbrain`/`torch` are in the `ml` dependency group. Without them the backend uses a deterministic MFCC-statistics embedding (`speaker/embed.py: FallbackEmbedder`) so tests, CI and mock mode stay light. Production images install `ml`.

**D-005 — React 18 and TypeScript 5.** The brief fixes React 18; TypeScript is pinned to 5.x because the lint toolchain does not support the native TS 7 compiler yet.

**D-006 — Recording-consent law (for legal review).** Recording-consent rules differ by region (e.g., two-party consent in some US states, §201 StGB in Germany). SpeakMark does not record or store conversation audio or transcripts; the pilot relies on the bystander notice in the introduction. This must be reviewed by a lawyer before any public launch.

**D-007 — No Docker on the build machine.** Compose files and `make deploy` are written and linted but were not executed during the build; the app is tested directly with uv/pnpm.

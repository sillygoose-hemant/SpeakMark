# SpeakMark — build brief for Claude Code (v2)

You are implementing **SpeakMark**, a web app (installable PWA for phone, tablet and desktop) with a Python backend. Read this whole brief first, then open `docs/ui-mock.html` in a browser: it is a working clickable mock of the visual style and the core reply loop. Write a short implementation plan in `docs/PLAN.md`, then build phase by phase (section 20), running tests and committing at the end of each phase.

Only stop to ask a question if something is truly blocking. Otherwise choose the most reasonable option, record it in `docs/DECISIONS.md`, and continue.

> The mock shows the visual design, themes, the 4-option grid, the speaker pill and the reply loop on a phone-menu call. Features added in this brief (idle starters, introductions, several speakers, "join in", simple-words expansion, tablet layout, languages) are **not** in the mock yet: build them from this text, in the same visual style.

---

## 0. Decisions already made

| Topic | Decision |
|---|---|
| Settings covered in v1 | **Both**: conversations with people *and* automated voice systems (phone menus, voice assistants, kiosks). *(Assumed — the product owner may change this.)* |
| Devices | Phone, tablet and desktop/laptop browsers, as one responsive PWA. |
| Owner speech features in v1 | Tap to choose; fixed trigger sounds **A, K, M, U**; **simple-words expansion** ("me good" → 4 full sentences). |
| Later, not v1 | "Did you mean…?" recovery of full attempted sentences; custom trigger sounds per user; end-of-conversation summaries; placing phone calls through a telephony service (e.g., Twilio); voice cloning. Keep the data model and interfaces ready for these. |
| Hosting | **Pilot**: one deployment for a small invited group, the product owner's server-side OpenRouter key, per-user usage limits. |
| Languages / regions | **English (UK), English (US), English (India), German (Germany)**: `en-GB`, `en-US`, `en-IN`, `de-DE`. |
| Phone calls in v1 | A web app cannot use the microphone during a normal phone call or play audio into it. v1 supports calls only when the call runs on **another device on speaker** (landline, second phone, laptop) with SpeakMark next to it. State this in onboarding and the README. |

---

## 1. Problem statement

> As a person with a speech pathology, when I am interacting with a voice AI system without a human fallback, I am misunderstood and cannot complete my task.
>
> What I want is a way to translate my speech into something others understand, like a mobile app, so I can carry it with me and use it anywhere — instead of depending on other humans, not interacting with AI systems at all, or being discouraged.

Clarified scope: the system listens to a conversation between **two or more people** (or a person and a voice system). The person with the speech impairment is the **owner** of the device and the only person the app speaks for. The app helps the owner start, join and respond in the conversation with very little speaking effort.

## 2. Who it is for

**Owner (primary user):** adults whose understanding of language is intact but whose speech is hard for people and machines to understand. Typical causes: dysarthria (stroke, brain injury, Parkinson's, MS, ALS/MND, cerebral palsy), apraxia of speech, severe stuttering, voice disorders. They can hear and understand others, read short text quickly, and tap a large button or make a short sound. Speaking is effortful and tiring, so choosing is easier than saying. Many also have hand tremor or weakness.

**Conversation partners:** family, friends, doctors, shop staff, colleagues. They install nothing.

**Helper (optional):** a carer or speech therapist who helps with setup (enrollment, profile, introductions).

**Not targeted in v1:** aphasia affecting comprehension or reading; users who cannot tap or make any reliable sound (switch access later); children.

Design personas (fictional): *Maria, 52*, dysarthria after a stroke, uses her phone one-handed. *Tom, 67*, Parkinson's, quiet slurred voice that worsens with fatigue, tremor makes typing hard. *Aisha, 34*, severe stutter; voice assistants time out on her.

## 3. How it is used

| Setting | Mode | Typical device placement |
|---|---|---|
| Face to face: GP, pharmacy counter, shop, taxi, family table, small meeting | **People** | Phone in hand, or tablet on the table |
| Voice assistants, kiosks, drive-throughs | **Automated system** | Device near the speaker/kiosk |
| Phone menus / bots | **Automated system** | Call on another device on speaker, SpeakMark next to it |
| Video calls | **People** | SpeakMark device next to the laptop |

## 4. End-to-end flow

**Setup (once, optionally with a helper)**
1. Consent and privacy explanation (section 15).
2. Voice enrollment: trigger sounds A, K, M, U × 5 each, plus 3 short phrases and 5 common short words the owner uses ("yes", "no", "good", "help", "thanks", in the owner's language).
3. Profile: name, preferred name, chosen personal facts (each marked personal/sensitive or not), conversation style (formal ↔ casual; short ↔ fuller replies), language/region.
4. Introductions: the app drafts three from the profile (short, standard, first-meeting); the owner edits and saves them.
5. Saved goals (optional): e.g., "Report a lost card", "Repeat prescription".

**Each conversation**
1. Open the app. The **idle screen** shows 4 conversation starters (section 7.1) plus the **Introduce me** button. Speech detection is off until the owner turns it on.
2. Choose mode (**People** / **Automated system**) and optionally a goal or topic.
3. Optionally tap **Introduce me**: the app speaks the chosen introduction and shows it in large text. The introduction mentions that the app is listening to help (bystander notice).
4. Turn on speech detection. The app splits audio into turns, identifies the owner by voice and labels everyone else **Person 1, Person 2…** (renamable; the app offers a rename when someone says "I'm Sam").
5. For each turn by someone else: transcribe → classify (question / statement / prompt) → decide whether it is **addressed to the owner** → if so, show 4 replies addressed to that person.
6. The owner can at any time:
   - **choose** a reply by tap, keyboard, or trigger sound;
   - tap **I want to say something** to get 4 contributions on the current topic (optionally speaking a floor-holding phrase first: "Can I add something?");
   - **say or type a few simple words** ("me good", "pain knee") to get 4 full sentences with that meaning (section 7.4);
   - use a quick phrase, or type and speak a sentence as is.
7. The app speaks the chosen sentence, shows it in the transcript (and in large text on request), pauses its own listening while speaking, then resumes.
8. The owner ends the conversation; nothing is stored by default.

## 5. Devices and layouts

One responsive PWA. Match the mock's style.

- **Phone (≤ 760 px):** full screen, as in the mock. Settings and status in bottom sheets.
- **Tablet (761–1199 px, portrait or landscape):** two columns in landscape: transcript on the left, options + controls on the right; single column in portrait with larger option cards (≥ 110 px tall). Optional **Partner view**: a toggle that shows the owner's last spoken sentence in very large text on the half of the screen facing the other people (for a tablet lying on a table; the partner half is rotated 180°).
- **Desktop/laptop (≥ 1200 px):** framed phone-like app centred, with the developer panel available beside it (section 17).
- Must work in current Safari (iOS/iPadOS/macOS), Chrome (Android/desktop), Edge and Firefox. Microphone needs HTTPS (or localhost).

## 6. Tech stack and repository

```
speakmark/
  frontend/   React 18 + TypeScript + Vite, PWA (vite-plugin-pwa), Zustand, CSS variables/modules, i18next
  backend/    Python 3.12, FastAPI, uvicorn, Pydantic v2, SQLModel (SQLite), httpx
  docs/       ui-mock.html, BRIEF.md (this file), PLAN.md, DECISIONS.md, ARCHITECTURE.md
  deploy/     Caddyfile (HTTPS), docker-compose.prod.yml
  docker-compose.yml  .env.example  Makefile  README.md
```
- Browser audio: `getUserMedia` + `AudioWorklet` (16 kHz mono PCM), VAD with `@ricky0123/vad-web` (Silero).
- Backend audio/ML (CPU is fine): `speechbrain` (ECAPA embeddings), `librosa` (MFCC), `numpy`, a small DTW implementation, `scikit-learn` (clustering helpers).
- Package managers: `pnpm` (frontend), `uv` (backend). Lint/format: ruff, eslint, prettier.

## 7. Option sets — what the 4-option grid shows

The grid always shows exactly 4 options in fixed positions: **A** top-left, **K** top-right, **M** bottom-left, **U** bottom-right, with fixed letter colours. Each option set has a `kind`:

| kind | When | Source |
|---|---|---|
| `starter` | Idle, or no one has spoken for 20 s | 7.1 |
| `reply` | Someone else's turn is addressed to the owner (or "unsure") | 7.2 |
| `contribution` | Owner taps **I want to say something** | 7.3 |
| `expansion` | Owner says or types simple words | 7.4 |
| `menu` | Automated system lists choices | 7.5 |

**Shared rules for all kinds**
- **Fixed slot roles:** **A = best guess / most likely**, **U = safe or clarifying option** (repeat, more time, ask why, "something else"), K and M = clearly different alternatives.
- Each option under 12 words (German: under 14), natural first person, in the conversation language, easy for TTS.
- Use the owner's conversation style (formal/casual, short/fuller).
- Personal facts only when the speaker pill is **green** (section 10). Never invent facts not in the profile or conversation.
- Numbers, dates, card endings and postcodes: on screen in normal form; send TTS a speakable form (e.g., "four, eight, two, one").
- Options stay until chosen or replaced; there is no timer. When a new set replaces an unchosen one, keep a **Previous options** link that restores the last set.
- Statements that need no reply: show their options faded with a "No reply needed" label.
- Sensitive options (personal facts) get a **Show only** action: display in large text without speaking.

### 7.1 Starters (idle)
4 conversation starters chosen for the current mode, goal, time of day, number of people detected, and language. Examples (People mode, no goal, morning): A "Good morning, how are you?", K "Nice to meet you.", M "Can I ask you something?", U "Excuse me, I need some help." A **refresh** button generates another 4. Starters are generated by the LLM with a cached default set per locale for instant display and offline use.

### 7.2 Replies
Generated when someone else's turn is addressed to the owner (or addressing is unsure and it's a question). Replies may name the person ("Yes please, Sam"). When the turn is not addressed to the owner, no options pop up; the **I want to say something** button gently pulses once instead.

### 7.3 Contributions ("I want to say something")
4 things the owner could add on the current topic, based on the last turns, goal and profile. The owner can enable "speak a floor-holding phrase first" (default on in People mode): the app immediately says "Can I add something?" (localized) while the options are generated.

### 7.4 Simple-words expansion
The owner says or types a few words; the app returns 4 full sentences with **the same meaning**, differing only in length, tone, or an added polite follow-up — never adding facts.

Example — partner asks "How are you, Maria?", owner says **"me good"**:
A "I'm doing well, thank you." · K "I'm good, thanks. How about you?" · M "I'm fine today, thanks for asking." · U "Good, thanks. It's nice to see you."

- With no question before it, the words become a statement or opener.
- If recognition is unclear, show what was heard ("I heard: *me good*") with **Try again**; U becomes "Sorry, let me try that again."
- The text box has two buttons: **Speak** (say exactly what was typed) and **Expand** (turn the typed words into 4 sentences).

### 7.5 Menus with more than 4 choices (Automated system mode)
Extract all menu items. Show the 3 most relevant (based on goal and context) in A, K, M; **U = "More choices…"**, which pages to the next items on screen without speaking. Options use the menu's own words or numbers ("Billing", "Option two").

### 7.6 Learning preferences (on device, green only)
Count which options the owner picks per situation (e.g., greeting replies, yes/no). Send up to 5 preferred phrasings as hints to the LLM. Stored encrypted, deletable, never used while grey.

## 8. Introductions

- Three saved introductions (short / standard / first meeting), drafted from the profile by the LLM and edited by the owner, per language.
- Standard example (en-GB): "Hi, I'm Maria. My speech is affected by a stroke, so this app speaks for me. I understand everything, so please talk to me, not the phone. It listens to help me reply and doesn't record."
- The **Introduce me** button is always on the idle screen and in the conversation toolbar; long-press chooses which version.
- Spoken by TTS and shown in large text (Partner view on tablets).

## 9. Listening, speakers and speech detection

### 9.1 Speech detection controls
- Main **mic toggle** (big button, as in the mock): turns all listening on/off. States: off, listening, hearing, thinking, choosing, speaking.
- Two sub-switches in the toolbar (on by default): **Listen to others** and **Listen to me** (trigger sounds and simple words). Turning off "Listen to me" makes the app tap-only for the owner while still following the conversation.
- Listening pauses while the app speaks and for 300 ms after.
- **Mic input:** use the device's built-in mic by default and offer a **mic picker** in Settings. Warn that Bluetooth earbuds switch the mic to the earbuds, which hear the owner but not the room.

### 9.2 Turn pipeline (backend)
Each VAD utterance → ECAPA embedding → compare with the owner's voiceprint:
- **Owner** (score ≥ owner threshold): update verification (section 10), then decide: **trigger sound** (section 11) or **simple words** (section 7.4). Rule: if options are showing, the utterance is 0.25–1.2 s, and the letter matcher confidence ≥ 0.7 with margin ≥ 0.15 → trigger; otherwise treat as simple words (STT → expansion). If "Listen to me" is off, ignore.
- **Someone else:** assign to a speaker cluster (online clustering of embeddings, cosine ≥ 0.6 to an existing cluster centroid, else new cluster; max 6 clusters per conversation) → **Person N** → STT → LLM classification (section 12) → maybe options.
- Rename: when the LLM detects a self-introduction ("I'm Sam"), send `rename_suggestion`; the owner confirms with one tap. Names and clusters live only for the current conversation.

## 10. Owner verification — green / grey indicator

Runs locally on the backend; never sent to OpenRouter.

**Enrollment:** ECAPA (`speechbrain/spkrec-ecapa-voxceleb`) mean voiceprint from all enrollment clips. Per-owner threshold from genuine scores (each clip vs. mean of the others): `threshold = clamp(mean − 2·std, 0.45, 0.80)`.

**State machine** (`backend/app/speaker/status.py`, values configurable):
- **Green (verified)** after **2 consecutive** owner matches.
- **Grey (unknown)** when: no voice profile; **60 s** with no owner match; a failed **re-verify** attempt; or **2 consecutive failed matches on short trigger-like utterances while options are showing** (one short "Hello?" from another person must not turn it grey).
- Other people's speech never changes the status.

**While grey (enforced server-side):** voice selection and "Listen to me" actions disabled (tap still works); profile facts excluded from LLM context and scrubbed from options (`pii_hidden: true`; UI shows "Personal detail hidden until voice is verified"); preference hints not used; default voice only.

**UI:** header pill — green dot + "<preferred name> ✓" / grey dot + "Unknown" (always icon + text; `aria-live`). Tap → status sheet: status, last score, threshold, last verified, streak, what is enabled, **Re-verify** (owner says A K M U).

## 11. Trigger sounds (A, K, M, U)

Fixed letters in v1, pronounced in the owner's language (in German: "ah", "kah", "em", "uh"). Do not rely on general STT for these.
- MFCC (13 + deltas, CMVN) + DTW against the owner's 5 templates per letter (mean of best 3), combined with cosine similarity to per-letter mean embeddings → softmax → `best_key`, `confidence`, `margin`.
- `confidence ≥ 0.7 and margin ≥ 0.15` → select. Otherwise `need_confirm`: highlight the best guess; one tap confirms.
- With consent, add confirmed utterances to templates (keep newest 15 per letter).
- Data model keyed by slot (A/K/M/U) with a `label` field, so custom sounds can be added later without migration pain.

## 12. OpenRouter integration

Server-side key `OPENROUTER_API_KEY` only; never sent to the browser. Headers `HTTP-Referer` and `X-Title: SpeakMark`. On every chat request set `provider: { data_collection: "deny" }` so only providers that do not store prompts are used; same for audio endpoints where supported.

### 12.1 Model discovery (startup, cached 6 h, `POST /api/models/refresh`)
- Text: `GET https://openrouter.ai/api/v1/models`
- Speech-to-text: `GET https://openrouter.ai/api/v1/models?output_modalities=transcription`
- Text-to-speech + voices: `GET https://openrouter.ai/api/v1/audio/speech/models`
Validate configured defaults against these lists; warn clearly and fall back if a slug is missing. Model slugs live only in `backend/config/models.yaml`.

### 12.2 Defaults per task (verify every slug against discovery)
```yaml
stt:        { primary: openai/whisper-large-v3-turbo, fallback: [openai/gpt-transcribe, deepgram/nova-3] }
understand: { primary: openai/gpt-oss-120b, fallback: [google/gemini-3.5-flash-lite, anthropic/claude-haiku-4.5], provider_sort: latency }
generate:   { primary: openai/gpt-oss-120b, fallback: [google/gemini-3.5-flash-lite, anthropic/claude-haiku-4.5], provider_sort: latency }
escalate:   { primary: anthropic/claude-sonnet-4.6 }
tts:        { primary: google/gemini-3.8-flash-tts, fallback: [openai/gpt-4o-mini-tts-2025-12-15, mistralai/voxtral-mini-tts-2603] }
voices:     # chosen at startup from /audio/speech/models by language; owner can change
  en-GB: auto
  en-US: auto
  en-IN: auto
  de-DE: auto
```
Use one LLM call per turn where possible (understand + generate together, schema 13.2). Measure STT accuracy per locale during the pilot (especially en-IN and de-DE) and allow a per-locale STT override in config.

### 12.3 Calls
- **STT:** `POST /api/v1/audio/transcriptions` `{ model, input_audio: { data: <base64 wav>, format: "wav" }, language: "en"|"de" }`. Pass recent context/keyterms where supported (menu items just heard, people's names, the owner's common words for owner utterances).
- **LLM:** `POST /api/v1/chat/completions` with `models: [primary, ...fallback]`, `provider: { sort: "latency", data_collection: "deny" }`, `temperature: 0.3`, `response_format: { type: "json_schema", json_schema: { name: "speakmark_turn", strict: true, schema } }`. Validate with Pydantic; retry once; then `escalate`.
- **TTS:** `POST /api/v1/audio/speech` `{ model, input, voice, response_format: "mp3" }`; stream to the client.
- Timeouts: STT 6 s, LLM 5 s, TTS 6 s; on timeout try the next fallback. Log model, latency and `usage`/cost for every call.

## 13. LLM instructions and schema

### 13.1 System prompt (`backend/app/prompts/turn.md`, localized examples per language)
```
You help a person with a speech disability (the OWNER) take part in a spoken conversation.
You get: the mode (people | automated_system), the conversation language, the owner's style,
the goal/topic if any, the recent turns with speaker labels, the latest event, whether the
owner's profile may be used (profile_allowed), the profile if allowed, and preference hints.

Events:
- other_turn: someone else spoke. Classify it, decide if it is addressed to the owner
  (yes | no | unsure), and if a reply makes sense write 4 replies (kind "reply").
- join_in: the owner wants to add something. Write 4 contributions on the current topic.
- expand: the owner said or typed simple words. Write 4 full sentences with the SAME meaning,
  varying only length, tone, or a polite follow-up. Never add facts.
- starters: nobody is talking. Write 4 conversation starters suited to mode, goal and context.

Rules for every option set:
- Exactly 4 options for keys A, K, M, U. A = most likely / best guess. U = safe or clarifying
  (repeat, more time, ask why, something else). K and M clearly different alternatives.
- Under 12 words (German: 14), first person, natural, in the conversation language.
- People mode: warm and natural; you may address the person by name. Automated-system mode:
  short, clear, use the system's own menu words or numbers.
- If a menu offers more than 4 choices, list all of them in menu_items, put the 3 most
  relevant in A, K, M, and make U "More choices…".
- Personal facts only if profile_allowed is true; otherwise offer a safe alternative and set
  pii_hidden=true. Never invent personal facts.
- If speech was unclear or cut off, make U "Sorry, could you repeat that?" (or for expand:
  "Sorry, let me try that again.").
- If someone introduces themselves, return their name in detected_name.
Return only JSON matching the schema.
```

### 13.2 JSON schema (strict)
```json
{
  "type": "object", "additionalProperties": false,
  "required": ["kind","utterance_type","addressed_to_owner","needs_reply","intent","confidence","detected_name","menu_items","options"],
  "properties": {
    "kind": { "enum": ["reply","contribution","expansion","starter","menu","none"] },
    "utterance_type": { "enum": ["question","statement","prompt","none"] },
    "addressed_to_owner": { "enum": ["yes","no","unsure","n/a"] },
    "needs_reply": { "type": "boolean" },
    "intent": { "type": "string", "maxLength": 80 },
    "confidence": { "type": "number", "minimum": 0, "maximum": 1 },
    "detected_name": { "type": ["string","null"], "maxLength": 40 },
    "menu_items": { "type": "array", "items": { "type": "string", "maxLength": 60 }, "maxItems": 12 },
    "options": {
      "type": "array", "minItems": 0, "maxItems": 4,
      "items": {
        "type": "object", "additionalProperties": false,
        "required": ["key","text","speakable","pii_hidden","sensitive"],
        "properties": {
          "key": { "enum": ["A","K","M","U"] },
          "text": { "type": "string", "maxLength": 100 },
          "speakable": { "type": "string", "maxLength": 160 },
          "pii_hidden": { "type": "boolean" },
          "sensitive": { "type": "boolean" }
        }
      }
    }
  }
}
```
Server checks: if options are present there are exactly 4 with keys A, K, M, U in order; no duplicate texts; when `profile_allowed=false`, scan option texts for any profile value and replace with a safe option (defence in depth); `kind: none` / no options when `addressed_to_owner = no` for an `other_turn`.

### 13.3 Context per call
Last 10 turns with speaker labels, the event, mode, language, goal, owner style, `profile_allowed`, profile (only if allowed), preference hints (only if allowed), people's names in this conversation.

## 14. WebSocket protocol (`/ws/session`)

JSON messages; audio as a JSON header followed by one binary frame. Shared definitions in `backend/app/schemas/ws.py`, generated TS types in `frontend/src/types/ws.ts`.

**Client → server:** `hello {user_id, locale, settings}` · `set_mode {mode}` · `set_goal {text|null}` · `listen {others: bool, me: bool}` · `mic {on}` · `utterance {id, duration_ms, sample_rate, format}` + binary · `select {set_id, key, via: tap|key|voice}` · `more_choices {set_id}` · `join_in {}` · `expand_text {text}` · `say_text {text, via: quick|typed|intro|starter}` · `introduce {version}` · `request_starters {}` · `previous_options {}` · `rename_speaker {speaker_id, name}` · `reverify {}` · `end_conversation {}`

**Server → client:** `transcript {turn_id, speaker: {id, label, is_owner}, text}` · `turn_info {turn_id, utterance_type, addressed_to_owner, intent}` · `options {set_id, kind, addressed_to: speaker_id|null, options[], menu_page?}` · `heard_simple_words {text, confidence}` · `speaker_status {status, score, since, streak}` · `selection {set_id, key, confidence}` · `need_confirm {set_id, best_key, confidence}` · `rename_suggestion {speaker_id, name}` · `tts_audio` (binary) + `tts_done {text}` · `pipeline {step, detail, ms, model}` · `usage_limit {remaining}` · `error {code, message, retryable}`

## 15. Privacy, consent and safety

- **Owner consent** at onboarding, in plain language: what is stored, that other people's speech is sent to AI providers through OpenRouter (only providers that don't keep data), and how to delete everything.
- **Bystanders:** the introduction mentions that the app listens and does not record. Nothing is recorded or stored by default; transcripts live in memory for the conversation and are discarded at the end.
- **Biometric data:** voiceprints and templates are biometric/special-category data under UK GDPR and EU GDPR (Germany), India's DPDP Act, and US state laws (e.g., Illinois BIPA, Texas, Washington). Explicit consent, stated purpose, encryption at rest (Fernet, key in env), one-tap **Delete my voice data** (`DELETE /api/voice`), no raw audio kept after enrollment features are computed.
- Voice ID is for routing and privacy gating, not authentication.
- **Not for emergencies:** onboarding and README state that SpeakMark is not designed for emergency calls (999 / 911 / 112).
- Recording-consent laws differ by region; because nothing is recorded or stored, the pilot relies on the bystander notice. Note this in `docs/DECISIONS.md` for legal review before any public launch.

## 16. Languages and regions

- Locales: `en-GB`, `en-US`, `en-IN`, `de-DE`. Owner chooses at setup; can switch per conversation.
- All UI strings, quick phrases, default starters, floor-holding phrases, introductions and consent text in i18next resource files per locale (German translated fully, not machine-only — mark strings needing native review in `docs/i18n-review.md`).
- Locale drives: STT `language`, TTS voice, LLM conversation language, date/number/currency formats (`Intl`), speakable number forms, example content.
- Default quick phrases (en): "Please repeat that", "Please speak more slowly", "Give me a moment", "One at a time, please", "Please talk to me, not the phone", "Can I speak to a person?" (Automated mode). Owner can edit (max 8).

## 17. UI requirements

Port the mock's design system exactly: Atkinson Hyperlegible (self-hosted via `@fontsource/atkinson-hyperlegible`); letter colours A `#2f6fe4`, K `#e8590c`, M `#8b47e0`, U `#0a9cab`; status green `#1f9d55`, grey `#8a9399`; themes **Sunrise** (default, `#ff5a3c → #ffa41b`), **Ocean** (`#0061ff → #00b4d8`), **Berry** (`#d61f8a → #ff6a5c`), **Lagoon** (`#0f3b48 → #0c8f9c`), **Midnight** (always dark, `#1d2b6b → #1f7a8c`), **High contrast**; text sizes Normal / Large (×1.14) / Extra large (×1.3); motion (waveform, typing dots, option pop-in, tap ripple, progress glow, confetti on goal completion) — all off under `prefers-reduced-motion`.

Main screen elements:
- Header: logo, speaker pill, mode switch (People / Automated), settings.
- Goal line + progress tracker (shown when a goal is set; steps inferred by the LLM or from saved goal templates).
- Transcript: bubbles coloured per speaker (Person 1, 2… each a distinct tint; owner's bubbles in the theme colour), turn tags (Question / Statement / Menu prompt), "addressed to you" marker, "Show to person" / "Show only" on owner bubbles.
- 4-option grid with a small header naming the set ("Reply to Sam", "Say something", "From 'me good'", "Start a conversation", "Menu choices 1–3 of 7"), **Previous options** link, refresh (starters), **More choices** paging.
- Toolbar: **Introduce me**, **I want to say something**, Listen to others / Listen to me switches.
- Quick phrases row; text box with **Speak** and **Expand**.
- Mic button with live waveform and state text.
- Sheets: Settings (theme, text size, language, mic picker, voice + preview, conversation style, introductions, quick phrases, saved goals, models per task, delete voice data), Speaker status, Show-to-person card, Partner view (tablet).

**Developer panel** (`?dev=1` or 5 taps on the logo): live `pipeline` events (step, model, latency, raw LLM JSON), rolling p50/p95 per step, and mock-mode controls (simulate owner vs stranger, add Person 2).

## 18. Accessibility

WCAG 2.2 AA; targets ≥ 44 px (option cards ≥ 88 px phone, ≥ 110 px tablet); visible focus; inputs ≥ 16 px; screen-reader labels ("A: It's lost"); keyboard A/K/M/U, Space = mic, J = join in, I = introduce, Esc = close; no time pressure; calm, non-blaming copy ("Voice not recognised — tap a reply instead").

## 19. Pilot hosting and accounts

- Single deployment: Docker Compose behind Caddy (automatic HTTPS) on one VM. `make deploy` documented in README.
- Accounts: invite codes created by an admin CLI (`python -m app.admin invite --email …`); sign-in with email + passcode; sessions via httpOnly cookie. Data model multi-user from the start.
- Per-user limits (configurable): requests per minute, daily LLM/STT/TTS cost cap; friendly message when reached (`usage_limit`).
- Admin CLI report: usage and cost per user per day, latency percentiles. No conversation content in logs.

## 20. Phases and acceptance criteria

Commit and update README at the end of each phase; all tests green.

**Phase 0 — Scaffold.** Monorepo, Docker Compose, `.env.example`, lint/format, `make test`, `GET /api/health`, i18n wiring with the 4 locales.

**Phase 1 — UI shell in mock mode** (`SPEAKMARK_MOCK=1`, no API key). All screens and states from section 17 on phone, tablet and desktop; themes; text sizes; two scripted conversations: the **Northbank lost-card phone menu** (from the mock; Automated mode) and a **GP appointment** with two people (People mode: introduction, Dr. Patel and a nurse, replies, a turn not addressed to the owner, join-in, a "me good" expansion).
✅ Playwright completes both scripts by tap and by keyboard on phone (390×844), tablet (1024×768 landscape, 820×1180 portrait) and desktop viewports, in en-GB and de-DE.

**Phase 2 — Real audio + OpenRouter (one other speaker).** Mic capture, VAD, WebSocket, model discovery, STT → LLM (schema 13.2) → options → TTS; starters; introductions; quick phrases; typed Speak; listening pause during TTS; fallbacks; `data_collection: deny`; latency logging.
✅ Audio fixture of an IVR prompt and of a person asking "How are you?" each produce 4 valid options in < 2 s p50; choosing plays audio.

**Phase 3 — Owner voice: enrollment, verification, several speakers.** Enrollment wizard (with common short words), per-owner threshold, green/grey state machine, server-side grey rules, speaker clustering (Person 1/2/3), rename suggestions, addressed-to-owner handling, join-in.
✅ Unit tests: 2-streak, 60 s timeout, others never change status, one stranger "Hello?" doesn't turn it grey, re-verify failure does. ✅ Outgoing LLM request bodies never contain profile values while grey. ✅ 3-speaker fixture is clustered correctly ≥ 90% of turns.

**Phase 4 — Trigger sounds + simple-words expansion.** Letter matcher with confirm flow and adaptive templates; trigger vs simple-words routing; expansion from speech and from the Expand button; "I heard: …" + Try again.
✅ `backend/scripts/eval_letters.py` reports accuracy + confusion matrix on a folder of labelled clips. The accuracy target is set after pilot users record samples (record the baseline in DECISIONS.md). ✅ Expansion tests: options keep the meaning (LLM-graded check on a fixed set of 30 cases per locale, ≥ 90% pass).

**Phase 5 — Polish for the pilot.** Menus > 4 with paging, preference learning, speakable numbers, Previous options, Show only, Partner view, PWA manifest + service worker + offline fallback (browser `SpeechRecognition` where available + `speechSynthesis` + cached starters/quick phrases), accounts + invite codes + usage limits, Caddy deployment, delete-voice-data, consent texts in all 4 locales, axe-core in CI.
✅ Lighthouse PWA and accessibility ≥ 90; axe-core: no serious violations; deployable with `make deploy`.

**Later (design for, don't build):** telephony calls (Twilio), "Did you mean…?" recovery of full sentences, custom trigger sounds, end-of-conversation summaries, voice cloning with consent, more languages.

## 21. Testing

- Backend: pytest + pytest-asyncio; mock OpenRouter with `respx`. Cover schema validation, fallback order, `data_collection` flag present, PII scrubbing, state machine, clustering, trigger-vs-words routing, letter matcher, usage limits.
- Frontend: Vitest + Testing Library (components, state machine, i18n keys complete for all 4 locales).
- E2E: Playwright; Chromium `--use-fake-device-for-media-stream --use-file-for-fake-audio-capture=<wav>` for audio fixtures; WebKit run for Safari layout.
- Fixtures: generate IVR and partner speech with TTS in each locale; document how pilot users record trigger sounds and simple words (with consent) for evaluation.

## 22. Configuration (`.env.example`)
```
OPENROUTER_API_KEY=
OPENROUTER_APP_URL=https://speakmark.example.com
SPEAKMARK_MOCK=0
SPEAKMARK_DATA_KEY=          # Fernet key: python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"
SPEAKMARK_DB_URL=sqlite:///./data/speakmark.db
SPEAKMARK_DEFAULT_LOCALE=en-GB
SPEAKER_REQUIRED_STREAK=2
SPEAKER_TIMEOUT_S=60
SPEAKER_CLUSTER_SIM=0.6
USER_DAILY_COST_CAP_USD=2.00
USER_RPM_LIMIT=30
LOG_LEVEL=info
```

## 23. REST endpoints
```
GET  /api/health
POST /api/auth/login        POST /api/auth/logout
GET  /api/models            POST /api/models/refresh
GET  /api/settings          PUT  /api/settings
GET  /api/profile           PUT  /api/profile
GET  /api/introductions     PUT  /api/introductions      POST /api/introductions/draft
GET  /api/goals             PUT  /api/goals
POST /api/voice/enroll/start  POST /api/voice/enroll/clip  POST /api/voice/enroll/finish
GET  /api/voice/status      DELETE /api/voice
POST /api/tts/preview
GET  /api/starters?locale=&mode=   (cached defaults)
```

## 24. Definition of done for the pilot

An owner can install the PWA on a phone or tablet, choose their language, enrol their voice in about 3 minutes, introduce themselves to the people around them, and take part in a conversation with one or more people or a voice system: starters when idle, 4 good replies within about 1.5 s when someone speaks to them, contributions when they want to join in, full sentences from a few simple words, choosing by tap or by saying A/K/M/U, the reply spoken clearly, and a reliable green/grey indicator that keeps their personal details private unless it is them.

# Strings needing native review (German)

The German UI and content were written by a fluent (non-native) writer, not machine-translated. Please have a native speaker review these before the pilot. Mark each as ✅ when reviewed.

| Area | File / key | Note |
|---|---|---|
| Consent text | `frontend/src/i18n/locales/de-DE.json` → `onboarding.consent.points` | Legal tone; check "Stimmabdruck" for voiceprint. |
| Trigger sounds | Enrollment copy (Phase 3) | Letters pronounced "ah", "kah", "em", "uh". |
| Floor phrase | `backend/app/content/de.yaml` → `floor_phrase` | "Darf ich etwas ergänzen?" — natural in a GP setting? |
| Introductions | `backend/app/content/de.yaml` → `intro_templates`, `intro_cause` | Case after "durch" depends on the cause the user types ("durch einen Schlaganfall"). |
| Quick phrases | `de-DE.json` → `phrases.defaults` | "Bitte nacheinander sprechen" for "One at a time, please". |
| Menu padding | `backend/app/content/de.yaml` → `menu_pad` | Phone-menu register. |
| Script | `backend/app/mock/scripts/*.de.yaml` | Demo only; "Praxisschwester" vs "Medizinische Fachangestellte". |
| Theme names | `de-DE.json` → `settings.theme` | Translated names or keep English brand names? |
| Error copy | `de-DE.json` → `errors.code.voice_disabled` | Must stay calm and non-blaming. |

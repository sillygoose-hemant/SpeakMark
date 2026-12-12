# Evaluation with pilot recordings

Synthetic fixtures (`backend/scripts/make_fixtures.sh`) prove the pipeline works. Real accuracy targets must come from pilot users' own voices (brief §20 Phase 4, §21).

## Consent first

Recordings for evaluation are **separate** from enrollment. Before recording, the participant (and a helper if needed) reads and signs a short consent form stating: what is recorded (trigger sounds and simple words only, no conversations), that clips are stored encrypted on the project's evaluation machine, who can hear them, how long they are kept (end of pilot + 3 months), and that they can withdraw at any time and have every clip deleted. Voice recordings are biometric/special-category data (UK/EU GDPR, DPDP, BIPA and similar); keep a record of consent per participant.

## What to record

Per participant, in a quiet room and once in a noisier one (kitchen, waiting room), on the device they will use:

| Folder | What | How many |
|---|---|---|
| `A/`, `K/`, `M/`, `U/` | The trigger sound, in their language ("ay/kay/em/you"; German "ah/kah/em/uh") | 10 each, spread over two sessions (fatigue matters) |
| `none/` | Short words that must **not** trigger: yes, no, good, help, thanks, and a cough | 2 each |
| `words/` | Simple-word phrases they really use ("me good", "pain knee"), with a text file of what they meant | 20 |

Mono WAV, 16 kHz (or any rate — the scripts resample). One folder tree per participant; never mix speakers.

## Run

```bash
cd backend
uv run python scripts/eval_letters.py /path/to/participant-01          # accuracy + confusion matrix
uv run python scripts/eval_letters.py /path/to/participant-01 --json   # machine-readable
OPENROUTER_API_KEY=... uv run python scripts/eval_expansion.py         # 30 cases × 4 locales, LLM-graded
```

`eval_letters.py` runs leave-one-out: each clip is matched against templates from the participant's other clips. Outcomes: the letter (selected), `confirm` (shown as "Did you mean K?"), or `-` (treated as simple words). For `none/` clips, `-` is correct.

## Setting targets

1. Run the baseline on 3–5 participants and record per-participant accuracy, the confusion matrix and the false-trigger rate from `none/` in `docs/DECISIONS.md`.
2. If false triggers appear, raise `REJECT_DTW`/`SELECT_CONFIDENCE` in `backend/app/triggers/matcher.py`; if real letters fall to `confirm` too often, lower the temperatures. Re-run.
3. Set the accuracy target from the baseline (e.g. "≥ 90% selected-or-confirmed, < 2% false triggers").
4. Measure STT word accuracy for the partners' speech per locale (en-IN and de-DE especially) and set `stt_overrides` in `backend/config/models.yaml` if another model does better.

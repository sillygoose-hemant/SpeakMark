"""Voice enrollment (brief §4, §10, §11).

Clips: trigger sounds A, K, M, U × 5, three short phrases and five common words. Audio stays
in memory only until `finish`, which computes and stores (encrypted):
- the owner voiceprint: mean ECAPA embedding of all clips,
- a per-owner threshold: clamp(mean − 2·std of genuine scores, 0.45, 0.80), where each
  clip is scored against the mean of the others,
- trigger templates per slot: MFCC sequences (for DTW) and a mean embedding per letter.
No raw audio is kept.
"""

from __future__ import annotations

import io
import secrets
import time
from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from app.speaker.embed import Embedder, normalize
from app.triggers.features import mfcc_features

ClipKind = Literal["trigger", "phrase", "word"]
TRIGGER_SLOTS = ("A", "K", "M", "U")
TRIGGER_REPEATS = 5
PHRASES = 3
WORDS = ("yes", "no", "good", "help", "thanks")
MIN_S, MAX_S = 0.15, 6.0
SESSION_TTL_S = 30 * 60
MAX_TEMPLATES = 15


def threshold_from_scores(scores: list[float]) -> float:
    if len(scores) < 2:
        return 0.6
    return float(np.clip(np.mean(scores) - 2 * np.std(scores), 0.45, 0.80))


@dataclass
class Clip:
    kind: ClipKind
    label: str  # slot letter, phrase index or word
    audio: np.ndarray


@dataclass
class EnrollmentSession:
    user_id: str
    locale: str
    id: str = field(default_factory=lambda: secrets.token_hex(8))
    clips: list[Clip] = field(default_factory=list)
    created: float = field(default_factory=time.time)

    def steps(self) -> list[dict]:
        steps = [
            {"kind": "trigger", "label": s, "n": i + 1}
            for s in TRIGGER_SLOTS
            for i in range(TRIGGER_REPEATS)
        ]
        steps += [{"kind": "phrase", "label": str(i + 1), "n": 1} for i in range(PHRASES)]
        steps += [{"kind": "word", "label": w, "n": 1} for w in WORDS]
        return steps

    def add(self, kind: ClipKind, label: str, audio: np.ndarray) -> dict:
        duration = len(audio) / 16000
        level = float(np.sqrt(np.mean(audio**2))) if len(audio) else 0.0
        quality = {
            "duration": round(duration, 2),
            "level": round(level, 4),
            "too_short": duration < MIN_S,
            "too_long": duration > MAX_S,
            "too_quiet": level < 0.003,
        }
        ok = not (quality["too_short"] or quality["too_long"] or quality["too_quiet"])
        if ok:
            self.clips.append(Clip(kind, label, audio))
        return {"ok": ok, "quality": quality, "count": len(self.clips)}

    def undo(self) -> int:
        if self.clips:
            self.clips.pop()
        return len(self.clips)


@dataclass
class VoiceModel:
    voiceprint: np.ndarray
    threshold: float
    embedder: str
    # slot -> list of MFCC arrays; slot -> mean embedding; slot -> display label
    templates: dict[str, list[np.ndarray]]
    letter_embs: dict[str, np.ndarray]
    labels: dict[str, str]
    genuine: list[float]

    def templates_bytes(self) -> bytes:
        arrays: dict[str, np.ndarray] = {}
        for slot, items in self.templates.items():
            for i, a in enumerate(items[-MAX_TEMPLATES:]):
                arrays[f"t_{slot}_{i}"] = a
        for slot, e in self.letter_embs.items():
            arrays[f"e_{slot}"] = e
        buf = io.BytesIO()
        np.savez_compressed(
            buf, **arrays, labels=np.array([f"{k}={v}" for k, v in self.labels.items()])
        )
        return buf.getvalue()


def load_templates(
    data: bytes,
) -> tuple[dict[str, list[np.ndarray]], dict[str, np.ndarray], dict[str, str]]:
    z = np.load(io.BytesIO(data), allow_pickle=False)
    templates: dict[str, list[tuple[int, np.ndarray]]] = {}
    embs: dict[str, np.ndarray] = {}
    labels: dict[str, str] = {}
    for key in z.files:
        if key.startswith("t_"):
            _, slot, i = key.split("_")
            templates.setdefault(slot, []).append((int(i), z[key]))
        elif key.startswith("e_"):
            embs[key[2:]] = z[key]
        elif key == "labels":
            labels = dict(s.split("=", 1) for s in z[key].tolist())
    return (
        {s: [a for _, a in sorted(v, key=lambda x: x[0])] for s, v in templates.items()},
        embs,
        labels,
    )


def build_model(session: EnrollmentSession, embedder: Embedder) -> VoiceModel:
    if len(session.clips) < 8:
        raise ValueError("Not enough clips to build a voice profile.")
    embs = [embedder.embed(c.audio) for c in session.clips]
    E = np.array(embs)
    voiceprint = normalize(E.mean(axis=0))
    genuine = []
    for i in range(len(E)):
        others = normalize(np.delete(E, i, axis=0).mean(axis=0))
        genuine.append(float(np.dot(E[i], others)))
    templates: dict[str, list[np.ndarray]] = {}
    letter: dict[str, list[np.ndarray]] = {}
    for c, e in zip(session.clips, embs, strict=True):
        if c.kind == "trigger":
            templates.setdefault(c.label, []).append(mfcc_features(c.audio))
            letter.setdefault(c.label, []).append(e)
    letter_embs = {s: normalize(np.mean(v, axis=0)) for s, v in letter.items()}
    labels = {s: s for s in TRIGGER_SLOTS}
    return VoiceModel(
        voiceprint=voiceprint,
        threshold=threshold_from_scores(genuine),
        embedder=embedder.name,
        templates=templates,
        letter_embs=letter_embs,
        labels=labels,
        genuine=genuine,
    )


class EnrollmentStore:
    """In-memory enrollment sessions (audio never touches disk)."""

    def __init__(self) -> None:
        self._sessions: dict[str, EnrollmentSession] = {}

    def start(self, user_id: str, locale: str) -> EnrollmentSession:
        self._gc()
        for sid, s in list(self._sessions.items()):
            if s.user_id == user_id:
                del self._sessions[sid]
        s = EnrollmentSession(user_id=user_id, locale=locale)
        self._sessions[s.id] = s
        return s

    def get(self, user_id: str, enroll_id: str) -> EnrollmentSession | None:
        s = self._sessions.get(enroll_id)
        return s if s is not None and s.user_id == user_id else None

    def drop(self, enroll_id: str) -> None:
        self._sessions.pop(enroll_id, None)

    def _gc(self) -> None:
        now = time.time()
        for sid, s in list(self._sessions.items()):
            if now - s.created > SESSION_TTL_S:
                del self._sessions[sid]


enrollments = EnrollmentStore()

"""Trigger-sound matcher for the fixed letters A, K, M, U (brief §11).

DTW against the owner's templates per slot (mean of the best 3) is combined with cosine
similarity to the slot's mean embedding, then a softmax gives `best_key`, `confidence` and
`margin`. General STT is not used for these sounds.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.speaker.embed import cosine
from app.triggers.dtw import dtw_distance
from app.triggers.features import mfcc_features

SELECT_CONFIDENCE = 0.7
SELECT_MARGIN = 0.15
CONFIRM_CONFIDENCE = 0.45
TRIGGER_MIN_S, TRIGGER_MAX_S = 0.25, 1.2
# Softmax temperatures and the "not a letter" reject class, calibrated on synthetic
# enrollment-style clips (D-023). Re-tune with pilot recordings (scripts/eval_letters.py).
DTW_SCALE = 0.5
EMB_SCALE = 0.12
REJECT_DTW = 4.8  # a template this far away is no better than "not a letter"
REJECT_EMB = 0.6
NONE = "-"
MAX_TEMPLATES = 15


@dataclass
class Match:
    best_key: str  # "A" | "K" | "M" | "U", or "-" when it is not a letter
    confidence: float
    margin: float
    probs: dict[str, float]

    @property
    def is_letter(self) -> bool:
        return self.best_key != NONE

    @property
    def select(self) -> bool:
        return (
            self.is_letter and self.confidence >= SELECT_CONFIDENCE and self.margin >= SELECT_MARGIN
        )

    @property
    def plausible(self) -> bool:
        return self.is_letter and self.confidence >= CONFIRM_CONFIDENCE


class LetterMatcher:
    def __init__(
        self, templates: dict[str, list[np.ndarray]], letter_embs: dict[str, np.ndarray]
    ) -> None:
        self.templates = templates
        self.letter_embs = letter_embs

    @property
    def ready(self) -> bool:
        return len(self.templates) >= 2 and all(self.templates.values())

    def match(self, audio: np.ndarray, embedding: np.ndarray | None = None) -> Match:
        return self.match_features(mfcc_features(audio), embedding)

    def match_features(self, feats: np.ndarray, embedding: np.ndarray | None) -> Match:
        slots = sorted(self.templates)
        logits = []
        for slot in slots:
            dists = sorted(dtw_distance(feats, t) for t in self.templates[slot])
            d = float(np.mean(dists[:3]))
            z = -d / DTW_SCALE
            if embedding is not None and slot in self.letter_embs:
                z += cosine(embedding, self.letter_embs[slot]) / EMB_SCALE
            logits.append(z)
        slots.append(NONE)
        logits.append(
            -REJECT_DTW / DTW_SCALE + (REJECT_EMB / EMB_SCALE if embedding is not None else 0)
        )
        x = np.array(logits)
        p = np.exp(x - x.max())
        p /= p.sum()
        order = np.argsort(-p)
        best = slots[int(order[0])]
        second = float(p[order[1]]) if len(p) > 1 else 0.0
        return Match(
            best,
            float(p[order[0]]),
            float(p[order[0]]) - second,
            dict(zip(slots, p.tolist(), strict=True)),
        )

    def add_template(self, slot: str, audio: np.ndarray) -> None:
        """Adaptive templates (with consent): keep the newest 15 per slot."""
        self.templates.setdefault(slot, []).append(mfcc_features(audio))
        del self.templates[slot][:-MAX_TEMPLATES]


def is_trigger_length(duration_s: float) -> bool:
    return TRIGGER_MIN_S <= duration_s <= TRIGGER_MAX_S

"""MFCC features for trigger-sound templates: 13 MFCC + deltas, CMVN (brief §11)."""

from __future__ import annotations

import numpy as np

SR = 16000


def trim(audio: np.ndarray, top_db: float = 30.0) -> np.ndarray:
    import librosa

    if len(audio) < 400:
        return audio
    trimmed, _ = librosa.effects.trim(audio, top_db=top_db)
    return trimmed if len(trimmed) >= 400 else audio


def mfcc_features(audio: np.ndarray) -> np.ndarray:
    """(frames, 26): 13 MFCC + 13 deltas, mean/variance normalised per utterance."""
    import librosa

    y = trim(audio.astype(np.float32))
    m = librosa.feature.mfcc(y=y, sr=SR, n_mfcc=13, n_fft=400, hop_length=160, n_mels=40)
    width = min(9, m.shape[1] if m.shape[1] % 2 else m.shape[1] - 1)
    d = librosa.feature.delta(m, width=width) if width >= 3 else np.zeros_like(m)
    f = np.vstack([m, d]).T
    f = (f - f.mean(axis=0)) / (f.std(axis=0) + 1e-6)
    return f.astype(np.float32)

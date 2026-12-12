"""Speaker embeddings. ECAPA (speechbrain/spkrec-ecapa-voxceleb) when installed, otherwise
a light MFCC-statistics embedding for tests and development (D-004).

Both return L2-normalised vectors, so cosine similarity is a dot product.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from typing import Protocol

import numpy as np

from app.config import BACKEND_DIR

log = logging.getLogger("speakmark.embed")
SR = 16000


class Embedder(Protocol):
    name: str
    cluster_sim: float | None  # calibrated clustering threshold, None = use config

    def embed(self, audio: np.ndarray) -> np.ndarray: ...


def normalize(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return (v / n).astype(np.float32) if n > 0 else v.astype(np.float32)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(normalize(a), normalize(b)))


class FallbackEmbedder:
    """Mean and std of 20 log-mel cepstra (without c0) over voiced frames.

    Good enough to tell clearly different voices apart; not a biometric. Its scores run
    higher than ECAPA's, so it carries its own clustering threshold.
    """

    name = "mfcc-stats"
    cluster_sim = 0.85

    def embed(self, audio: np.ndarray) -> np.ndarray:
        import librosa

        y = audio.astype(np.float32)
        if len(y) < 800:
            y = np.pad(y, (0, 800 - len(y)))
        m = librosa.feature.mfcc(y=y, sr=SR, n_mfcc=21, n_fft=512, hop_length=160, n_mels=48)[1:]
        energy = librosa.feature.rms(y=y, frame_length=512, hop_length=160)[0]
        energy = energy[: m.shape[1]]
        voiced = m[:, energy >= np.percentile(energy, 40)] if m.shape[1] > 4 else m
        v = np.concatenate([voiced.mean(axis=1), voiced.std(axis=1)])
        return normalize(v)


class EcapaEmbedder:
    name = "ecapa-voxceleb"
    cluster_sim = None

    def __init__(self) -> None:
        import torch  # noqa: F401
        from speechbrain.inference.speaker import EncoderClassifier

        self._torch = torch
        self.model = EncoderClassifier.from_hparams(
            source="speechbrain/spkrec-ecapa-voxceleb",
            savedir=str(BACKEND_DIR / "pretrained_models" / "spkrec-ecapa-voxceleb"),
            run_opts={"device": "cpu"},
        )

    def embed(self, audio: np.ndarray) -> np.ndarray:
        with self._torch.no_grad():
            wav = self._torch.from_numpy(audio.astype(np.float32)).unsqueeze(0)
            emb = self.model.encode_batch(wav).squeeze().cpu().numpy()
        return normalize(emb)


@lru_cache
def get_embedder() -> Embedder:
    choice = os.environ.get("SPEAKMARK_EMBEDDER", "auto")
    if choice in ("auto", "ecapa"):
        try:
            emb = EcapaEmbedder()
            log.info("speaker embeddings: ECAPA")
            return emb
        except Exception as e:  # not installed, or the model could not be downloaded
            if choice == "ecapa":
                raise
            log.warning("ECAPA unavailable (%s); using MFCC-statistics embeddings", e)
    return FallbackEmbedder()

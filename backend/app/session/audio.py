"""PCM helpers for utterances sent by the browser (16 kHz mono)."""

from __future__ import annotations

import io
import wave

import numpy as np

SAMPLE_RATE = 16000


def pcm16_to_float(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0


def float_to_wav(audio: np.ndarray, sr: int = SAMPLE_RATE) -> bytes:
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def decode(data: bytes, fmt: str) -> tuple[np.ndarray, int]:
    if fmt == "wav":
        with wave.open(io.BytesIO(data)) as w:
            sr = w.getframerate()
            raw = w.readframes(w.getnframes())
            ch = w.getnchannels()
        audio = pcm16_to_float(raw)
        if ch > 1:
            audio = audio.reshape(-1, ch).mean(axis=1)
        return audio, sr
    return pcm16_to_float(data), SAMPLE_RATE


def resample(audio: np.ndarray, sr: int, target: int = SAMPLE_RATE) -> np.ndarray:
    if sr == target or len(audio) == 0:
        return audio
    n = int(round(len(audio) * target / sr))
    return np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(
        np.float32
    )

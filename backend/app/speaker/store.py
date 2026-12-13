"""Encrypted storage of the owner's voice model (biometric data, brief §15)."""

from __future__ import annotations

import logging

import numpy as np
from cryptography.fernet import InvalidToken
from sqlmodel import Session

from app.crypto import KEY_MISMATCH, decrypt_bytes, encrypt_bytes
from app.db import VoiceProfile, now
from app.speaker.enroll import VoiceModel, load_templates


def save(db: Session, user_id: str, model: VoiceModel) -> VoiceProfile:
    row = db.get(VoiceProfile, user_id)
    vp = encrypt_bytes(model.voiceprint.astype(np.float32).tobytes())
    tpl = encrypt_bytes(model.templates_bytes())
    if row is None:
        row = VoiceProfile(
            user_id=user_id,
            voiceprint_enc=vp,
            templates_enc=tpl,
            threshold=model.threshold,
            embedder=model.embedder,
            consent_at=now(),
        )
    else:
        row.voiceprint_enc, row.templates_enc = vp, tpl
        row.threshold, row.embedder = model.threshold, model.embedder
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def load(db: Session, user_id: str) -> VoiceModel | None:
    row = db.get(VoiceProfile, user_id)
    if row is None:
        return None
    try:
        vp = np.frombuffer(decrypt_bytes(row.voiceprint_enc), dtype=np.float32).copy()
        templates, embs, labels = (
            load_templates(decrypt_bytes(row.templates_enc)) if row.templates_enc else ({}, {}, {})
        )
    except InvalidToken:
        logging.getLogger("speakmark.voice").warning(KEY_MISMATCH)
        return None
    return VoiceModel(
        voiceprint=vp,
        threshold=row.threshold,
        embedder=row.embedder,
        templates=templates,
        letter_embs=embs,
        labels=labels,
        genuine=[],
    )


def save_templates(db: Session, user_id: str, model: VoiceModel) -> None:
    row = db.get(VoiceProfile, user_id)
    if row is not None:
        row.templates_enc = encrypt_bytes(model.templates_bytes())
        db.add(row)
        db.commit()


def delete(db: Session, user_id: str) -> bool:
    row = db.get(VoiceProfile, user_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True

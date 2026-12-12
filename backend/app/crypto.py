"""Fernet encryption for biometric and profile data at rest (brief §15)."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet

from app.config import BACKEND_DIR, get_settings

log = logging.getLogger("speakmark.crypto")
DEV_KEY_FILE = BACKEND_DIR / "data" / "dev-fernet.key"


@lru_cache
def fernet() -> Fernet:
    key = get_settings().speakmark_data_key.strip()
    if not key:
        # Development only: a local key so the app runs without configuration.
        log.warning("SPEAKMARK_DATA_KEY is not set; using a development key in %s", DEV_KEY_FILE)
        path = Path(DEV_KEY_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(Fernet.generate_key())
        key = path.read_text().strip()
    return Fernet(key.encode())


def encrypt_bytes(data: bytes) -> bytes:
    return fernet().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    return fernet().decrypt(token)


def encrypt_json(value: Any) -> bytes:
    return encrypt_bytes(json.dumps(value, ensure_ascii=False).encode())


def decrypt_json(token: bytes | None, default: Any = None) -> Any:
    if not token:
        return default
    return json.loads(decrypt_bytes(token))

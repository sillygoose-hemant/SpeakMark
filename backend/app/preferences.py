"""Learning preferred phrasings (brief §7.6).

Counts which option text the owner chooses per situation (the turn's intent, e.g.
"greeting", "how are you", or the set kind) and offers up to 5 favourites as hints to
the LLM. Stored encrypted per user, deletable, and only used or updated while verified.
"""

from __future__ import annotations

import re
import threading

from sqlmodel import Session

from app import userstore
from app.db import engine

MAX_SITUATIONS = 200
MAX_PHRASES = 30
HINTS = 5


def situation_key(intent: str) -> str:
    return re.sub(r"[^a-z0-9äöüß ]", "", intent.lower()).strip()[:40] or "general"


class PreferenceStore:
    def __init__(self, user_id: str) -> None:
        self.user_id = user_id
        self._lock = threading.Lock()
        with Session(engine()) as db:
            self.counts: dict[str, dict[str, int]] = userstore.get_prefs(db, user_id) or {}

    def record(self, situation: str, text: str) -> None:
        key = situation_key(situation)
        with self._lock:
            bucket = self.counts.setdefault(key, {})
            bucket[text] = bucket.get(text, 0) + 1
            if len(bucket) > MAX_PHRASES:
                for t, _ in sorted(bucket.items(), key=lambda kv: kv[1])[
                    : len(bucket) - MAX_PHRASES
                ]:
                    del bucket[t]
            if len(self.counts) > MAX_SITUATIONS:
                smallest = min(self.counts, key=lambda k: sum(self.counts[k].values()))
                del self.counts[smallest]
            snapshot = {k: dict(v) for k, v in self.counts.items()}
        with Session(engine()) as db:
            userstore.put_prefs(db, self.user_id, snapshot)

    def hints(self, situation: str) -> list[str]:
        """Most-chosen phrasings for this situation, then overall favourites."""
        key = situation_key(situation)
        ranked = sorted(self.counts.get(key, {}).items(), key=lambda kv: -kv[1])
        out = [t for t, n in ranked if n >= 2][:HINTS]
        if len(out) < HINTS:
            overall: dict[str, int] = {}
            for bucket in self.counts.values():
                for t, n in bucket.items():
                    overall[t] = overall.get(t, 0) + n
            for t, n in sorted(overall.items(), key=lambda kv: -kv[1]):
                if n >= 3 and t not in out:
                    out.append(t)
                if len(out) >= HINTS:
                    break
        return out

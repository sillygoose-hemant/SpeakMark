"""Owner verification state machine: green (verified) / grey (unknown), brief §10.

Rules:
- Green after `required_streak` consecutive owner matches.
- Grey when: no voice profile; `timeout_s` with no owner match; a failed re-verify; or
  `short_fail_limit` consecutive failed matches on short trigger-like utterances while
  options are showing.
- Other people's speech never changes the status: a long non-owner utterance is ignored,
  and a single short non-owner utterance only counts towards the short-fail limit.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

Status = Literal["verified", "unknown"]


@dataclass(frozen=True)
class StatusConfig:
    required_streak: int = 2
    timeout_s: float = 60.0
    short_fail_limit: int = 2
    short_min_s: float = 0.25
    short_max_s: float = 1.2
    reverify_min_matches: int = 3


class SpeakerStatusMachine:
    def __init__(
        self,
        cfg: StatusConfig | None = None,
        *,
        has_profile: bool = False,
        threshold: float | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self.cfg = cfg or StatusConfig()
        self._clock = clock
        self._wall = wall
        self.has_profile = has_profile
        self.threshold = threshold
        self.status: Status = "unknown"
        self.reason: str | None = None if has_profile else "no_profile"
        self.streak = 0
        self.short_fails = 0
        self.last_score: float | None = None
        self.last_match_at: float | None = None
        self.last_verified_wall: float | None = None
        self.since = self._wall()

    # ------------------------------------------------------------------ helpers

    @property
    def verified(self) -> bool:
        return self.status == "verified"

    def _set(self, status: Status, reason: str | None = None) -> bool:
        changed = status != self.status
        self.status = status
        self.reason = reason
        if changed:
            self.since = self._wall()
        return changed

    def _grey(self, reason: str) -> bool:
        self.streak = 0
        return self._set("unknown", reason)

    def is_short(self, duration_s: float) -> bool:
        return self.cfg.short_min_s <= duration_s <= self.cfg.short_max_s

    # ------------------------------------------------------------------- events

    def set_profile(self, has_profile: bool, threshold: float | None) -> bool:
        self.has_profile = has_profile
        self.threshold = threshold
        if not has_profile:
            return self._grey("no_profile")
        return False

    def is_owner(self, score: float) -> bool:
        return self.has_profile and self.threshold is not None and score >= self.threshold

    def observe(self, score: float, duration_s: float, options_showing: bool) -> bool:
        """Record one utterance's owner score. Returns True if it is the owner."""
        self.last_score = score
        if not self.has_profile:
            self._grey("no_profile")
            return False
        if self.is_owner(score):
            self.streak += 1
            self.short_fails = 0
            self.last_match_at = self._clock()
            if self.streak >= self.cfg.required_streak:
                self.last_verified_wall = self._wall()
                self._set("verified")
            return True
        if options_showing and self.is_short(duration_s):
            self.short_fails += 1
            if self.short_fails >= self.cfg.short_fail_limit:
                self.short_fails = 0
                self._grey("short_fail")
        return False

    def tick(self) -> bool:
        """Apply the no-match timeout. Returns True if the status changed."""
        if self.status != "verified":
            return False
        last = self.last_match_at
        if last is None or self._clock() - last >= self.cfg.timeout_s:
            return self._grey("timeout")
        return False

    def reverify(self, scores: list[float]) -> bool:
        """Result of a re-verify attempt (owner says A K M U). Returns True if passed."""
        matches = sum(1 for s in scores if self.is_owner(s))
        if scores:
            self.last_score = max(scores)
        if matches >= self.cfg.reverify_min_matches:
            self.streak = max(self.streak, self.cfg.required_streak)
            self.short_fails = 0
            self.last_match_at = self._clock()
            self.last_verified_wall = self._wall()
            self._set("verified")
            return True
        self._grey("reverify_failed" if self.has_profile else "no_profile")
        return False

    def force(self, status: Status, reason: str | None = None) -> None:
        """Mock/dev only: set the status directly."""
        if status == "verified":
            self.streak = self.cfg.required_streak
            self.last_match_at = self._clock()
            self.last_verified_wall = self._wall()
            self._set("verified")
        else:
            self._grey(reason or "manual")

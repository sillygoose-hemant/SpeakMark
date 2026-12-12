"""Per-user usage records and limits: requests per minute and a daily cost cap (brief §19)."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from datetime import UTC, datetime

from sqlalchemy import func
from sqlmodel import Session, select

from app.config import get_settings
from app.db import UsageRecord, engine

_recent: dict[str, deque[float]] = defaultdict(deque)


def today() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def record(user_id: str, kind: str, model: str, ms: float, cost: float, ok: bool) -> None:
    with Session(engine()) as db:
        db.add(
            UsageRecord(
                user_id=user_id, day=today(), kind=kind, model=model, ms=ms, cost=cost, ok=ok
            )
        )
        db.commit()


def spent_today(user_id: str) -> float:
    with Session(engine()) as db:
        total = db.exec(
            select(func.coalesce(func.sum(UsageRecord.cost), 0.0)).where(
                UsageRecord.user_id == user_id, UsageRecord.day == today()
            )
        ).one()
    return float(total)


def remaining_today(user_id: str) -> float:
    return max(0.0, get_settings().user_daily_cost_cap_usd - spent_today(user_id))


def allow_request(user_id: str, now: float | None = None) -> bool:
    """Sliding one-minute window. Counts one per user action that reaches a provider."""
    now = time.monotonic() if now is None else now
    q = _recent[user_id]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= get_settings().user_rpm_limit:
        return False
    q.append(now)
    return True


def check(user_id: str) -> tuple[bool, float]:
    """(allowed, remaining USD today)."""
    remaining = remaining_today(user_id)
    if remaining <= 0:
        return False, 0.0
    return allow_request(user_id), remaining


def reset_rate_window() -> None:
    _recent.clear()

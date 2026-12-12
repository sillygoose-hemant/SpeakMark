"""Localized server-side phrases (floor phrase, cached starters, intro templates...)."""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

_DIR = Path(__file__).parent


@lru_cache
def phrases(locale: str) -> dict[str, Any]:
    lang = "de" if locale.startswith("de") else "en"
    return yaml.safe_load((_DIR / f"{lang}.yaml").read_text())


def part_of_day(now: datetime | None = None) -> str:
    hour = (now or datetime.now()).hour
    return "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"


def default_starters(locale: str, mode: str, variant: int = 0, now: datetime | None = None):
    table = phrases(locale)["starters"][mode]
    sets = table.get("any") or table[part_of_day(now)]
    return sets[variant % len(sets)]

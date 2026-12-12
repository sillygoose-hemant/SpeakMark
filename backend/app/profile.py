"""Owner profile, introductions, goals and quick phrases (stored encrypted per user)."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from app.schemas.ws import Style


class Fact(BaseModel):
    label: str = Field(max_length=40)
    value: str = Field(max_length=120)
    sensitive: bool = False


class Profile(BaseModel):
    name: str = ""
    preferred_name: str = ""
    cause: str = ""  # e.g. "a stroke" — used in introductions only
    facts: list[Fact] = Field(default_factory=list)
    style: Style = Field(default_factory=Style)
    locale: str = "en-GB"

    @property
    def display_name(self) -> str:
        return self.preferred_name or self.name

    def pii_values(self) -> list[str]:
        """Values that must never reach the LLM or the screen while the owner is unverified."""
        vals = [self.name, self.preferred_name, *(f.value for f in self.facts)]
        out: list[str] = []
        for v in vals:
            v = v.strip()
            if len(v) >= 3 or (v.isdigit() and len(v) >= 2):
                out.append(v)
        return out


class Introductions(BaseModel):
    short: str = ""
    standard: str = ""
    first_meeting: str = ""


class GoalTemplate(BaseModel):
    text: str = Field(max_length=80)
    steps: list[str] = Field(default_factory=list, max_length=8)


def _norm(s: str) -> str:
    return re.sub(r"[^0-9a-zäöüß]", "", s.lower())


def contains_pii(text: str, values: list[str]) -> bool:
    """Case/space/punctuation-insensitive match, so "4 8 2 1" matches "4821"."""
    t = _norm(text)
    for v in values:
        n = _norm(v)
        if not n:
            continue
        if n.isdigit() or len(n) >= 4:
            if n in t:
                return True
        elif re.search(rf"\b{re.escape(v.lower())}\b", text.lower()):
            return True
    return False


DEMO_PROFILE = Profile(
    name="Maria Lopez",
    preferred_name="Maria",
    cause="a stroke",
    facts=[
        Fact(label="Card ending", value="4821", sensitive=True),
        Fact(label="Date of birth", value="14 March 1974", sensitive=True),
        Fact(label="Postcode", value="SW1A 1AA", sensitive=True),
        Fact(label="GP", value="Dr. Patel", sensitive=False),
    ],
)
DEMO_PROFILE_DE = Profile(
    name="Maria Lopez",
    preferred_name="Maria",
    cause="einen Schlaganfall",
    facts=[
        Fact(label="Kartenendung", value="4821", sensitive=True),
        Fact(label="Geburtsdatum", value="14. März 1974", sensitive=True),
        Fact(label="Postleitzahl", value="10115", sensitive=True),
        Fact(label="Hausärztin", value="Dr. Patel", sensitive=False),
    ],
    locale="de-DE",
)

"""Turn context (brief §13.3), prompt assembly and server-side checks on LLM output (§13.2)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.content import phrases
from app.profile import Profile, contains_pii
from app.schemas.turn import KEYS, Option, TurnResult
from app.schemas.ws import Style
from app.speakable import to_speakable

Event = Literal["other_turn", "join_in", "expand", "starters"]
PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
MAX_TURNS = 10


class TurnValidationError(ValueError):
    """The LLM returned JSON that parses but breaks a server-side rule."""


@dataclass
class ContextTurn:
    speaker: str
    text: str
    is_owner: bool = False


@dataclass
class TurnContext:
    event: Event
    mode: str
    locale: str
    style: Style
    turns: list[ContextTurn]
    latest: str | None = None  # other_turn: what was said; expand: the simple words
    latest_speaker: str | None = None
    goal: str | None = None
    profile_allowed: bool = False
    profile: Profile | None = None
    hints: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    unclear: bool = False
    part_of_day: str | None = None
    people_count: int = 0

    def payload(self) -> dict:
        """The user message sent to the LLM. Profile and hints only when allowed."""
        data: dict = {
            "event": self.event,
            "mode": self.mode,
            "language": self.locale,
            "style": self.style.model_dump(),
            "goal": self.goal,
            "recent_turns": [
                {"speaker": "OWNER" if t.is_owner else t.speaker, "text": t.text}
                for t in self.turns[-MAX_TURNS:]
            ],
            "people_names": self.names,
            "profile_allowed": self.profile_allowed,
        }
        if self.latest is not None:
            data["latest"] = {"speaker": self.latest_speaker, "text": self.latest}
        if self.unclear:
            data["speech_unclear"] = True
        if self.event == "starters":
            data["time_of_day"] = self.part_of_day
            data["people_detected"] = self.people_count
        if self.profile_allowed and self.profile is not None:
            p = self.profile
            data["profile"] = {
                "name": p.name,
                "preferred_name": p.preferred_name,
                "facts": [f.model_dump() for f in p.facts],
            }
            data["preference_hints"] = self.hints[:5]
        return data


@lru_cache
def system_prompt(locale: str) -> str:
    lang = "de" if locale.startswith("de") else "en"
    return (PROMPTS / "turn.md").read_text() + "\n" + (PROMPTS / f"examples.{lang}.md").read_text()


def build_messages(ctx: TurnContext) -> list[dict]:
    return [
        {"role": "system", "content": system_prompt(ctx.locale)},
        {"role": "user", "content": json.dumps(ctx.payload(), ensure_ascii=False)},
    ]


def validate(result: TurnResult) -> None:
    """Hard rules; a violation triggers a retry / escalation."""
    if not result.options:
        return
    keys = tuple(o.key for o in result.options)
    if sorted(keys) != sorted(KEYS):
        raise TurnValidationError(f"options must be exactly A, K, M, U (got {keys})")
    texts = [o.text.strip().lower() for o in result.options]
    if len(set(texts)) != 4:
        raise TurnValidationError("duplicate option texts")
    if any(not t for t in texts):
        raise TurnValidationError("empty option text")


def postprocess(result: TurnResult, ctx: TurnContext) -> TurnResult:
    """Repairs and defence in depth, applied after `validate` passed."""
    r = result.model_copy(deep=True)
    forced = {"join_in": "contribution", "expand": "expansion", "starters": "starter"}
    if ctx.event in forced and r.options:
        r.kind = forced[ctx.event]  # type: ignore[assignment]
    if ctx.event == "other_turn" and r.addressed_to_owner == "no":
        r.kind = "none"
        r.options = []
    if r.options:
        order = {k: i for i, k in enumerate(KEYS)}
        r.options.sort(key=lambda o: order[o.key])
    if not ctx.profile_allowed and ctx.profile is not None:
        r.options = scrub_pii(r.options, ctx)
    for o in r.options:
        o.text = o.text.strip()
        o.speakable = to_speakable((o.speakable or o.text).strip(), ctx.locale)
    return r


def scrub_pii(options: list[Option], ctx: TurnContext) -> list[Option]:
    """Replace any option that reveals a profile value while the owner is unverified.

    Values that other people said in this conversation (e.g. the doctor's name) are allowed.
    """
    assert ctx.profile is not None
    heard = " ".join(t.text for t in ctx.turns if not t.is_owner)
    if ctx.latest and ctx.event == "other_turn":
        heard += " " + ctx.latest
    values = [v for v in ctx.profile.pii_values() if not contains_pii(heard, [v])]
    safe = phrases(ctx.locale)["safe_pii"]
    out: list[Option] = []
    used = {o.text.strip().lower() for o in options}
    for o in options:
        if contains_pii(o.text, values) or contains_pii(o.speakable, values):
            text = safe if safe.lower() not in used else phrases(ctx.locale)["unclear_reply"]
            used.add(text.lower())
            out.append(Option(key=o.key, text=text, speakable=text, pii_hidden=True))
        else:
            out.append(o)
    return out


def word_limit(locale: str) -> int:
    return 14 if locale.startswith("de") else 12

"""Introductions: template drafts from the profile (the LLM can polish them, §8)."""

from __future__ import annotations

from app.content import phrases
from app.profile import Introductions, Profile

VERSIONS = ("short", "standard", "first_meeting")


def template_intro(profile: Profile, locale: str, version: str) -> str:
    p = phrases(locale)
    cause = p["intro_cause"].format(cause=profile.cause) if profile.cause else ""
    name = profile.display_name or p["owner_label_default"]
    return p["intro_templates"][version].format(name=name, cause=cause)


def template_intros(profile: Profile, locale: str) -> Introductions:
    return Introductions(**{v: template_intro(profile, locale, v) for v in VERSIONS})


def with_defaults(saved: Introductions, profile: Profile, locale: str) -> Introductions:
    drafts = template_intros(profile, locale)
    return Introductions(**{v: getattr(saved, v) or getattr(drafts, v) for v in VERSIONS})

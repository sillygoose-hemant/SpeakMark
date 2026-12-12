"""Plays scripted conversations through a real Conversation (mock mode, brief §20 Phase 1).

A script is a list of steps. A step either has someone speak (`speaker` + `text`) or waits
for an owner action (`wait: introduce | join_in | expand`). A spoken step that is addressed to
the owner waits until the owner chooses an option; one that is not addressed advances after
a short pause. Scripted LLM results are handed to MockProviders via `script_result`.
"""

from __future__ import annotations

import asyncio
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.llm.turn import TurnContext
from app.providers.mock import MockProviders
from app.schemas import ws
from app.schemas.turn import KEYS, Option, TurnResult
from app.session.conversation import Conversation

SCRIPTS_DIR = Path(__file__).parent / "scripts"
SCRIPT_NAMES = ("northbank", "gp")


@lru_cache
def load_script(name: str, locale: str) -> dict[str, Any]:
    lang = "de" if locale.startswith("de") else "en"
    return yaml.safe_load((SCRIPTS_DIR / f"{name}.{lang}.yaml").read_text())


def _options(rows: list[list[str]]) -> list[Option]:
    out = []
    for key, row in zip(KEYS, rows, strict=True):
        text = row[0]
        speakable = row[1] if len(row) > 1 and row[1] != "sensitive" else text
        out.append(Option(key=key, text=text, speakable=speakable, sensitive="sensitive" in row))
    return out


def step_result(step: dict[str, Any], options: list[list[str]] | None = None) -> TurnResult:
    rows = options if options is not None else step.get("options")
    addressed = step.get("addressed", "yes" if rows else "no")
    waiting = "wait" in step
    return TurnResult(
        kind=step.get("kind", "reply" if not waiting else "contribution"),
        utterance_type="none" if waiting else step.get("utterance_type", "statement"),
        addressed_to_owner="n/a" if waiting else addressed,
        needs_reply=bool(rows),
        intent=step.get("intent", step.get("wait", "")),
        confidence=0.95,
        detected_name=step.get("detected_name"),
        menu_items=step.get("menu_items", []),
        options=_options(rows) if rows else [],
    )


class MockDriver:
    def __init__(self, conv: Conversation, providers: MockProviders, delay_ms: int) -> None:
        self.conv = conv
        self.providers = providers
        self.delay = delay_ms / 1000
        self.script: dict[str, Any] | None = None
        self.pos = 0
        self.await_select = False
        self._advancing: asyncio.Task | None = None
        providers.script_result = self.script_result  # type: ignore[attr-defined]
        conv.on_owner_action = self.on_owner_action

    @property
    def step(self) -> dict[str, Any] | None:
        if self.script is None or self.pos >= len(self.script["steps"]):
            return None
        return self.script["steps"][self.pos]

    # ------------------------------------------------------------- control

    async def start(self, name: str) -> None:
        if name not in SCRIPT_NAMES:
            await self.conv.send(ws.Error(code="unknown_script", message=name))
            return
        self.script = None
        await self.conv.end()
        script = load_script(name, self.conv.locale)
        self.script, self.pos, self.await_select = script, 0, False
        self.conv.mode = script["mode"]
        await self.conv.send(ws.ModeChanged(mode=script["mode"]))
        for sid, label in (script.get("speakers") or {}).items():
            sp = self.conv.speaker(sid)
            sp.label, sp.named = label, True
        self.conv.goal = script.get("goal")
        self.conv.goal_steps = [ws.GoalStep(label=s) for s in script.get("goal_steps", [])]
        await self.conv.send_goal()
        await self.conv.send(ws.Speakers(speakers=[s.ref() for s in self.conv.speakers.values()]))
        await self.conv.show_default_starters()
        self._kick()

    def _kick(self) -> None:
        if self._advancing is None or self._advancing.done():
            self._advancing = self.conv.spawn(self.advance())

    async def advance(self) -> None:
        """Play steps until one needs the owner."""
        while (step := self.step) is not None:
            if "wait" in step:
                return
            await self.conv.other_turn(step["speaker"], step["text"])
            if step.get("options") and step.get("addressed", "yes") != "no":
                return  # wait for the owner to choose
            await self._complete_step()
            await asyncio.sleep(self.delay * 2)

    async def _complete_step(self) -> None:
        step = self.step
        if step is None:
            return
        if "progress" in step:
            await self.conv.mark_goal_steps(step["progress"])
        self.pos += 1
        self.await_select = False

    async def next(self) -> None:
        """Dev control: skip the current owner action."""
        await self._complete_step()
        self._kick()

    # ------------------------------------------------------------- hooks

    def script_result(self, ctx: TurnContext) -> TurnResult | None:
        step = self.step
        if step is None:
            return None
        if ctx.event == "other_turn" and ctx.latest == step.get("text"):
            return step_result(step)
        if ctx.event == "join_in" and step.get("wait") == "join_in":
            return step_result(step)
        if ctx.event == "expand":
            table = {k.lower(): v for k, v in (step.get("on_expand") or {}).items()}
            rows = table.get((ctx.latest or "").strip().lower())
            if rows:
                r = step_result(step, rows)
                r.kind, r.utterance_type, r.addressed_to_owner = "expansion", "none", "n/a"
                return r
        return None

    async def on_owner_action(self, action: str, data: dict) -> None:
        step = self.step
        if step is None:
            return
        wait = step.get("wait")
        if wait == "introduce" and action == "introduce":
            await self._complete_step()
            self._kick()
        elif wait in ("join_in", "expand") and action == wait:
            self.await_select = True
        elif action == "select" and (self.await_select or (not wait and step.get("options"))):
            await self._complete_step()
            await asyncio.sleep(self.delay)
            self._kick()


async def inject(conv: Conversation, msg: ws.MockInject) -> None:
    """Dev panel: simulate an utterance from the owner, a stranger or Person N.

    Goes through the same status machine as real audio: the owner scores high, everyone
    else low. `short` simulates a trigger-length utterance (0.6 s).
    """
    duration = 0.6 if msg.short else 2.0
    showing = conv.options_showing
    text = msg.text.strip()
    if msg.speaker == "owner":
        conv.status.observe(0.92, duration, showing)
        await conv.send_status()
        key = text.upper().strip(".!? ")
        if msg.short and showing and key in KEYS and conv.current is not None:
            await conv.select(conv.current.set_id, key, via="voice")  # type: ignore[arg-type]
        elif text and conv.listen_me:
            if not conv.status.verified:
                return
            await conv.send(ws.HeardSimpleWords(text=text, confidence=0.9))
            await conv.expand(text, heard=True)
        return
    conv.status.observe(0.12, duration, showing)
    await conv.send_status()
    if not text or not conv.listen_others:
        return
    speaker_id = "p9" if msg.speaker == "stranger" else msg.speaker
    await conv.other_turn(speaker_id, text)

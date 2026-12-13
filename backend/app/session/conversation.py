"""One live conversation over /ws/session.

Turns events (someone spoke, the owner tapped, typed or said something) into server messages:
transcripts, option sets, selections, speech and speaker status. Everything here lives in
memory for the conversation only and is discarded at the end (brief §15).
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.content import default_starters, part_of_day, phrases
from app.intros import template_intro
from app.llm.turn import ContextTurn, Event, TurnContext
from app.profile import GoalTemplate, Introductions, Profile
from app.providers.base import LLMResult, ProviderError, Providers
from app.schemas import ws
from app.schemas.turn import KEYS, Option, OptionKey, TurnResult
from app.speaker.status import SpeakerStatusMachine

log = logging.getLogger("speakmark.conversation")

SendJson = Callable[[ws.Msg], Awaitable[None]]
SendBytes = Callable[[bytes], Awaitable[None]]

IDLE_STARTERS_S = 20.0
LISTEN_RESUME_S = 0.3
PAGE_SIZE = 3


@dataclass
class Speaker:
    id: str
    label: str
    is_owner: bool = False
    named: bool = False

    def ref(self) -> ws.SpeakerRef:
        return ws.SpeakerRef(id=self.id, label=self.label, is_owner=self.is_owner)


@dataclass
class Route:
    speaker_id: str
    is_owner: bool
    score: float
    ms: float
    embedding: Any = None
    ignore: bool = False  # e.g. a re-verify sample


@dataclass
class OptionSet:
    set_id: str
    kind: str
    options: list[Option]
    addressed_to: str | None = None
    needs_reply: bool = True
    source_text: str | None = None
    unclear: bool = False
    intent: str = ""
    menu_items: list[str] = field(default_factory=list)
    first_page: list[Option] = field(default_factory=list)
    page: int = 0
    chosen: OptionKey | None = None

    @property
    def rest_items(self) -> list[str]:
        shown = {o.text.strip().lower().rstrip(".") for o in self.first_page[:3]}
        return [m for m in self.menu_items if m.strip().lower().rstrip(".") not in shown]

    @property
    def pages(self) -> int:
        if self.kind != "menu" or len(self.menu_items) <= 4:
            return 1
        rest = len(self.rest_items)
        return 1 + -(-rest // PAGE_SIZE)

    def option(self, key: OptionKey) -> Option | None:
        return next((o for o in self.options if o.key == key), None)


@dataclass
class UserContext:
    user_id: str
    profile: Profile
    intros: Introductions = field(default_factory=Introductions)
    goals: list[GoalTemplate] = field(default_factory=list)
    has_voice_profile: bool = False
    voice_threshold: float | None = None
    # Phase 5 hooks
    preference_hints: Callable[[str], list[str]] | None = None
    record_choice: Callable[[str, str], None] | None = None


class Conversation:
    def __init__(
        self,
        *,
        send_json: SendJson,
        send_bytes: SendBytes,
        providers: Providers,
        user: UserContext,
        status: SpeakerStatusMachine,
        mock: bool = False,
        dev: bool = False,
        locale: str = "en-GB",
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._send = send_json
        self._send_bytes = send_bytes
        self.providers = providers
        self.user = user
        self.status = status
        self.mock = mock
        self.dev = dev
        self.locale = locale
        self.clock = clock

        self.mode = "people"
        self.settings = ws.ClientSettings(style=user.profile.style)
        self.listen_others = True
        self.listen_me = True
        self.mic_on = False
        self.goal: str | None = None
        self.goal_steps: list[ws.GoalStep] = []

        self.turns: list[ContextTurn] = []
        self.speakers: dict[str, Speaker] = {
            "owner": Speaker("owner", self.owner_label, is_owner=True, named=True)
        }
        self._turn_ids = itertools.count(1)
        self._set_ids = itertools.count(1)
        self._person_n = itertools.count(1)
        self.current: OptionSet | None = None
        self.previous: OptionSet | None = None
        self._request_seq = 0
        self._starter_variant = 0

        self.speaking = False
        self._speaking_until = 0.0
        self._speak_lock = asyncio.Lock()
        self.last_activity = clock()
        self._tasks: set[asyncio.Task] = set()
        self.on_owner_action: Callable[[str, dict], Awaitable[None]] | None = None
        self.usage_check: Callable[[], tuple[bool, float]] | None = None
        self.router: Callable[..., Awaitable[Route]] | None = None
        self.voice_router: Any = None  # VoiceRouter, when voice ID is available
        self.owner_handler: Callable[..., Awaitable[None]] | None = None
        self.on_selected: Callable[..., None] | None = None
        self._audio_queue: asyncio.Queue = asyncio.Queue(maxsize=8)
        self._audio_worker: asyncio.Task | None = None
        self.ended = False

    # ---------------------------------------------------------------- utilities

    @property
    def owner_label(self) -> str:
        return self.user.profile.display_name or phrases(self.locale)["owner_label_default"]

    @property
    def profile_allowed(self) -> bool:
        return self.status.verified

    @property
    def options_showing(self) -> bool:
        return self.current is not None and self.current.chosen is None

    @property
    def listening_paused(self) -> bool:
        return self.speaking or self.clock() < self._speaking_until

    async def send(self, msg: ws.Msg) -> None:
        if not self.ended:
            await self._send(msg)

    def spawn(self, coro: Awaitable) -> asyncio.Task:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    def _task_done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (exc := task.exception()):
            log.error("conversation task failed", exc_info=exc)

    async def close(self) -> None:
        self.ended = True
        for t in list(self._tasks):
            t.cancel()
        for t in list(self._tasks):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t

    def new_person(self) -> Speaker:
        n = next(self._person_n)
        sp = Speaker(f"p{n}", phrases(self.locale)["person"].format(n=n))
        self.speakers[sp.id] = sp
        return sp

    def speaker(self, speaker_id: str) -> Speaker:
        if speaker_id not in self.speakers:
            digits = speaker_id.lstrip("p")
            n = int(digits) if digits.isdigit() else len(self.speakers)
            sp = Speaker(speaker_id, phrases(self.locale)["person"].format(n=n))
            self.speakers[speaker_id] = sp
        return self.speakers[speaker_id]

    async def send_status(self) -> None:
        s = self.status
        await self.send(
            ws.SpeakerStatus(
                status=s.status,
                score=s.last_score,
                since=s.since,
                streak=s.streak,
                threshold=s.threshold,
                last_verified=s.last_verified_wall,
                has_profile=s.has_profile,
                reason=s.reason,
            )
        )

    async def pipeline(self, step: str, ms: float | None = None, **kw) -> None:
        if "raw" in kw and not self.dev:
            kw.pop("raw")
        await self.send(ws.Pipeline(step=step, ms=None if ms is None else round(ms, 1), **kw))

    # ---------------------------------------------------------------- lifecycle

    async def start(self, hello: ws.Hello, scripts: list[str]) -> None:
        self.locale = hello.locale
        self.settings = hello.settings
        self.dev = self.dev or hello.settings.dev
        self.speakers["owner"].label = self.owner_label
        await self.send(
            ws.Ready(
                mock=self.mock,
                dev=self.dev,
                locale=self.locale,  # type: ignore[arg-type]
                mode=self.mode,  # type: ignore[arg-type]
                owner_label=self.owner_label,
                scripts=scripts,
            )
        )
        await self.send_status()
        await self.show_default_starters()
        self.spawn(self._ticker())

    async def _ticker(self) -> None:
        while not self.ended:
            await asyncio.sleep(1.0)
            if self.status.tick():
                await self.send_status()
            idle = self.clock() - self.last_activity
            if (
                self.mic_on
                and idle >= IDLE_STARTERS_S
                and not self.speaking
                and (self.current is None or self.current.chosen is not None)
            ):
                self.last_activity = self.clock()
                await self.show_default_starters()

    def touch(self) -> None:
        self.last_activity = self.clock()

    # --------------------------------------------------------- client messages

    async def handle(self, msg: ws.Msg) -> None:  # noqa: C901 — a flat dispatch table
        match msg:
            case ws.UpdateSettings():
                self.settings = msg.settings
            case ws.SetMode():
                self.mode = msg.mode
                await self.show_default_starters()
            case ws.SetGoal():
                await self.set_goal(msg.text)
            case ws.SetLocale():
                self.locale = msg.locale
                for sp in self.speakers.values():
                    if not sp.named and not sp.is_owner:
                        sp.label = phrases(self.locale)["person"].format(n=sp.id.lstrip("p"))
                self.speakers["owner"].label = self.owner_label
                await self.send(ws.Speakers(speakers=[s.ref() for s in self.speakers.values()]))
                await self.show_default_starters()
            case ws.Listen():
                self.listen_others, self.listen_me = msg.others, msg.me
            case ws.Mic():
                self.mic_on = msg.on
                self.touch()
            case ws.Select():
                await self.select(msg.set_id, msg.key, msg.via)
            case ws.MoreChoices():
                await self.more_choices(msg.set_id)
            case ws.JoinIn():
                await self.join_in()
            case ws.ExpandText():
                await self.expand(msg.text)
            case ws.SayText():
                await self.say(msg.text, via=msg.via)
            case ws.Introduce():
                await self.introduce(msg.version)
            case ws.RequestStarters():
                await self.request_starters()
            case ws.PreviousOptions():
                await self.restore_previous()
            case ws.RenameSpeaker():
                await self.rename(msg.speaker_id, msg.name)
            case ws.EndConversation():
                await self.end()
            case ws.Reverify():
                if self.voice_router is not None:
                    await self.voice_router.start_reverify(self)
                else:
                    await self.send_status()
            case _:
                log.debug("unhandled message %s", msg.type)  # type: ignore[attr-defined]

    # ------------------------------------------------------------ option sets

    def _make_set(self, result: TurnResult, **kw) -> OptionSet:
        opts = list(result.options)
        menu_items = result.menu_items if result.kind == "menu" else []
        s = OptionSet(
            set_id=f"s{next(self._set_ids)}",
            kind=result.kind,
            options=opts,
            needs_reply=result.needs_reply or result.kind != "reply",
            intent=result.intent,
            menu_items=menu_items,
            **kw,
        )
        if s.pages > 1:
            more = phrases(self.locale)["more_choices"]
            s.options = [*opts[:3], Option(key="U", text=more, speakable=more)]
        s.first_page = list(s.options)
        return s

    def _menu_page(self, s: OptionSet) -> ws.MenuPage | None:
        if s.pages <= 1:
            return None
        if s.page == 0:
            start, end = 1, 3
        else:
            chunk = s.rest_items[(s.page - 1) * PAGE_SIZE : s.page * PAGE_SIZE]
            start = 3 + (s.page - 1) * PAGE_SIZE + 1
            end = start + len(chunk) - 1
        return ws.MenuPage(
            page=s.page + 1, pages=s.pages, start=start, end=end, total=len(s.menu_items)
        )

    async def _emit_set(self, s: OptionSet) -> None:
        await self.send(
            ws.Options(
                set_id=s.set_id,
                kind=s.kind,  # type: ignore[arg-type]
                addressed_to=s.addressed_to,
                options=[ws.OptionOut(**o.model_dump()) for o in s.options],
                menu_page=self._menu_page(s),
                needs_reply=s.needs_reply,
                source_text=s.source_text,
                has_previous=self.previous is not None,
                unclear=s.unclear,
            )
        )

    async def show_set(self, s: OptionSet) -> None:
        cur = self.current
        if (
            cur is not None
            and cur.chosen is None
            and (cur.kind != "starter" or s.kind == "starter")
        ):
            self.previous = cur
        self.current = s
        await self._emit_set(s)

    async def show_default_starters(self) -> None:
        texts = list(default_starters(self.locale, self.mode, self._starter_variant))
        if self.goal:
            tmpl = phrases(self.locale)["goal_starter_a"][self.mode]
            texts[0] = tmpl.format(goal=self.goal)
        opts = [Option(key=k, text=t, speakable=t) for k, t in zip(KEYS, texts, strict=True)]
        res = TurnResult(
            kind="starter", utterance_type="none", addressed_to_owner="n/a", needs_reply=False,
            intent="start", confidence=1, options=opts,
        )  # fmt: skip
        s = self._make_set(res)
        cur = self.current
        if cur is not None and cur.chosen is None and cur.kind == "starter":
            self.current = s  # replacing default starters is not worth a "Previous" link
            await self._emit_set(s)
            return
        await self.show_set(s)

    async def restore_previous(self) -> None:
        if self.previous is None:
            return
        prev, cur = self.previous, self.current
        self.previous = cur if cur is not None and cur.chosen is None else None
        self.current = prev
        await self._emit_set(prev)

    async def more_choices(self, set_id: str) -> None:
        s = self.current
        if s is None or s.set_id != set_id or s.pages <= 1:
            return
        s.page = (s.page + 1) % s.pages
        p = phrases(self.locale)
        if s.page == 0:
            s.options = list(s.first_page)
        else:
            chunk = s.rest_items[(s.page - 1) * PAGE_SIZE : s.page * PAGE_SIZE]
            chunk += p["menu_pad"][: PAGE_SIZE - len(chunk)]  # the grid always shows 4
            opts = [Option(key=k, text=t, speakable=t) for k, t in zip(KEYS, chunk, strict=False)]
            last = s.page == s.pages - 1
            u = p["back_to_first"] if last else p["more_choices"]
            s.options = [*opts, Option(key="U", text=u, speakable=u)]
        await self._emit_set(s)

    # ------------------------------------------------------------- LLM calls

    def context(self, event: Event, **kw) -> TurnContext:
        allowed = self.profile_allowed
        hints: list[str] = []
        if allowed and self.user.preference_hints and self.settings.learn_preferences:
            kind = {"other_turn": "reply", "join_in": "contribution", "expand": "expansion"}
            hints = self.user.preference_hints(kind.get(event, "starter"))
        people = [s for s in self.speakers.values() if not s.is_owner]
        return TurnContext(
            event=event,
            mode=self.mode,
            locale=self.locale,
            style=self.settings.style,
            turns=list(self.turns),
            goal=self.goal,
            profile_allowed=allowed,
            profile=self.user.profile,
            hints=hints,
            names=[s.label for s in people if s.named],
            part_of_day=part_of_day(),
            people_count=len(people),
            **kw,
        )

    async def run_llm(self, ctx: TurnContext) -> LLMResult | None:
        """Call the turn LLM. Returns None (and tells the client) on failure."""
        from app.llm.service import run_turn  # local import: avoids a cycle

        if not await self.usage_ok():
            return None
        await self.send(ws.Busy(on=True, reason=ctx.event))
        try:
            res = await run_turn(self.providers, ctx)
            await self.pipeline("llm", res.ms, model=res.model, detail=ctx.event, raw=res.raw)
            return res
        except ProviderError as e:
            await self.send(ws.Error(code=e.code, message=str(e), retryable=e.retryable))
            return None
        finally:
            await self.send(ws.Busy(on=False))

    def _next_seq(self) -> int:
        self._request_seq += 1
        return self._request_seq

    # ------------------------------------------------------------ events

    def add_turn(self, speaker: Speaker, text: str) -> str:
        turn_id = f"t{next(self._turn_ids)}"
        self.turns.append(ContextTurn(speaker.label, text, speaker.is_owner))
        del self.turns[:-50]
        return turn_id

    async def other_turn(self, speaker_id: str, text: str, *, unclear: bool = False) -> None:
        """Someone else spoke (already transcribed)."""
        self.touch()
        sp = self.speaker(speaker_id)
        turn_id = self.add_turn(sp, text)
        await self.send(ws.Transcript(turn_id=turn_id, speaker=sp.ref(), text=text))
        seq = self._next_seq()
        ctx = self.context("other_turn", latest=text, latest_speaker=sp.label, unclear=unclear)
        ctx.turns = ctx.turns[:-1]
        res = await self.run_llm(ctx)
        if res is None:
            return
        r = res.result
        await self.send(
            ws.TurnInfo(
                turn_id=turn_id,
                utterance_type=r.utterance_type,
                addressed_to_owner=r.addressed_to_owner,
                intent=r.intent,
                needs_reply=r.needs_reply,
            )
        )
        if r.detected_name and not sp.named and r.detected_name.strip() != sp.label:
            await self.send(ws.RenameSuggestion(speaker_id=sp.id, name=r.detected_name.strip()))
        if seq != self._request_seq:
            return  # a newer request superseded this one
        show = r.options and (
            r.addressed_to_owner == "yes"
            or (r.addressed_to_owner == "unsure" and r.utterance_type == "question")
            or r.kind == "menu"
        )
        if show:
            s = self._make_set(r, addressed_to=sp.id, unclear=unclear)
            await self.show_set(s)
        self.advance_goal(text, r.intent)

    async def join_in(self) -> None:
        self.touch()
        seq = self._next_seq()
        if self.settings.floor_phrase_first and self.mode == "people":
            phrase = phrases(self.locale)["floor_phrase"]
            self.spawn(self.speak_owner(phrase, phrase, via="quick"))
        res = await self.run_llm(self.context("join_in"))
        if res is None or seq != self._request_seq:
            return
        await self.show_set(self._make_set(res.result))
        await self._notify("join_in", {})

    async def expand(self, words: str, *, heard: bool = False, unclear: bool = False) -> None:
        words = words.strip()
        if not words:
            return
        self.touch()
        seq = self._next_seq()
        ctx = self.context("expand", latest=words, latest_speaker="OWNER", unclear=unclear)
        res = await self.run_llm(ctx)
        if res is None or seq != self._request_seq:
            return
        r = res.result
        if unclear:
            u = phrases(self.locale)["unclear_expand"]
            r.options = [*r.options[:3], Option(key="U", text=u, speakable=u)]
        await self.show_set(self._make_set(r, source_text=words, unclear=unclear))
        await self._notify("expand", {"text": words, "heard": heard})

    async def request_starters(self) -> None:
        self.touch()
        self._starter_variant += 1
        if self.mock:
            await self.show_default_starters()
            return
        seq = self._next_seq()
        res = await self.run_llm(self.context("starters"))
        if res is None or seq != self._request_seq:
            return
        s = self._make_set(res.result)
        s.kind = "starter"
        if self.current is not None and self.current.kind == "starter":
            self.current = s
            await self._emit_set(s)
        else:
            await self.show_set(s)

    # -------------------------------------------------------- owner speaking

    async def select(
        self, set_id: str, key: OptionKey, via: str = "tap", confidence: float = 1.0
    ) -> None:
        s = self.current
        if s is None or s.set_id != set_id:
            await self.send(
                ws.Error(code="stale_set", message="Those options were replaced.", retryable=False)
            )
            return
        if via == "voice" and not self.status.verified:
            await self.send(
                ws.Error(
                    code="voice_disabled",
                    message="Voice not recognised — tap a reply instead.",
                    retryable=False,
                )
            )
            return
        if s.pages > 1 and key == "U":
            await self.more_choices(set_id)
            return
        opt = s.option(key)
        if opt is None:
            return
        self.touch()
        s.chosen = key
        self.previous = None
        await self.send(ws.Selection(set_id=set_id, key=key, via=via, confidence=confidence))  # type: ignore[arg-type]
        if self.on_selected is not None:
            self.on_selected(self, set_id, key, via)
        if (
            self.user.record_choice
            and self.status.verified
            and self.settings.learn_preferences
            and s.kind != "menu"
            and not opt.sensitive
        ):
            try:
                self.user.record_choice(s.kind, opt.text)
                if s.intent:
                    self.user.record_choice(s.intent, opt.text)
            except Exception:  # learning must never get in the way of speaking
                log.exception("could not record preference")
        self.advance_goal(opt.text, s.intent, owner=True)
        await self.speak_owner(opt.text, opt.speakable, via=via)
        await self._notify("select", {"set_id": set_id, "key": key})

    async def say(self, text: str, via: str = "typed") -> None:
        text = text.strip()
        if not text:
            return
        self.touch()
        from app.speakable import to_speakable

        if self.current is not None and self.current.chosen is None and via == "starter":
            self.current.chosen = "A"
        await self.speak_owner(text, to_speakable(text, self.locale), via=via)
        self.advance_goal(text, "", owner=True)
        await self._notify("say", {"text": text, "via": via})

    async def introduce(self, version: str) -> None:
        text = getattr(self.user.intros, version, "") or self.default_intro(version)
        await self.speak_owner(text, text, via="intro")
        await self._notify("introduce", {"version": version})

    def default_intro(self, version: str) -> str:
        return template_intro(self.user.profile, self.locale, version)

    async def speak_owner(self, text: str, speakable: str, *, via: str) -> None:
        sp = self.speakers["owner"]
        turn_id = self.add_turn(sp, text)
        await self.send(ws.Transcript(turn_id=turn_id, speaker=sp.ref(), text=text, via=via))
        await self.speak(speakable, display=text)

    async def speak(self, speakable: str, display: str | None = None) -> None:
        """TTS to the client. Listening is paused while speaking and for 300 ms after.

        If the server cannot produce audio (usage limit, all TTS models failed) the client
        is told to speak with the device voice instead (`tts_done.local`).
        """
        text = display or speakable
        async with self._speak_lock:
            self.speaking = True
            t0 = time.perf_counter()
            allowed = await self.usage_ok()
            fmt = self.providers.tts_format if allowed else "none"
            await self.send(ws.TtsStart(text=text, format=fmt))  # type: ignore[arg-type]
            first = None
            local = not allowed or getattr(self.providers, "device_voice", False)
            try:
                if allowed:
                    async for chunk in self.providers.tts(
                        speakable, self.locale, self.voice_for_speech()
                    ):
                        if first is None:
                            first = (time.perf_counter() - t0) * 1e3
                        if not self.ended:
                            await self._send_bytes(chunk)
            except ProviderError as e:
                local = first is None
                await self.send(ws.Error(code=e.code, message=str(e), retryable=e.retryable))
            except Exception:
                log.exception("tts failed")
                local = first is None
                await self.send(ws.Error(code="tts_failed", message="tts failed", retryable=True))
            finally:
                self.speaking = False
                self._speaking_until = self.clock() + LISTEN_RESUME_S
                await self.send(
                    ws.TtsDone(text=text, local=local, speakable=speakable if local else None)
                )
                total = (time.perf_counter() - t0) * 1e3
                await self.pipeline("tts", total, detail=f"first byte {first or 0:.0f} ms")

    def voice_for_speech(self) -> str | None:
        """The owner's chosen voice only while verified; default voice otherwise (§10)."""
        return self.settings.voice if self.status.verified else None

    async def usage_ok(self) -> bool:
        if self.usage_check is None:
            return True
        allowed, remaining = self.usage_check()
        if not allowed:
            await self.send(ws.UsageLimit(remaining=remaining))
        return allowed

    # ------------------------------------------------------------ audio

    async def handle_utterance(self, header: ws.Utterance, data: bytes) -> None:
        """Queue an utterance; they are processed one at a time, in order."""
        if self._audio_worker is None or self._audio_worker.done():
            self._audio_worker = self.spawn(self._audio_loop())
        await self._audio_queue.put((header, data, self.clock()))

    async def _audio_loop(self) -> None:
        while not self.ended:
            header, data, received = await self._audio_queue.get()
            try:
                await self.process_utterance(header, data, received)
            except Exception:
                log.exception("utterance failed")

    async def process_utterance(self, header: ws.Utterance, data: bytes, received: float) -> None:
        from app.session.audio import decode, float_to_wav, resample

        t0 = time.perf_counter()
        audio, sr = decode(data, header.format)
        audio = resample(audio, sr)
        duration = len(audio) / 16000
        if self.speaking or received < self._speaking_until:
            await self.pipeline("drop", detail="app was speaking")
            return
        if duration < 0.2:
            return
        route = await self.route(audio, duration)
        await self.pipeline("speaker", route.ms, detail=f"{route.speaker_id} {route.score:.2f}")
        if route.ignore:
            return
        if route.is_owner:
            await self.owner_utterance(audio, duration, route)
            return
        if not self.listen_others:
            return
        if not await self.usage_ok():
            return
        await self.send(ws.Busy(on=True, reason="stt"))
        try:
            stt = await self.providers.transcribe(float_to_wav(audio), self.locale, self.keyterms())
        except ProviderError as e:
            await self.send(ws.Error(code=e.code, message=str(e), retryable=True))
            return
        finally:
            await self.send(ws.Busy(on=False))
        await self.pipeline("stt", stt.ms, model=stt.model, detail=f"{duration:.1f}s audio")
        if not stt.text:
            return
        await self.other_turn(route.speaker_id, stt.text, unclear=stt.confidence < 0.5)
        await self.pipeline("turn_total", (time.perf_counter() - t0) * 1e3)

    def keyterms(self) -> list[str]:
        """Context for STT: menu items just heard, option texts, people's names."""
        terms = [s.label for s in self.speakers.values() if s.named and not s.is_owner]
        if self.current is not None:
            terms += self.current.menu_items or [o.text for o in self.current.options]
        return terms[:20]

    async def route(self, audio, duration: float) -> Route:
        """Who spoke? Phase 2: everyone is Person 1. Phase 3 plugs in voice ID."""
        if self.router is not None:
            return await self.router(self, audio, duration)
        if "p1" not in self.speakers:
            self.new_person()
        return Route(speaker_id="p1", is_owner=False, score=0.0, ms=0.0)

    async def owner_utterance(self, audio, duration: float, route: Route) -> None:
        """Phase 4 replaces this with trigger-sound vs simple-words routing."""
        if self.owner_handler is not None:
            await self.owner_handler(self, audio, duration, route)

    # ------------------------------------------------------------ speakers

    async def rename(self, speaker_id: str, name: str) -> None:
        sp = self.speakers.get(speaker_id)
        name = name.strip()
        if sp is None or sp.is_owner or not name:
            return
        sp.label, sp.named = name, True
        await self.send(ws.Speakers(speakers=[s.ref() for s in self.speakers.values()]))

    # ------------------------------------------------------------ goal

    async def set_goal(self, text: str | None) -> None:
        self.goal = (text or "").strip() or None
        self.goal_steps = []
        if self.goal:
            tmpl = next((g for g in self.user.goals if g.text == self.goal), None)
            labels = tmpl.steps if tmpl else []
            if not labels:
                try:
                    labels = await self.providers.goal_steps(self.goal, self.locale, self.mode)
                except ProviderError:
                    labels = []
            self.goal_steps = [ws.GoalStep(label=lbl) for lbl in labels[:6]]
        await self.send_goal()
        if self.current is None or self.current.kind == "starter":
            await self.show_default_starters()

    async def send_goal(self) -> None:
        complete = bool(self.goal_steps) and all(s.done for s in self.goal_steps)
        await self.send(ws.Goal(text=self.goal, steps=self.goal_steps, complete=complete))

    def advance_goal(self, text: str, intent: str, owner: bool = False) -> None:
        """Mark goal steps whose words appear in what was just said (heuristic, D-009)."""
        if not self.goal_steps:
            return
        words = {w for w in f"{text} {intent}".lower().split() if len(w) > 3}
        changed = False
        for step in self.goal_steps:
            if step.done:
                continue
            label_words = {w for w in step.label.lower().split() if len(w) > 3}
            if label_words & {w.strip(".,!?") for w in words}:
                step.done = changed = True
            break  # steps complete in order
        if changed:
            self.spawn(self.send_goal())

    async def mark_goal_steps(self, n: int) -> None:
        for i, step in enumerate(self.goal_steps):
            step.done = i < n
        await self.send_goal()

    # ------------------------------------------------------------ end

    async def end(self) -> None:
        if self.voice_router is not None:
            self.voice_router.reset()
        self.turns.clear()
        self.current = self.previous = None
        self.speakers = {"owner": Speaker("owner", self.owner_label, is_owner=True, named=True)}
        self._person_n = itertools.count(1)
        self.goal, self.goal_steps = None, []
        await self.send_goal()
        await self.send(ws.Speakers(speakers=[s.ref() for s in self.speakers.values()]))
        await self.show_default_starters()
        await self._notify("end", {})

    async def _notify(self, action: str, data: dict) -> None:
        if self.on_owner_action is not None:
            await self.on_owner_action(action, data)

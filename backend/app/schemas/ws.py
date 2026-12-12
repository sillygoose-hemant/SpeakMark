"""WebSocket protocol for /ws/session (brief §14).

Every JSON message has a `type`. Audio travels as a JSON header (`utterance`, `tts_start`)
followed by binary frame(s). `frontend/src/types/ws.ts` is generated from this module by
`scripts/gen_ws_types.py` (`make types`).

Extensions beyond §14 are marked "ext" and recorded in docs/DECISIONS.md (D-003, D-008).
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from app.schemas.turn import Addressed, OptionKey, OptionKind, UtteranceType

Mode = Literal["people", "automated_system"]
Locale = Literal["en-GB", "en-US", "en-IN", "de-DE"]
Via = Literal["tap", "key", "voice"]
SayVia = Literal["quick", "typed", "intro", "starter"]
IntroVersion = Literal["short", "standard", "first_meeting"]
SpeakerStatusValue = Literal["verified", "unknown"]


class Msg(BaseModel):
    model_config = ConfigDict(extra="ignore")


# ---------------------------------------------------------------- shared parts


class Style(BaseModel):
    formality: Literal["formal", "casual"] = "casual"
    length: Literal["short", "fuller"] = "short"


class ClientSettings(BaseModel):
    style: Style = Field(default_factory=Style)
    floor_phrase_first: bool = True
    voice: str | None = None
    learn_preferences: bool = True
    adapt_templates: bool = False
    dev: bool = False


class SpeakerRef(BaseModel):
    id: str
    label: str
    is_owner: bool = False


class OptionOut(BaseModel):
    key: OptionKey
    text: str
    speakable: str
    pii_hidden: bool = False
    sensitive: bool = False


class MenuPage(BaseModel):
    page: int
    pages: int
    start: int
    end: int
    total: int


class GoalStep(BaseModel):
    label: str
    done: bool = False


# ------------------------------------------------------------ client -> server


class Hello(Msg):
    type: Literal["hello"] = "hello"
    user_id: str | None = None
    locale: Locale = "en-GB"
    settings: ClientSettings = Field(default_factory=ClientSettings)


class UpdateSettings(Msg):  # ext: settings changed mid-conversation
    type: Literal["settings"] = "settings"
    settings: ClientSettings


class SetMode(Msg):
    type: Literal["set_mode"] = "set_mode"
    mode: Mode


class SetGoal(Msg):
    type: Literal["set_goal"] = "set_goal"
    text: str | None = None


class SetLocale(Msg):  # ext: switch language per conversation (§16)
    type: Literal["set_locale"] = "set_locale"
    locale: Locale


class Listen(Msg):
    type: Literal["listen"] = "listen"
    others: bool = True
    me: bool = True


class Mic(Msg):
    type: Literal["mic"] = "mic"
    on: bool


class Utterance(Msg):
    type: Literal["utterance"] = "utterance"
    id: str
    duration_ms: int
    sample_rate: int = 16000
    format: Literal["pcm16", "wav"] = "pcm16"


class Select(Msg):
    type: Literal["select"] = "select"
    set_id: str
    key: OptionKey
    via: Via = "tap"


class MoreChoices(Msg):
    type: Literal["more_choices"] = "more_choices"
    set_id: str


class JoinIn(Msg):
    type: Literal["join_in"] = "join_in"


class ExpandText(Msg):
    type: Literal["expand_text"] = "expand_text"
    text: str = Field(max_length=200)


class SayText(Msg):
    type: Literal["say_text"] = "say_text"
    text: str = Field(max_length=400)
    via: SayVia = "typed"


class Introduce(Msg):
    type: Literal["introduce"] = "introduce"
    version: IntroVersion = "standard"


class RequestStarters(Msg):
    type: Literal["request_starters"] = "request_starters"


class PreviousOptions(Msg):
    type: Literal["previous_options"] = "previous_options"


class RenameSpeaker(Msg):
    type: Literal["rename_speaker"] = "rename_speaker"
    speaker_id: str
    name: str = Field(max_length=40)


class Reverify(Msg):
    type: Literal["reverify"] = "reverify"


class EndConversation(Msg):
    type: Literal["end_conversation"] = "end_conversation"


class MockScript(Msg):  # ext: dev/mock only
    type: Literal["mock_script"] = "mock_script"
    name: str


class MockNext(Msg):  # ext: dev/mock only
    type: Literal["mock_next"] = "mock_next"


class MockInject(Msg):  # ext: dev/mock only — simulate a turn from someone
    type: Literal["mock_inject"] = "mock_inject"
    speaker: Literal["owner", "stranger", "p1", "p2", "p3"]
    text: str = Field(max_length=300)
    short: bool = False


ClientMessage = Annotated[
    Hello
    | UpdateSettings
    | SetMode
    | SetGoal
    | SetLocale
    | Listen
    | Mic
    | Utterance
    | Select
    | MoreChoices
    | JoinIn
    | ExpandText
    | SayText
    | Introduce
    | RequestStarters
    | PreviousOptions
    | RenameSpeaker
    | Reverify
    | EndConversation
    | MockScript
    | MockNext
    | MockInject,
    Field(discriminator="type"),
]
client_message_adapter: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)


# ------------------------------------------------------------ server -> client


class Ready(Msg):  # ext: sent after hello
    type: Literal["ready"] = "ready"
    mock: bool
    dev: bool
    locale: Locale
    mode: Mode
    owner_label: str
    scripts: list[str] = Field(default_factory=list)


class ModeChanged(Msg):  # ext: the server changed the mode (e.g. a mock script)
    type: Literal["mode"] = "mode"
    mode: Mode


class Transcript(Msg):
    type: Literal["transcript"] = "transcript"
    turn_id: str
    speaker: SpeakerRef
    text: str
    via: str | None = None  # owner turns: tap | key | voice | quick | typed | intro | starter


class TurnInfo(Msg):
    type: Literal["turn_info"] = "turn_info"
    turn_id: str
    utterance_type: UtteranceType
    addressed_to_owner: Addressed
    intent: str
    needs_reply: bool = True


class Options(Msg):
    type: Literal["options"] = "options"
    set_id: str
    kind: OptionKind
    addressed_to: str | None = None
    options: list[OptionOut]
    menu_page: MenuPage | None = None
    needs_reply: bool = True  # ext: false -> show faded with "No reply needed"
    source_text: str | None = None  # ext: the simple words an expansion came from
    has_previous: bool = False  # ext: show the "Previous options" link
    unclear: bool = False  # ext: speech was unclear; offer "Try again"


class HeardSimpleWords(Msg):
    type: Literal["heard_simple_words"] = "heard_simple_words"
    text: str
    confidence: float


class SpeakerStatus(Msg):
    type: Literal["speaker_status"] = "speaker_status"
    status: SpeakerStatusValue
    score: float | None = None
    since: float
    streak: int
    threshold: float | None = None  # ext
    last_verified: float | None = None  # ext
    has_profile: bool = False  # ext
    reason: str | None = None  # ext: why it is grey (no_profile, timeout, reverify_failed, ...)


class ReverifyState(Msg):  # ext: re-verify listening window
    type: Literal["reverify_state"] = "reverify_state"
    active: bool
    passed: bool | None = None


class Selection(Msg):
    type: Literal["selection"] = "selection"
    set_id: str
    key: OptionKey
    confidence: float = 1.0
    via: Via = "tap"


class NeedConfirm(Msg):
    type: Literal["need_confirm"] = "need_confirm"
    set_id: str
    best_key: OptionKey
    confidence: float


class RenameSuggestion(Msg):
    type: Literal["rename_suggestion"] = "rename_suggestion"
    speaker_id: str
    name: str


class Speakers(Msg):  # ext: current speaker list after a rename / new cluster
    type: Literal["speakers"] = "speakers"
    speakers: list[SpeakerRef]


class TtsStart(Msg):  # ext: binary mp3 frames follow until tts_done
    type: Literal["tts_start"] = "tts_start"
    text: str
    format: Literal["mp3", "none"] = "mp3"


class TtsDone(Msg):
    type: Literal["tts_done"] = "tts_done"
    text: str
    local: bool = False  # ext: no server audio; speak with the device voice instead
    speakable: str | None = None  # ext: what the device voice should say


class Pipeline(Msg):
    type: Literal["pipeline"] = "pipeline"
    step: str
    detail: str | None = None
    ms: float | None = None
    model: str | None = None
    raw: str | None = None  # ext: raw LLM JSON, only in dev mode


class Busy(Msg):  # ext: drives the "thinking" mic state and typing dots
    type: Literal["busy"] = "busy"
    on: bool
    reason: str | None = None


class Goal(Msg):  # ext: goal line + progress tracker
    type: Literal["goal"] = "goal"
    text: str | None
    steps: list[GoalStep] = Field(default_factory=list)
    complete: bool = False


class UsageLimit(Msg):
    type: Literal["usage_limit"] = "usage_limit"
    remaining: float


class Error(Msg):
    type: Literal["error"] = "error"
    code: str
    message: str
    retryable: bool = False


SERVER_MESSAGES: tuple[type[Msg], ...] = (
    Ready,
    ModeChanged,
    Transcript,
    TurnInfo,
    Options,
    HeardSimpleWords,
    SpeakerStatus,
    ReverifyState,
    Selection,
    NeedConfirm,
    RenameSuggestion,
    Speakers,
    TtsStart,
    TtsDone,
    Pipeline,
    Busy,
    Goal,
    UsageLimit,
    Error,
)

CLIENT_MESSAGES: tuple[type[Msg], ...] = (
    Hello,
    UpdateSettings,
    SetMode,
    SetGoal,
    SetLocale,
    Listen,
    Mic,
    Utterance,
    Select,
    MoreChoices,
    JoinIn,
    ExpandText,
    SayText,
    Introduce,
    RequestStarters,
    PreviousOptions,
    RenameSpeaker,
    Reverify,
    EndConversation,
    MockScript,
    MockNext,
    MockInject,
)

"""LLM turn result: the strict JSON schema from brief §13.2 and its Pydantic mirror."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

OptionKey = Literal["A", "K", "M", "U"]
KEYS: tuple[OptionKey, ...] = ("A", "K", "M", "U")
OptionKind = Literal["reply", "contribution", "expansion", "starter", "menu", "none"]
UtteranceType = Literal["question", "statement", "prompt", "none"]
Addressed = Literal["yes", "no", "unsure", "n/a"]


class Option(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: OptionKey
    text: str = Field(max_length=100)
    speakable: str = Field(max_length=160)
    pii_hidden: bool = False
    sensitive: bool = False


class TurnResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: OptionKind
    utterance_type: UtteranceType
    addressed_to_owner: Addressed
    needs_reply: bool
    intent: str = Field(max_length=80)
    confidence: float = Field(ge=0, le=1)
    detected_name: str | None = Field(default=None, max_length=40)
    menu_items: list[str] = Field(default_factory=list, max_length=12)
    options: list[Option] = Field(default_factory=list, max_length=4)


# Sent verbatim as response_format.json_schema.schema (strict mode).
TURN_JSON_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "kind",
        "utterance_type",
        "addressed_to_owner",
        "needs_reply",
        "intent",
        "confidence",
        "detected_name",
        "menu_items",
        "options",
    ],
    "properties": {
        "kind": {"enum": ["reply", "contribution", "expansion", "starter", "menu", "none"]},
        "utterance_type": {"enum": ["question", "statement", "prompt", "none"]},
        "addressed_to_owner": {"enum": ["yes", "no", "unsure", "n/a"]},
        "needs_reply": {"type": "boolean"},
        "intent": {"type": "string", "maxLength": 80},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "detected_name": {"type": ["string", "null"], "maxLength": 40},
        "menu_items": {
            "type": "array",
            "items": {"type": "string", "maxLength": 60},
            "maxItems": 12,
        },
        "options": {
            "type": "array",
            "minItems": 0,
            "maxItems": 4,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["key", "text", "speakable", "pii_hidden", "sensitive"],
                "properties": {
                    "key": {"enum": ["A", "K", "M", "U"]},
                    "text": {"type": "string", "maxLength": 100},
                    "speakable": {"type": "string", "maxLength": 160},
                    "pii_hidden": {"type": "boolean"},
                    "sensitive": {"type": "boolean"},
                },
            },
        },
    },
}

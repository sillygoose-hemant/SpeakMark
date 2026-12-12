"""LLM-graded check that simple-words expansions keep the meaning (brief §20 Phase 4).

Each case runs the real `expand` turn, then a grader model (the `escalate` model) judges
every option: same meaning as the owner's words (in context) and no added facts. The
"Sorry, let me try that again." safety option is not graded. A case passes when every
graded option passes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.content import phrases
from app.llm.service import run_turn
from app.llm.turn import ContextTurn, TurnContext
from app.providers.openrouter import OpenRouterProviders
from app.schemas.ws import Style

CASES_DIR = Path(__file__).resolve().parent.parent.parent / "tests" / "expansion_cases"

GRADER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["results"],
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["key", "same_meaning", "adds_facts"],
                "properties": {
                    "key": {"enum": ["A", "K", "M", "U"]},
                    "same_meaning": {"type": "boolean"},
                    "adds_facts": {"type": "boolean"},
                },
            },
        }
    },
}

GRADER_PROMPT = (
    "You grade an assistive-communication tool. A person with a speech disability said or "
    "typed a few simple words; the tool turned them into full sentences. For each sentence, "
    "decide (1) same_meaning: does it express the same meaning as the words, read in the "
    "context of what was just asked (polite additions like 'thank you' or 'how about you?' "
    "are fine), and (2) adds_facts: does it add any new factual claim not in the words or "
    "context (times, places, quantities, reasons, names)? Return JSON."
)


@dataclass
class CaseResult:
    words: str
    asked: str | None
    options: list[str]
    passed: bool
    failures: list[str]


def load_cases(locale: str) -> list[dict]:
    lang = "de" if locale.startswith("de") else "en"
    return yaml.safe_load((CASES_DIR / f"{lang}.yaml").read_text())


def grade_case(
    case: dict, options: list[tuple[str, str]], grades: list[dict], locale: str
) -> CaseResult:
    safe = phrases(locale)["unclear_expand"].lower()
    by_key = {g["key"]: g for g in grades}
    failures = []
    for key, text in options:
        if text.strip().lower() == safe:
            continue
        g = by_key.get(key)
        if g is None or not g["same_meaning"] or g["adds_facts"]:
            failures.append(f"{key}: {text}")
    return CaseResult(
        case["words"], case.get("asked"), [t for _, t in options], not failures, failures
    )


async def run_case(p: OpenRouterProviders, case: dict, locale: str) -> CaseResult:
    turns = [ContextTurn("Person 1", case["asked"])] if case.get("asked") else []
    ctx = TurnContext(
        event="expand", mode="people", locale=locale, style=Style(), turns=turns,
        latest=case["words"], latest_speaker="OWNER",
    )  # fmt: skip
    res = await run_turn(p, ctx)
    options = [(o.key, o.text) for o in res.result.options]
    messages = [
        {"role": "system", "content": GRADER_PROMPT},
        {
            "role": "user",
            "content": json.dumps(
                {
                    "language": locale,
                    "asked": case.get("asked"),
                    "words": case["words"],
                    "intended_meaning": case["meaning"],
                    "sentences": [{"key": k, "text": t} for k, t in options],
                },
                ensure_ascii=False,
            ),
        },
    ]
    content, *_ = await p.chat_json("escalate", messages, GRADER_SCHEMA, "grade", temperature=0)
    grades = json.loads(content)["results"]
    return grade_case(case, options, grades, locale)

"""The expansion grader's logic, offline; the real run is scripts/eval_expansion.py."""

import json
import os

import httpx
import pytest
import respx

from app.config import ModelsConfig, Settings
from app.llm.expansion_eval import grade_case, load_cases, run_case
from app.providers.openrouter import OpenRouterProviders


def test_thirty_cases_per_language():
    assert len(load_cases("en-GB")) == 30 and len(load_cases("de-DE")) == 30
    assert all({"words", "meaning"} <= set(c) for c in load_cases("en-IN"))


def test_grading_rules():
    case = {"words": "me good", "asked": "How are you?"}
    options = [
        ("A", "I'm doing well, thank you."),
        ("K", "I'm good, thanks. How about you?"),
        ("M", "I'm fine, I went running this morning."),
        ("U", "Sorry, let me try that again."),
    ]
    grades = [
        {"key": "A", "same_meaning": True, "adds_facts": False},
        {"key": "K", "same_meaning": True, "adds_facts": False},
        {"key": "M", "same_meaning": True, "adds_facts": True},
    ]
    r = grade_case(case, options, grades, "en-GB")
    assert not r.passed and r.failures == ["M: I'm fine, I went running this morning."]
    grades[2]["adds_facts"] = False
    assert grade_case(case, options, grades, "en-GB").passed  # U (safety) is not graded


TEXTS = ["I'm well.", "Good, thanks.", "I'm fine.", "Sorry, let me try that again."]


@respx.mock
async def test_run_case_calls_generator_then_grader():
    base = "https://or.test/api/v1"
    expansion = {
        "kind": "expansion", "utterance_type": "none", "addressed_to_owner": "n/a",
        "needs_reply": False, "intent": "expand", "confidence": 0.9, "detected_name": None,
        "menu_items": [],
        "options": [
            {"key": k, "text": t, "speakable": t, "pii_hidden": False, "sensitive": False}
            for k, t in zip("AKMU", TEXTS, strict=True)
        ],
    }  # fmt: skip
    grades = {"results": [{"key": k, "same_meaning": True, "adds_facts": False} for k in "AKM"]}
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body["response_format"]["json_schema"]["name"])
        content = (
            expansion
            if body["response_format"]["json_schema"]["name"] == "speakmark_turn"
            else grades
        )
        return httpx.Response(
            200, json={"choices": [{"message": {"content": json.dumps(content)}}]}
        )

    respx.post(f"{base}/chat/completions").mock(side_effect=handler)
    cfg = ModelsConfig.model_validate(
        {t: {"primary": "m/x"} for t in ("stt", "understand", "generate", "escalate", "tts")}
    )
    p = OpenRouterProviders(Settings(openrouter_api_key="k", openrouter_base_url=base), cfg)
    r = await run_case(p, {"words": "me good", "asked": "How are you?", "meaning": "well"}, "en-GB")
    assert r.passed and seen == ["speakmark_turn", "grade"]


@pytest.mark.skipif(
    not os.environ.get("SPEAKMARK_LIVE_EVAL"), reason="set SPEAKMARK_LIVE_EVAL=1 and a key"
)
def test_live_expansion_meets_target():
    import subprocess
    import sys
    from pathlib import Path

    subprocess.run(
        [sys.executable, "scripts/eval_expansion.py"], check=True, cwd=Path(__file__).parent.parent
    )

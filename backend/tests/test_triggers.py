"""Phase 4: letter matcher, trigger-vs-words routing, confirm flow, adaptive templates."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from app.speaker.embed import get_embedder
from app.triggers.dtw import dtw_distance
from app.triggers.features import mfcc_features
from app.triggers.matcher import LetterMatcher, is_trigger_length
from app.triggers.routing import OwnerVoice
from tests.test_voice import HAS_ECAPA, enroll, live, load, needs_ecapa, pcm16  # noqa: F401

RATES = (140, 160, 180, 200, 220)


def test_dtw_identity_and_warping():
    a = np.random.default_rng(0).normal(size=(30, 26)).astype(np.float32)
    assert dtw_distance(a, a) == pytest.approx(0.0)
    stretched = np.repeat(a, 2, axis=0)  # same sound, said twice as slowly
    other = np.random.default_rng(1).normal(size=(30, 26)).astype(np.float32)
    assert dtw_distance(a, stretched) < 0.5 * dtw_distance(a, other)


def test_trigger_length_window():
    assert not is_trigger_length(0.2)
    assert is_trigger_length(0.25) and is_trigger_length(1.2)
    assert not is_trigger_length(1.3)


def matcher() -> LetterMatcher:
    emb = get_embedder() if HAS_ECAPA else None
    templates = {s: [mfcc_features(load(f"owner_{s}_{r}.wav")) for r in RATES] for s in "AKMU"}
    letter_embs = (
        {s: np.mean([emb.embed(load(f"owner_{s}_{r}.wav")) for r in RATES], axis=0) for s in "AKMU"}
        if emb
        else {}
    )
    return LetterMatcher(templates, letter_embs)


def test_held_out_letters_are_selected_and_words_are_not():
    m = matcher()
    emb = get_embedder() if HAS_ECAPA else None
    for slot in "AKMU":
        audio = load(f"owner_{slot}_190.wav")
        r = m.match(audio, emb.embed(audio) if emb else None)
        assert r.best_key == slot and r.select, (slot, r)
    for word in ("yes", "no", "good", "help", "thanks"):
        audio = load(f"owner_word_{word}.wav")
        r = m.match(audio, emb.embed(audio) if emb else None)
        assert not r.select, (word, r)


class FakeConv:
    def __init__(self, adapt: bool):
        self.settings = type("S", (), {"adapt_templates": adapt})()


def test_confirmed_taps_adapt_templates_only_with_consent():
    for adapt, expected in ((False, 5), (True, 6)):
        m = matcher()
        saved = []
        ov = OwnerVoice(m, persist_templates=lambda: saved.append(1))  # noqa: B023
        ov.pending = ("s1", "K", load("owner_K_190.wav"))
        ov.on_selected(FakeConv(adapt), "s1", "K", "tap")
        assert len(m.templates["K"]) == expected
        assert bool(saved) == adapt
    # a tap on a different option is not a confirmation
    m = matcher()
    ov = OwnerVoice(m)
    ov.pending = ("s1", "K", load("owner_K_190.wav"))
    ov.on_selected(FakeConv(True), "s1", "A", "tap")
    assert len(m.templates["A"]) == 5 and len(m.templates["K"]) == 5


def test_templates_keep_newest_15():
    m = matcher()
    for _ in range(20):
        m.add_template("A", load("owner_A_190.wav"))
    assert len(m.templates["A"]) == 15


def test_eval_letters_script_reports_accuracy_and_confusion(tmp_path):
    for s in "AKMU":
        (tmp_path / s).mkdir()
        for r in (*RATES, 190):
            src = Path(__file__).parent / "fixtures" / f"owner_{s}_{r}.wav"
            (tmp_path / s / src.name).write_bytes(src.read_bytes())
    out = subprocess.run(
        [sys.executable, "scripts/eval_letters.py", str(tmp_path), "--json"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).parent.parent,
        check=True,
    )
    report = json.loads(out.stdout.strip().splitlines()[-1])
    assert report["n"] == 24
    assert report["accuracy"] >= 0.9
    assert set(report["confusion"]) == {"A", "K", "M", "U"}


@needs_ecapa
def test_live_owner_selects_by_voice_and_expands_simple_words(live):  # noqa: F811
    import time

    from tests.test_voice import STT_TEXT

    enroll(live)
    with live.websocket_connect("/ws/session") as ws:
        ws.send_text(json.dumps({"type": "hello", "locale": "en-GB"}))
        ws.send_text(json.dumps({"type": "mic", "on": True}))
        seen: list[dict] = []

        def send(name):
            data = pcm16(name)
            ws.send_text(json.dumps({"type": "utterance", "id": name, "duration_ms": 1}))
            ws.send_bytes(data)

        def until(pred, limit=300):
            for _ in range(limit):
                m = ws.receive()
                if m.get("text"):
                    d = json.loads(m["text"])
                    seen.append(d)
                    if pred(d):
                        return d
            raise AssertionError(seen[-5:])

        # while grey, a trigger sound does nothing (tap still works)
        send("owner_A_190.wav")
        err = until(lambda d: d["type"] == "error")
        assert err["code"] == "voice_disabled"

        send("owner_phrase_1.wav")
        send("owner_phrase_2.wav")
        until(lambda d: d["type"] == "speaker_status" and d["status"] == "verified")

        STT_TEXT["text"] = "How are you?"
        send("spk1_1.wav")
        opts = until(lambda d: d["type"] == "options" and d["kind"] == "reply")
        send("owner_K_190.wav")
        sel = until(lambda d: d["type"] == "selection")
        assert sel["key"] == "K" and sel["via"] == "voice" and sel["set_id"] == opts["set_id"]
        until(lambda d: d["type"] == "tts_done")
        time.sleep(0.4)  # listening resumes 300 ms after the app stops speaking

        STT_TEXT["text"] = "me good"
        send("owner_phrase_3.wav")  # a long owner utterance → simple words
        h = until(lambda d: d["type"] == "heard_simple_words" and d["text"] == "me good")
        assert h["text"] == "me good"
        exp = until(lambda d: d["type"] == "options" and d["kind"] == "expansion")
        assert exp["source_text"] == "me good"

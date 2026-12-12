"""Phase 3: enrollment, owner verification and clustering of other speakers."""

import importlib.util
import json
from pathlib import Path

import httpx
import numpy as np
import pytest
import respx
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.config import get_settings
from app.db import VoiceProfile, engine
from app.providers import hub
from app.session.audio import decode, resample
from app.speaker.cluster import OnlineClusterer
from app.speaker.embed import cosine, get_embedder
from app.speaker.enroll import EnrollmentSession, build_model, threshold_from_scores

FIX = Path(__file__).parent / "fixtures"
HAS_ECAPA = importlib.util.find_spec("speechbrain") is not None
needs_ecapa = pytest.mark.skipif(not HAS_ECAPA, reason="ECAPA (ml extra) not installed")
RATES = (140, 160, 180, 200, 220)
STT_TEXT = {"text": "Can you tell me more?"}  # what the mocked STT hears; tests may change it


def load(name: str) -> np.ndarray:
    a, sr = decode((FIX / name).read_bytes(), "wav")
    return resample(a, sr)


def pcm16(name: str) -> bytes:
    return (load(name) * 32767).astype("<i2").tobytes()


def owner_clips() -> list[tuple[str, str, str]]:
    clips = [("trigger", s, f"owner_{s}_{r}.wav") for s in "AKMU" for r in RATES]
    clips += [("phrase", str(i), f"owner_phrase_{i}.wav") for i in (1, 2, 3)]
    clips += [("word", w, f"owner_word_{w}.wav") for w in ("yes", "no", "good", "help", "thanks")]
    return clips


def test_threshold_formula_is_clamped():
    assert threshold_from_scores([0.7, 0.72, 0.74]) == pytest.approx(
        np.mean([0.7, 0.72, 0.74]) - 2 * np.std([0.7, 0.72, 0.74])
    )
    assert threshold_from_scores([0.99, 0.99, 0.99]) == 0.80
    assert threshold_from_scores([0.1, 0.6, 0.2]) == 0.45


def test_clip_quality_checks():
    s = EnrollmentSession(user_id="u", locale="en-GB")
    assert not s.add("trigger", "A", np.zeros(800, dtype=np.float32))["ok"]  # too short
    assert not s.add("trigger", "A", np.zeros(16000, dtype=np.float32))["ok"]  # silent
    assert s.add("trigger", "A", load("owner_A_160.wav"))["ok"]


@needs_ecapa
def test_owner_model_separates_owner_from_others():
    s = EnrollmentSession(user_id="u", locale="en-GB")
    for kind, label, f in owner_clips():
        assert s.add(kind, label, load(f))["ok"], f
    model = build_model(s, get_embedder())
    assert 0.45 <= model.threshold <= 0.80
    assert sorted(model.templates) == ["A", "K", "M", "U"]
    held_out = [
        cosine(get_embedder().embed(load(f"owner_{s}_190.wav")), model.voiceprint) for s in "AKMU"
    ]
    others = [
        cosine(get_embedder().embed(load(f"spk{i}_1.wav")), model.voiceprint) for i in (1, 2, 3)
    ]
    assert sum(h >= model.threshold for h in held_out) >= 3
    assert all(o < model.threshold for o in others)


@needs_ecapa
def test_three_speakers_are_clustered_correctly():
    """Acceptance: ≥ 90% of turns land in the right Person N (majority mapping)."""
    emb = get_embedder()
    c = OnlineClusterer(threshold=get_settings().speaker_cluster_sim, max_clusters=6)
    truth, got = [], []
    for n in range(1, 7):
        for spk in (1, 2, 3):  # interleaved, like a real conversation
            truth.append(spk)
            got.append(c.assign(emb.embed(load(f"spk{spk}_{n}.wav")))[0])
    mapping = {}
    for cl in set(got):
        members = [t for t, g in zip(truth, got, strict=True) if g == cl]
        mapping[cl] = max(set(members), key=members.count)
    correct = sum(mapping[g] == t for t, g in zip(truth, got, strict=True))
    # one cluster per real speaker must exist, and accuracy ≥ 90%
    assert {mapping[g] for g in got} == {1, 2, 3}
    assert correct / len(truth) >= 0.9, (truth, got)


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setenv("SPEAKMARK_REQUIRE_AUTH", "0")
    get_settings.cache_clear()
    hub.shared_openrouter.cache_clear()
    base = "https://openrouter.ai/api/v1"
    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{base}/models").mock(return_value=httpx.Response(200, json={"data": []}))
        mock.get(f"{base}/audio/speech/models").mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        mock.post(f"{base}/audio/transcriptions").mock(
            side_effect=lambda _req: httpx.Response(200, json={"text": STT_TEXT["text"]})
        )
        result = {
            "kind": "reply", "utterance_type": "question", "addressed_to_owner": "yes",
            "needs_reply": True, "intent": "q", "confidence": 0.9, "detected_name": None,
            "menu_items": [],
            "options": [
                {"key": k, "text": f"Reply {k}", "speakable": f"Reply {k}",
                 "pii_hidden": False, "sensitive": False}
                for k in "AKMU"
            ],
        }  # fmt: skip
        mock.post(f"{base}/chat/completions").mock(
            return_value=httpx.Response(
                200, json={"choices": [{"message": {"content": json.dumps(result)}}]}
            )
        )
        mock.post(f"{base}/audio/speech").mock(return_value=httpx.Response(200, content=b"ID3"))
        yield TestClient(__import__("app.main", fromlist=["create_app"]).create_app())
    hub.shared_openrouter.cache_clear()


def enroll(client: TestClient) -> dict:
    assert client.post("/api/voice/enroll/start", json={}).status_code == 400  # no consent
    start = client.post("/api/voice/enroll/start", json={"consent": True}).json()
    assert len(start["steps"]) == 20 + 3 + 5
    eid = start["enroll_id"]
    for kind, label, f in owner_clips():
        r = client.post(
            f"/api/voice/enroll/clip?enroll_id={eid}&kind={kind}&label={label}",
            content=pcm16(f),
        )
        assert r.json()["ok"], (f, r.json())
    return client.post("/api/voice/enroll/finish", json={"enroll_id": eid}).json()


@needs_ecapa
def test_enrollment_rest_flow_is_encrypted_and_deletable(live):
    done = enroll(live)
    assert 0.45 <= done["threshold"] <= 0.80 and done["clips"] == 28
    assert live.get("/api/voice/status").json()["enrolled"] is True
    with Session(engine()) as db:
        row = db.get(VoiceProfile, "local")
        assert row is not None and b"\x00\x00" not in row.voiceprint_enc[:64]
    assert live.delete("/api/voice").json() == {"deleted": True}
    assert live.get("/api/voice/status").json() == {"enrolled": False}


@needs_ecapa
def test_live_session_verifies_owner_and_labels_people(live):
    enroll(live)
    with live.websocket_connect("/ws/session") as ws:
        ws.send_text(json.dumps({"type": "hello", "locale": "en-GB"}))
        ws.send_text(json.dumps({"type": "mic", "on": True}))

        def send(name):
            data = pcm16(name)
            ws.send_text(
                json.dumps({"type": "utterance", "id": name, "duration_ms": len(data) // 32})
            )
            ws.send_bytes(data)

        seen: list[dict] = []

        def until(pred, limit=200):
            for _ in range(limit):
                m = ws.receive()
                if m.get("text"):
                    d = json.loads(m["text"])
                    seen.append(d)
                    if pred(d):
                        return d
            raise AssertionError("not received")

        first = until(lambda d: d["type"] == "speaker_status")
        assert first["status"] == "unknown" and first["has_profile"]
        send("owner_phrase_1.wav")
        until(lambda d: d["type"] == "speaker_status" and d["streak"] == 1)
        send("owner_phrase_2.wav")
        green = until(lambda d: d["type"] == "speaker_status" and d["status"] == "verified")
        assert green["score"] >= green["threshold"]

        send("spk1_1.wav")
        t1 = until(lambda d: d["type"] == "transcript")
        assert t1["speaker"]["label"] == "Person 1"
        send("spk2_1.wav")
        t2 = until(lambda d: d["type"] == "transcript")
        assert t2["speaker"]["label"] == "Person 2"
        send("spk1_2.wav")
        t3 = until(lambda d: d["type"] == "transcript")
        assert t3["speaker"]["id"] == "p1"
        # others never change the status (the status is sent before each transcript)
        statuses = [d for d in seen if d["type"] == "speaker_status"]
        assert len(statuses) >= 6 and statuses[-1]["status"] == "verified"

        # re-verify with a stranger's voice fails and turns the pill grey
        ws.send_text(json.dumps({"type": "reverify"}))
        until(lambda d: d["type"] == "reverify_state" and d["active"])
        for f in ("spk3_1.wav", "spk3_2.wav", "spk3_3.wav", "spk3_4.wav"):
            send(f)
        done = until(lambda d: d["type"] == "reverify_state" and not d["active"])
        assert done["passed"] is False
        grey = until(lambda d: d["type"] == "speaker_status")
        assert grey["status"] == "unknown" and grey["reason"] == "reverify_failed"

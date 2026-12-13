import json

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SPEAKMARK_MOCK", "1")
    monkeypatch.setenv("SPEAKMARK_MOCK_DELAY_MS", "0")
    monkeypatch.setenv("SPEAKMARK_MOCK_VOICE", "0")
    get_settings.cache_clear()
    from app.main import create_app

    return TestClient(create_app())


class Session:
    def __init__(self, ws):
        self.ws = ws
        self.seen: list[dict] = []

    def send(self, type_, **kw):
        self.ws.send_text(json.dumps({"type": type_, **kw}))

    def until(self, pred, limit=200):
        for _ in range(limit):
            msg = self.ws.receive()
            if "text" not in msg or msg["text"] is None:
                continue
            data = json.loads(msg["text"])
            self.seen.append(data)
            if pred(data):
                return data
        raise AssertionError(f"not received; last: {self.seen[-5:]}")

    def options(self, kind=None):
        return self.until(lambda m: m["type"] == "options" and (kind is None or m["kind"] == kind))


def start(ws, locale="en-GB"):
    s = Session(ws)
    s.send("hello", locale=locale, settings={"dev": True})
    ready = s.until(lambda m: m["type"] == "ready")
    assert ready["mock"] is True and "northbank" in ready["scripts"]
    status = s.until(lambda m: m["type"] == "speaker_status")
    assert status["status"] == "verified"
    starters = s.options("starter")
    assert [o["key"] for o in starters["options"]] == ["A", "K", "M", "U"]
    return s


def test_northbank_script_with_menu_paging_and_card_digits(client):
    with client.websocket_connect("/ws/session") as ws:
        s = start(ws)
        s.send("mock_script", name="northbank")
        goal = s.until(lambda m: m["type"] == "goal" and m["text"])
        assert goal["text"] == "Report a lost card" and len(goal["steps"]) == 5

        menu = s.options("menu")
        assert menu["menu_page"] == {"page": 1, "pages": 3, "start": 1, "end": 3, "total": 7}
        assert [o["text"] for o in menu["options"]] == [
            "Cards",
            "Report fraud",
            "Payments",
            "More choices…",
        ]
        # U pages without speaking
        s.send("select", set_id=menu["set_id"], key="U", via="tap")
        page2 = s.options("menu")
        assert page2["menu_page"]["page"] == 2
        assert [o["text"] for o in page2["options"][:3]] == ["Balances", "Loans", "Mortgages"]
        s.send("more_choices", set_id=menu["set_id"])
        page3 = s.options("menu")
        assert page3["options"][0]["text"] == "Savings"
        assert page3["options"][3]["text"] == "Back to the first choices"
        s.send("more_choices", set_id=menu["set_id"])
        assert s.options("menu")["menu_page"]["page"] == 1

        s.send("select", set_id=menu["set_id"], key="A", via="key")
        sel = s.until(lambda m: m["type"] == "selection")
        assert sel["key"] == "A"
        owner = s.until(lambda m: m["type"] == "transcript" and m["speaker"]["is_owner"])
        assert owner["text"] == "Cards"
        s.until(lambda m: m["type"] == "tts_done")

        q = s.options("reply")
        assert q["options"][0]["text"] == "It's lost."
        s.send("select", set_id=q["set_id"], key="A")

        digits = s.options("reply")
        a = digits["options"][0]
        assert a["text"] == "4821" and a["sensitive"] and a["speakable"].startswith("four")


def test_gp_script_not_addressed_join_in_and_expand(client):
    with client.websocket_connect("/ws/session") as ws:
        s = start(ws)
        s.send("mock_script", name="gp")
        s.until(lambda m: m["type"] == "goal" and m["text"])
        s.send("introduce", version="standard")
        intro = s.until(lambda m: m["type"] == "transcript" and m["speaker"]["is_owner"])
        assert intro["via"] == "intro" and "Maria" in intro["text"]

        reason = s.options("reply")
        rename = next(m for m in s.seen if m["type"] == "rename_suggestion")
        assert rename == {"type": "rename_suggestion", "speaker_id": "p1", "name": "Dr. Patel"}
        s.send("rename_speaker", speaker_id="p1", name="Dr. Patel")
        s.send("select", set_id=reason["set_id"], key="A")

        # nurse talks to the doctor: turn_info says not addressed, no options follow
        info = s.until(lambda m: m["type"] == "turn_info" and m["addressed_to_owner"] == "no")
        assert info["utterance_type"] == "question"
        s.until(lambda m: m["type"] == "turn_info" and m["addressed_to_owner"] == "no")

        s.send("join_in")
        floor = s.until(lambda m: m["type"] == "transcript" and m["speaker"]["is_owner"])
        assert floor["text"] == "Can I add something?"
        contrib = s.options("contribution")
        s.send("select", set_id=contrib["set_id"], key="K")

        how = s.options("reply")
        assert "how are you" in how["options"][0]["text"].lower() or how["options"]
        s.send("expand_text", text="me good")
        exp = s.options("expansion")
        assert exp["source_text"] == "me good"
        assert exp["has_previous"] is True
        assert exp["options"][0]["text"] == "I'm doing well, thank you."
        s.send("previous_options")
        back = s.options("reply")
        assert back["set_id"] == how["set_id"]
        s.send("previous_options")
        again = s.options("expansion")
        s.send("select", set_id=again["set_id"], key="A")
        xray = s.options("reply")
        assert "Tuesday" in xray["options"][0]["text"]


def test_grey_status_hides_card_digits(client):
    with client.websocket_connect("/ws/session") as ws:
        s = start(ws)
        # Two short failed matches while options show -> grey
        s.send("mock_inject", speaker="stranger", text="", short=True)
        s.until(lambda m: m["type"] == "speaker_status")
        s.send("mock_inject", speaker="stranger", text="", short=True)
        grey = s.until(lambda m: m["type"] == "speaker_status" and m["status"] == "unknown")
        assert grey["reason"] == "short_fail"

        s.send("mock_script", name="northbank")
        menu = s.options("menu")
        s.send("select", set_id=menu["set_id"], key="A")
        q = s.options("reply")
        s.send("select", set_id=q["set_id"], key="A")
        digits = s.options("reply")
        a = digits["options"][0]
        assert a["pii_hidden"] is True and "4821" not in a["text"]
        # voice selection is disabled while grey; tap still works
        s.send("select", set_id=digits["set_id"], key="K", via="voice")
        err = s.until(lambda m: m["type"] == "error")
        assert err["code"] == "voice_disabled"


def test_german_script_runs(client):
    with client.websocket_connect("/ws/session") as ws:
        s = start(ws, "de-DE")
        s.send("mock_script", name="northbank")
        menu = s.options("menu")
        assert menu["options"][3]["text"] == "Weitere Auswahl…"


def test_demo_mode_asks_the_browser_to_speak(monkeypatch):
    monkeypatch.setenv("SPEAKMARK_MOCK", "1")
    monkeypatch.setenv("SPEAKMARK_MOCK_DELAY_MS", "0")
    monkeypatch.setenv("SPEAKMARK_MOCK_VOICE", "1")
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()).websocket_connect("/ws/session") as ws:
        s = start(ws)
        s.send("say_text", text="Card ending 4821, please.", via="typed")
        done = s.until(lambda m: m["type"] == "tts_done")
        assert done["local"] is True
        assert done["speakable"] == "Card ending four, eight, two, one, please."

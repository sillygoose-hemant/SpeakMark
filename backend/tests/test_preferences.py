from app.llm.turn import ContextTurn, TurnContext
from app.preferences import PreferenceStore
from app.profile import DEMO_PROFILE
from app.schemas.ws import Style


def test_counts_hints_and_persistence():
    p = PreferenceStore("u1")
    for _ in range(3):
        p.record("reply", "Yes please, thank you.")
    p.record("reply", "Okay.")
    for _ in range(2):
        p.record("greeting", "Hiya!")
    assert p.hints("reply")[0] == "Yes please, thank you."
    assert "Okay." not in p.hints("reply")  # chosen once: not a preference yet
    assert p.hints("greeting")[0] == "Hiya!"
    # reloaded from the encrypted store
    again = PreferenceStore("u1")
    assert again.hints("reply")[0] == "Yes please, thank you."
    assert PreferenceStore("u2").hints("reply") == []


def test_hints_only_reach_the_llm_when_profile_is_allowed():
    def ctx(allowed: bool) -> dict:
        return TurnContext(
            event="other_turn", mode="people", locale="en-GB", style=Style(),
            turns=[ContextTurn("Person 1", "Hi")], profile=DEMO_PROFILE,
            profile_allowed=allowed, hints=["Hiya!"],
        ).payload()  # fmt: skip

    assert ctx(True)["preference_hints"] == ["Hiya!"]
    assert "preference_hints" not in ctx(False) and "profile" not in ctx(False)


def test_concurrent_first_writes_do_not_fail():
    import threading

    stores = [PreferenceStore("race") for _ in range(6)]
    errors = []

    def write(p):
        try:
            p.record("reply", "Yes.")
        except Exception as e:  # pragma: no cover - the assertion reports it
            errors.append(e)

    threads = [threading.Thread(target=write, args=(p,)) for p in stores]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []

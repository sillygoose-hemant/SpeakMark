from app.speaker.status import SpeakerStatusMachine, StatusConfig

OWNER = 0.9
STRANGER = 0.1


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def machine(**kw):
    clock = Clock()
    m = SpeakerStatusMachine(
        StatusConfig(**kw), has_profile=True, threshold=0.6, clock=clock, wall=clock
    )
    return m, clock


def test_no_profile_is_grey_and_stays_grey():
    m = SpeakerStatusMachine(has_profile=False)
    assert m.status == "unknown" and m.reason == "no_profile"
    m.observe(OWNER, 2.0, False)
    assert m.status == "unknown"


def test_green_after_two_consecutive_owner_matches():
    m, _ = machine()
    m.observe(OWNER, 2.0, False)
    assert m.status == "unknown"
    m.observe(OWNER, 2.0, False)
    assert m.status == "verified" and m.streak == 2


def test_timeout_turns_grey_after_60s_without_owner_match():
    m, clock = machine()
    m.observe(OWNER, 2.0, False)
    m.observe(OWNER, 2.0, False)
    clock.t += 59
    assert not m.tick() and m.status == "verified"
    clock.t += 1.5
    assert m.tick() and m.status == "unknown" and m.reason == "timeout"


def test_other_people_never_change_status():
    m, clock = machine()
    m.observe(OWNER, 2.0, False)
    m.observe(OWNER, 2.0, False)
    for _ in range(10):
        m.observe(STRANGER, 3.0, True)  # long utterances by others
        m.observe(STRANGER, 3.0, False)
    assert m.status == "verified"
    # ...and a stranger does not reset the streak towards green either
    m2, _ = machine()
    m2.observe(OWNER, 2.0, False)
    m2.observe(STRANGER, 3.0, False)
    m2.observe(OWNER, 2.0, False)
    assert m2.status == "verified"


def test_one_short_stranger_hello_does_not_turn_grey():
    m, _ = machine()
    m.observe(OWNER, 2.0, False)
    m.observe(OWNER, 2.0, False)
    m.observe(STRANGER, 0.6, True)  # "Hello?" while options are showing
    assert m.status == "verified"
    m.observe(OWNER, 0.5, True)  # owner match resets the short-fail counter
    m.observe(STRANGER, 0.6, True)
    assert m.status == "verified"


def test_two_consecutive_short_failures_while_options_showing_turn_grey():
    m, _ = machine()
    m.observe(OWNER, 2.0, False)
    m.observe(OWNER, 2.0, False)
    m.observe(STRANGER, 0.5, True)
    m.observe(STRANGER, 0.7, True)
    assert m.status == "unknown" and m.reason == "short_fail"


def test_short_failures_without_options_do_not_count():
    m, _ = machine()
    m.observe(OWNER, 2.0, False)
    m.observe(OWNER, 2.0, False)
    m.observe(STRANGER, 0.5, False)
    m.observe(STRANGER, 0.5, False)
    assert m.status == "verified"


def test_reverify_failure_turns_grey_and_success_turns_green():
    m, _ = machine()
    m.observe(OWNER, 2.0, False)
    m.observe(OWNER, 2.0, False)
    assert not m.reverify([STRANGER, STRANGER, OWNER, STRANGER])
    assert m.status == "unknown" and m.reason == "reverify_failed"
    assert m.reverify([OWNER, OWNER, OWNER, STRANGER])
    assert m.status == "verified"


def test_streak_is_configurable():
    m, _ = machine(required_streak=3)
    m.observe(OWNER, 2.0, False)
    m.observe(OWNER, 2.0, False)
    assert m.status == "unknown"
    m.observe(OWNER, 2.0, False)
    assert m.status == "verified"

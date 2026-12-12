from app import usage
from app.admin import main, report_rows


def test_invite_and_report(capsys):
    main(["invite", "--email", "aisha@example.com"])
    out = capsys.readouterr().out
    assert "Invite for aisha@example.com:" in out
    main(["users"])
    assert "aisha@example.com" in capsys.readouterr().out

    usage.record("u1", "llm", "m", 400, 0.001, True)
    usage.record("u1", "llm", "m", 800, 0.002, True)
    usage.record("u1", "stt", "m", 300, 0.0005, False)
    table, pct = report_rows(1)
    assert table[0][2:6] == (1, 2, 0, 1)
    assert abs(table[0][6] - 0.0035) < 1e-9
    assert pct["llm"]["n"] == 2 and pct["llm"]["p50"] == 600
    main(["report"])
    assert "latency" in capsys.readouterr().out

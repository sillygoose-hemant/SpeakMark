"""Admin CLI (brief §19).

    python -m app.admin invite --email tom@example.com
    python -m app.admin users
    python -m app.admin report [--days 7]

The report shows usage and cost per user per day and latency percentiles per call type.
It never contains conversation content (none is stored).
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import numpy as np
from sqlmodel import Session, select

from app.auth import new_invite
from app.db import Invite, UsageRecord, User, VoiceProfile, engine


def cmd_invite(email: str) -> None:
    with Session(engine()) as db:
        code = new_invite(db, email)
    print(f"Invite for {email}: {code}")
    print("They sign in with this email, the code, and a passcode they choose.")


def cmd_users() -> None:
    with Session(engine()) as db:
        users = db.exec(select(User)).all()
        voices = {v.user_id for v in db.exec(select(VoiceProfile)).all()}
        invites = db.exec(select(Invite).where(Invite.used_at == None)).all()  # noqa: E711
    for u in users:
        voice = "yes" if u.id in voices else "no"
        print(f"{u.id:18} {u.email:32} voice={voice:3} since {u.created_at:%Y-%m-%d}")
    for i in invites:
        print(f"{'(invited)':18} {i.email:32} code={i.code}")


def report_rows(days: int) -> tuple[list[tuple], dict[str, dict[str, float]]]:
    since = (datetime.now(UTC) - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    with Session(engine()) as db:
        rows = db.exec(select(UsageRecord).where(UsageRecord.day >= since)).all()
        emails = {u.id: u.email for u in db.exec(select(User)).all()}
    per: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: defaultdict(float))
    lat: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        k = (r.day, emails.get(r.user_id, r.user_id))
        per[k][f"{r.kind}_calls"] += 1
        per[k]["cost"] += r.cost
        per[k]["errors"] += 0 if r.ok else 1
        if r.ok:
            lat[r.kind].append(r.ms)
    table = [
        (
            day,
            who,
            int(v["stt_calls"]),
            int(v["llm_calls"]),
            int(v["tts_calls"]),
            int(v["errors"]),
            v["cost"],
        )
        for (day, who), v in sorted(per.items())
    ]
    pct = {
        kind: {
            "n": len(ms),
            "p50": float(np.percentile(ms, 50)),
            "p95": float(np.percentile(ms, 95)),
        }
        for kind, ms in lat.items()
        if ms
    }
    return table, pct


def cmd_report(days: int) -> None:
    table, pct = report_rows(days)
    print(f"{'day':10} {'user':30} {'stt':>5} {'llm':>5} {'tts':>5} {'err':>4} {'cost $':>8}")
    for day, who, stt, llm, tts, err, cost in table:
        print(f"{day:10} {who:30} {stt:5} {llm:5} {tts:5} {err:4} {cost:8.4f}")
    print("\nlatency (ms, successful calls)")
    for kind, v in sorted(pct.items()):
        print(f"  {kind:4} n={v['n']:<6} p50={v['p50']:7.0f} p95={v['p95']:7.0f}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.admin")
    sub = ap.add_subparsers(dest="cmd", required=True)
    inv = sub.add_parser("invite", help="create an invite code")
    inv.add_argument("--email", required=True)
    sub.add_parser("users", help="list users and open invites")
    rep = sub.add_parser("report", help="usage, cost and latency")
    rep.add_argument("--days", type=int, default=7)
    args = ap.parse_args(argv)
    if args.cmd == "invite":
        cmd_invite(args.email)
    elif args.cmd == "users":
        cmd_users()
    else:
        cmd_report(args.days)
    return 0


if __name__ == "__main__":
    sys.exit(main())

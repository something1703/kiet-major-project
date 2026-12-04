"""
Server commands, run inside the API image by the `kpp` tool (deployment.md §5.4):

    python -m app.cli admin-add --email someone@kiet.edu --role super_admin [--name "Dr. A. Sharma"]
        The first super admin at install, and emergency access. Creates the person if they were not imported yet.
    python -m app.cli verify-log
        Recomputes the activity-log chain and checks the anchors. Exit code 0 only when everything matches.
    python -m app.cli email-test someone@kiet.edu
        Sends one email now through the configured backend.

Both write as the system actor; admin-add is in the activity log like any other change.
"""

import argparse
import sys

from sqlalchemy import select

from .db import get_sessionmaker
from .ids import uuid7
from .models import ROLES, Person, RoleAssignment
from .services import audit

UNIVERSITY_ROLES = ("super_admin",)


def admin_add(email: str, role: str, name: str | None) -> int:
    email = email.strip().lower()
    if role not in UNIVERSITY_ROLES:
        print(f"Only {', '.join(UNIVERSITY_ROLES)} can be given here; other roles are given in the portal.", file=sys.stderr)
        return 2
    with get_sessionmaker()() as db:
        person = db.scalar(select(Person).where(Person.email == email))
        if person is None:
            if not name:
                print(f"{email} is not in the portal yet. Run again with --name to add them as faculty.", file=sys.stderr)
                return 2
            person = Person(id=uuid7(), kind="faculty", email=email, name=name.strip())
            db.add(person)
            db.flush()
            audit.record(
                db, audit.SYSTEM, "people.create", "person", person.id, after={"email": email, "name": person.name, "kind": "faculty"}
            )
        exists = db.scalar(
            select(RoleAssignment.id).where(
                RoleAssignment.person_id == person.id, RoleAssignment.role == role, RoleAssignment.revoked_at.is_(None)
            )
        )
        if exists:
            print(f"{email} is already {role}.")
            return 0
        assignment = RoleAssignment(id=uuid7(), person_id=person.id, role=role, scope_type="university")
        db.add(assignment)
        db.flush()
        audit.record(
            db,
            audit.SYSTEM,
            "roles.assign",
            "role_assignment",
            assignment.id,
            after={"person_id": person.id, "role": role, "scope_type": "university"},
            reason="Given on the server with `kpp admin add`.",
        )
        db.commit()
    print(f"{email} is now {role}.")
    return 0


def verify_log() -> int:
    with get_sessionmaker()() as db:
        result = audit.verify(db)
    if result.ok:
        print(f"Activity log verified: {result.entries} entries, last {result.last_id}, hash {result.last_hash}.")
        return 0
    print(f"ACTIVITY LOG PROBLEM: {result.problem}", file=sys.stderr)
    return 1


def email_test(address: str) -> int:
    """Sends one email straight away through the configured backend (`kpp email test <address>`, Phase 1 step 9)."""
    from . import emails
    from .config import get_settings

    settings = get_settings()
    text, html = emails.layout("Test email from KIET Projects", [f"Sent by `kpp email test` with EMAIL_BACKEND={settings.email_backend}."])
    emails.send(emails.Email(to=address, subject="KIET Projects test email", text=text, html=html))
    print(f"Sent to {address} ({settings.email_backend} backend).")
    return 0


FROZEN = 3  # exit code of `freeze status` while the freeze is on, so `kpp update` can test it


def freeze(action: str, reason: str | None, who: str) -> int:
    from .services import freeze as release_freeze

    with get_sessionmaker()() as db:
        if action == "status":
            value = release_freeze.current(db)
            if value is None:
                print("Releases are allowed (no freeze).")
                return 0
            print(f"FROZEN since {value['at']} by {value['by']}: {value['reason']}")
            return FROZEN
        if not reason:
            print('Give a reason: --reason "..." (it is kept in the activity log).', file=sys.stderr)
            return 2
        value = release_freeze.set_freeze(db, audit.Actor(None, who or "system"), action == "on", reason)
    print(("Freeze is ON: " if value["on"] else "Freeze is off: ") + value["reason"])
    return 0


def record_release(version: str, digest: str, channel: str) -> int:
    """`kpp update` records every release it completes (deployment §5.3 step 11)."""
    with get_sessionmaker()() as db:
        audit.record(
            db, audit.SYSTEM, "release.deployed", "release", version, after={"version": version, "digest": digest, "channel": channel}
        )
        db.commit()
    return 0


def alert(subject: str, body: str) -> int:
    """Sends an alert to ALERT_EMAILS now (not queued: the worker may be what is down). Used by `kpp` (deployment §7)."""
    from . import emails
    from .config import get_settings

    settings = get_settings()
    if not settings.alert_emails:
        print("ALERT_EMAILS is not set; alert only printed:", subject, file=sys.stderr)
        return 0
    text, html = emails.layout(subject, body.splitlines() or [subject])
    for address in settings.alert_emails:
        emails.send(emails.Email(to=address, subject=f"KIET Projects alert: {subject}", text=text, html=html))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("admin-add", help="give someone a university-wide role")
    add.add_argument("--email", required=True)
    add.add_argument("--role", required=True, choices=ROLES)
    add.add_argument("--name")
    commands.add_parser("verify-log", help="check the activity log's hash chain and anchors")
    test = commands.add_parser("email-test", help="send a test email now")
    test.add_argument("address")
    frozen = commands.add_parser("freeze", help="block or allow production releases (status exits 3 while frozen)")
    frozen.add_argument("action", choices=("on", "off", "status"))
    frozen.add_argument("--reason")
    frozen.add_argument("--by", default="", help="who, for the activity log (kpp passes the server user)")
    release = commands.add_parser("record-release", help="log a completed release")
    release.add_argument("--version", required=True)
    release.add_argument("--digest", required=True)
    release.add_argument("--channel", required=True)
    alerting = commands.add_parser("alert", help="email ALERT_EMAILS now")
    alerting.add_argument("subject")
    alerting.add_argument("body", nargs="?", default="")
    args = parser.parse_args(argv)
    match args.command:
        case "admin-add":
            return admin_add(args.email, args.role, args.name)
        case "email-test":
            return email_test(args.address)
        case "freeze":
            return freeze(args.action, args.reason, args.by)
        case "record-release":
            return record_release(args.version, args.digest, args.channel)
        case "alert":
            return alert(args.subject, args.body)
    return verify_log()


if __name__ == "__main__":
    sys.exit(main())

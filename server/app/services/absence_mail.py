"""Emailing the students marked absent at a review, their guides and the dean (added 11 Dec 2026).

From the review's "Marking and results" view, one button: each absent student gets their own email, each guide an absence
report listing their team's absent students and asking for their marks (the guide gives an absent student's marks, not
the judges), and the department's dean one report listing everyone. Students on leave are
included only when the sender ticks it. Every email also lands in the person's notifications (services/notifications).

A student is emailed once per review: their notification is keyed by review and student, so pressing the button again
emails only students marked absent since the last time. Each send is kept as a message (the broadcast table, so it shows
in Messages) and in the activity log. Attendance and marks are only read here, never changed.
"""

import uuid
from collections import defaultdict
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import permissions
from ..config import get_settings
from ..errors import ApiError
from ..ids import uuid7
from ..models import Attendance, Broadcast, Notification, Person, Phase, Team, TeamMember, TeamMentor
from ..permissions import Principal
from ..policy.marks import ATTENDANCE_WORDS, NO_MARKS
from . import assessment, audit, limits, notifications
from .assessment import IST

SENDS_PER_HOUR = 20
NOTE_MAX = 1000


def _key(phase_id: uuid.UUID, student_id: uuid.UUID) -> str:
    """The student's notification event; notify() adds the person's id to make the stored key."""
    return f"absence:{phase_id}:{student_id}"


def _phase(db: Session, principal: Principal, phase_id: uuid.UUID) -> tuple[Phase, Any, int]:
    phase = db.get(Phase, phase_id)
    if phase is None:
        raise ApiError("This review was not found.", 404)
    target, department = assessment.phase_target(db, phase)
    permissions.require(principal, "attendance.notify", target, entity=str(phase.id))
    return phase, target, department


def _absent(db: Session, phase: Phase) -> list[dict[str, Any]]:
    """Students of the review marked absent or on leave, still in their team, by team code and name."""
    rows = db.execute(
        select(Attendance, Person, Team)
        .join(Person, Person.id == Attendance.person_id)
        .join(Team, Team.id == Attendance.team_id)
        .join(TeamMember, (TeamMember.team_id == Team.id) & (TeamMember.person_id == Person.id) & TeamMember.left_at.is_(None))
        .where(Attendance.phase_id == phase.id, Attendance.status.in_(NO_MARKS))
        .order_by(Team.code, Attendance.status, Person.name)
    ).all()
    keys = {f"{_key(phase.id, person.id)}:{person.id}": person.id for _, person, _ in rows}
    emailed = dict(
        db.execute(select(Notification.person_id, Notification.created_at).where(Notification.idempotency_key.in_(list(keys)))).all()
    )
    return [
        {
            "id": person.id,
            "name": person.name,
            "roll_no": person.roll_no,
            "active": person.active,
            "status": row.status,
            "marked_at": row.marked_at,
            "emailed_at": emailed.get(person.id),
            "team": team,
        }
        for row, person, team in rows
    ]


def _guides(db: Session, team_ids: set[uuid.UUID]) -> dict[uuid.UUID, list[tuple[uuid.UUID, str, str]]]:
    """Each team's current guides (supervisor first): (person id, name, kind)."""
    out: dict[uuid.UUID, list[tuple[uuid.UUID, str, str]]] = defaultdict(list)
    if not team_ids:
        return out
    rows = db.execute(
        select(TeamMentor.team_id, Person.id, Person.name, TeamMentor.kind)
        .join(Person, Person.id == TeamMentor.person_id)
        .where(TeamMentor.team_id.in_(team_ids), TeamMentor.to_at.is_(None))
        .order_by(TeamMentor.kind.desc(), Person.name)
    ).all()
    for team_id, person_id, name, kind in rows:
        out[team_id].append((person_id, name, kind))
    return out


def _deans(db: Session, department: int) -> list[tuple[uuid.UUID, str]]:
    ids = notifications.holders(db, "dean", "department", department)
    if not ids:
        return []
    return list(db.execute(select(Person.id, Person.name).where(Person.id.in_(ids), Person.active).order_by(Person.name)).tuples())


def overview(db: Session, principal: Principal, phase_id: uuid.UUID) -> dict[str, Any]:
    """Who was absent or on leave, who guides them, the dean, and who has been emailed already."""
    phase, _, department = _phase(db, principal, phase_id)
    students = _absent(db, phase)
    guides = _guides(db, {s["team"].id for s in students})
    teams: dict[uuid.UUID, dict[str, Any]] = {}
    for student in students:
        team = student.pop("team")
        entry = teams.setdefault(
            team.id,
            {
                "team_id": team.id,
                "code": team.code,
                "title": team.title,
                "guides": [{"name": name, "kind": kind} for _, name, kind in guides.get(team.id, [])],
                "students": [],
            },
        )
        entry["students"].append(student)
    sent = db.execute(
        select(Broadcast, Person.name)
        .join(Person, Person.id == Broadcast.sent_by)
        .where(Broadcast.audience["kind"].astext == "absence", Broadcast.audience["phase_id"].astext == str(phase.id))
        .order_by(Broadcast.created_at.desc())
    ).all()
    return {
        "phase_id": phase.id,
        "phase": phase.name,
        "state": phase.state,
        # False on a server whose email is written to the log only: the notifications still arrive in the portal.
        "email_on": get_settings().email_backend == "smtp",
        "deans": [name for _, name in _deans(db, department)],
        "teams": list(teams.values()),
        "sent": [
            {
                "at": b.created_at,
                "by": name,
                "students": len(b.audience.get("students") or []),
                "recipients": b.recipients,
                "include_leave": bool(b.audience.get("include_leave")),
            }
            for b, name in sent
        ],
    }


def _when(student: dict[str, Any]) -> str:
    return f" on {student['marked_at'].astimezone(IST).strftime('%d %b %Y')}" if student["marked_at"] else ""


def _line(student: dict[str, Any]) -> str:
    roll = f", {student['roll_no']}" if student["roll_no"] else ""
    return f"• {student['name']}{roll}: {ATTENDANCE_WORDS[student['status']]}"


def send(db: Session, principal: Principal, phase_id: uuid.UUID, include_leave: bool, note: str | None) -> dict[str, Any]:
    """Emails the students not emailed yet for this review, their guides and the dean. Returns who got what."""
    phase, target, department = _phase(db, principal, phase_id)
    if phase.state == "draft":
        raise ApiError("This review has not opened yet, so nobody has been marked absent.", 422)
    # Two presses at once: the second waits here, then finds nobody new. A lock of its own, so marking is never held up.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"absence-mail:{phase.id}"))))
    note = (note or "").strip() or None
    if note and len(note) > NOTE_MAX:
        raise ApiError(f"Keep the note under {NOTE_MAX} characters.", 422)
    statuses = NO_MARKS if include_leave else ("absent",)
    due = [s for s in _absent(db, phase) if s["status"] in statuses and s["active"] and s["emailed_at"] is None]
    if not due:
        raise ApiError("Everyone marked absent has already been emailed. Nobody new to tell.", 422, code="no_recipients")
    limits.hit(
        f"absence-mail:{principal.person_id}", SENDS_PER_HOUR, timedelta(hours=1), "You have sent many emails this hour. Try again later."
    )

    teams: dict[uuid.UUID, Team] = {s["team"].id: s["team"] for s in due}
    guides = _guides(db, set(teams))
    deans = _deans(db, department)
    send_id = uuid7()
    note_lines = f"\n\nNote from {principal.name}: {note}" if note else ""
    settings = get_settings()
    review_link = f"/staff/assessment/?run={phase.programme_run_id}&phase={phase.id}&view=marking"
    emails = 0

    # The students, one email each.
    for student in due:
        team = student["team"]
        names = [name for _, name, _ in guides.get(team.id, [])]
        word = "on leave" if student["status"] == "leave" else "absent"
        who = f"your guide ({', '.join(names)})" if names else "your project coordinator"
        told = " and ".join(([("your guides" if len(names) > 1 else "your guide")] if names else []) + (["the dean"] if deans else []))
        body = (
            f'You were marked {word} at {phase.name}{_when(student)}, for team {team.code}, "{team.title}".\n'
            f"The judges do not mark a student who was {word}: {who} gives your marks for this review. Speak to them today."
            f"{f' We have told {told} as well.' if told else ''}\n"
            f"If you were there and this is a mistake, tell {who} so the attendance can be corrected.{note_lines}"
        )
        emails += notifications.notify(
            db,
            [student["id"]],
            kind="absence",
            key=_key(phase.id, student["id"]),
            title=f"You were marked {word} at {phase.name}",
            body=body,
            student_link="/team/",
        )

    # Each guide, one email for all of their teams' students in this send.
    by_guide: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for student in due:
        for person_id, _, _ in guides.get(student["team"].id, []):
            by_guide[person_id].append(student)
    for guide_id, students in by_guide.items():
        lines = []
        for team_id in dict.fromkeys(s["team"].id for s in students):
            team = teams[team_id]
            lines.append(f'Team {team.code}, "{team.title}":')
            lines += [_line(s) for s in students if s["team"].id == team_id]
        count = len(students)
        emails += notifications.notify(
            db,
            [guide_id],
            kind="absence",
            key=f"absence:{phase.id}:send:{send_id}",
            title=f"Absence report, {phase.name}: give the marks of {count} {'student' if count == 1 else 'students'}",
            body="\n".join(
                [
                    f"These students of the teams you guide were marked absent or on leave at {phase.name}:",
                    *lines,
                    "The judges do not mark them: as their guide, you give their marks for every part of this review. "
                    "Open Judging in KIET Projects, choose the team and enter their marks.",
                    "Each student has been emailed too. If a student was there, ask the panel or the project coordinator to"
                    " correct the attendance.",
                ]
            )
            + note_lines,
            staff_link=(
                f"/staff/score/?phase={phase.id}&team={students[0]['team'].id}"
                if len({s["team"].id for s in students}) == 1
                else "/staff/judge/"
            ),
        )

    # The dean, one email listing everyone in this send.
    if deans:
        lines = []
        for team in teams.values():
            names = ", ".join(name for _, name, _ in guides.get(team.id, [])) or "no guide"
            lines.append(f"Team {team.code} (guide: {names}):")
            lines += [_line(s) for s in due if s["team"].id == team.id]
        count = len(due)
        emails += notifications.notify(
            db,
            [person_id for person_id, _ in deans],
            kind="absence",
            key=f"absence:{phase.id}:send:{send_id}:dean",
            title=f"Absence report, {phase.name}: {count} {'student' if count == 1 else 'students'} absent",
            body="\n".join(
                [
                    f"These students were marked absent or on leave at {phase.name}. They have been emailed, and their guides"
                    " have been asked to give their marks.",
                    *lines,
                ]
            )
            + note_lines,
            staff_link=review_link,
        )

    label = f"Absent at {phase.name}"
    message = Broadcast(
        id=send_id,
        sent_by=principal.person_id,
        department_id=department,
        audience={
            "kind": "absence",
            "phase_id": str(phase.id),
            "include_leave": include_leave,
            "students": [str(s["id"]) for s in due],
        },
        audience_label=f"{label}: {len(due)} students, their guides and the dean",
        title=label,
        body=note or f"Emailed {len(due)} students, {len(by_guide)} guides and {len(deans)} deans.",
        link=None,
        recipients=emails,
    )
    db.add(message)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(permissions.granting(principal, "attendance.notify", target)),
        "attendance.notify",
        "phase",
        phase.id,
        after={
            "students": [str(s["id"]) for s in due],
            "guides": len(by_guide),
            "deans": len(deans),
            "include_leave": include_leave,
            "note": note,
            "emails": emails,
        },
        department_id=department,
    )
    db.commit()
    return {
        "students": len(due),
        "guides": len(by_guide),
        "deans": len(deans),
        "emails": emails,
        "email_on": settings.email_backend == "smtp",
        "teams_without_guide": [t.code for t in teams.values() if not guides.get(t.id)],
    }

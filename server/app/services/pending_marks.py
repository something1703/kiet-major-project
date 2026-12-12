"""Reminding the judges and guides who still have marks to give at a review, with the list to the dean (added 12 Dec 2026).

From Messages → Pending marking (and the review's "Marking and results" view): the list of every faculty member who still
owes marks, worked out exactly as the marking progress shows it (services/results.progress), and one button. Each person
chosen gets one email listing their teams and the students whose marks are still missing; the department's dean and the
sender get one list of everyone. Every email also lands in the person's notifications.

A reminder can be sent again (marking can take days): each send is its own message, kept in Messages and in the activity
log, and the list shows when each person was last reminded. Marks are only read here, never changed.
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
from ..models import Broadcast, Mark, Notification, Person, Phase, Team
from ..permissions import Principal
from . import assessment, audit, limits, notifications, results

SENDS_PER_HOUR = 20
NOTE_MAX = 1000
KEY = "marking.remind"


def _phase(db: Session, principal: Principal, phase_id: uuid.UUID) -> tuple[Phase, Any, int]:
    phase = db.get(Phase, phase_id)
    if phase is None:
        raise ApiError("This review was not found.", 404)
    target, department = assessment.phase_target(db, phase)
    permissions.require(principal, "marking.remind", target, entity=str(phase.id))
    return phase, target, department


def _student(row: dict[str, Any]) -> dict[str, Any]:
    return {"id": row["student_id"], "name": row["name"], "roll_no": row["roll_no"], "absent": row["absent"]}


def _pending(db: Session, principal: Principal, phase: Phase) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Who still owes marks: person id → their teams and the students still to mark; and the teams with no guide."""
    progress = results.progress(db, principal, phase.id)
    rubric = assessment.rubric(db, phase.id)
    guide_parts = {str(c["id"]) for c in rubric if c["assessor_kind"] == "supervisor"}
    panel = results._panel_criteria(db, phase.id)
    owed: dict[str, list[dict[str, Any]]] = defaultdict(list)
    no_guide: list[dict[str, Any]] = []
    for row in progress["teams"]:
        judges = row["waiting_ids"]
        guides = row["guide_ids"] if row["guide_state"] in ("waiting", "marking") else []
        if row["guide_state"] == "no_guide":
            no_guide.append({"team_id": row["team_id"], "code": row["code"]})
        if not judges and not guides:
            continue
        team = db.get(Team, row["team_id"])
        students = results.team_results(db, phase, team)
        base = {"team_id": team.id, "code": team.code, "title": team.title}
        if guides:
            # The guide's part for the students who presented; every part for those absent or on leave.
            left = [
                _student(s)
                for s in students
                if any(
                    k["given"] < k["required"] for c in s["components"] if s["absent"] or str(c["id"]) in guide_parts for k in c["criteria"]
                )
            ]
            for person_id in guides:
                owed[person_id].append({**base, "as": "guide", "students": left})
        if judges:
            present = [s for s in students if not s["absent"]]
            given = defaultdict(int)
            for assessor, student, count in db.execute(
                select(Mark.assessor_id, Mark.student_id, func.count())
                .where(Mark.team_id == team.id, Mark.criterion_id.in_(panel))
                .group_by(Mark.assessor_id, Mark.student_id)
            ):
                given[(str(assessor), student)] = count
            for person_id in judges:
                left = [_student(s) for s in present if given[(person_id, s["student_id"])] < len(panel)]
                owed[person_id].append({**base, "as": "judge", "students": left})
    ids = [uuid.UUID(person_id) for person_id in owed]
    people = {str(p.id): p for p in db.scalars(select(Person).where(Person.id.in_(ids)))} if ids else {}
    out = {
        person_id: {
            "person_id": person_id,
            "name": people[person_id].name,
            "email": people[person_id].email,
            "active": people[person_id].active,
            "teams": sorted(items, key=lambda item: (item["as"] != "guide", item["code"])),
        }
        for person_id, items in owed.items()
        if person_id in people
    }
    return out, no_guide


def _deans(db: Session, department: int) -> list[tuple[uuid.UUID, str]]:
    ids = notifications.holders(db, "dean", "department", department)
    if not ids:
        return []
    return list(db.execute(select(Person.id, Person.name).where(Person.id.in_(ids), Person.active).order_by(Person.name)).all())


def _last_reminded(db: Session, phase: Phase, people: list[str]) -> dict[str, Any]:
    if not people:
        return {}
    rows = db.execute(
        select(Notification.person_id, func.max(Notification.created_at))
        .where(
            Notification.kind == KEY,
            Notification.idempotency_key.like(f"{KEY}:{phase.id}:send:%"),
            Notification.person_id.in_([uuid.UUID(p) for p in people]),
        )
        .group_by(Notification.person_id)
    ).all()
    return {str(person_id): at for person_id, at in rows}


def overview(db: Session, principal: Principal, phase_id: uuid.UUID) -> dict[str, Any]:
    """Every judge and guide who still has marks to give, what they owe, and when they were last reminded."""
    phase, _, department = _phase(db, principal, phase_id)
    owed, no_guide = _pending(db, principal, phase)
    reminded = _last_reminded(db, phase, list(owed))
    sent = db.execute(
        select(Broadcast, Person.name)
        .join(Person, Person.id == Broadcast.sent_by)
        .where(Broadcast.audience["kind"].astext == "marking", Broadcast.audience["phase_id"].astext == str(phase.id))
        .order_by(Broadcast.created_at.desc())
    ).all()
    return {
        "phase_id": phase.id,
        "phase": phase.name,
        "state": phase.state,
        "email_on": get_settings().email_backend == "smtp",
        "deans": [name for _, name in _deans(db, department)],
        "people": sorted(
            ({**person, "reminded_at": reminded.get(person["person_id"])} for person in owed.values()),
            key=lambda person: person["name"],
        ),
        "teams_without_guide": [team["code"] for team in no_guide],
        "sent": [
            {"at": b.created_at, "by": name, "people": len(b.audience.get("people") or []), "recipients": b.recipients} for b, name in sent
        ],
    }


def _student_line(student: dict[str, Any]) -> str:
    roll = f" ({student['roll_no']})" if student["roll_no"] else ""
    return f"{student['name']}{roll}{', absent' if student['absent'] else ''}"


def _team_line(item: dict[str, Any]) -> str:
    head = f'• {results_group(item["code"])}, "{item["title"] or "no title yet"}"'
    if not item["students"]:
        return f"{head}: every mark is in, but the sheet is not submitted yet. Open it and press Submit."
    count = len(item["students"])
    return f"{head}: {count} {'student' if count == 1 else 'students'} to mark: {'; '.join(_student_line(s) for s in item['students'])}"


def results_group(code: str) -> str:
    number = results.group_number(code)
    return f"Group {number} ({code})" if number is not None else code


def send(db: Session, principal: Principal, phase_id: uuid.UUID, people: list[uuid.UUID] | None, note: str | None) -> dict[str, Any]:
    """Emails each chosen judge and guide what they still have to mark, and the dean and the sender the whole list."""
    phase, target, department = _phase(db, principal, phase_id)
    if phase.state == "draft":
        raise ApiError("This review has not opened yet, so there are no marks to give.", 422)
    if phase.state == "published":
        raise ApiError("The results of this review are published, so marking is over.", 422)
    note = (note or "").strip() or None
    if note and len(note) > NOTE_MAX:
        raise ApiError(f"Keep the note under {NOTE_MAX} characters.", 422)
    # Two presses at once: the second waits here, then sends its own reminder.
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"marking-remind:{phase.id}"))))
    owed, no_guide = _pending(db, principal, phase)
    chosen = {str(p) for p in people} if people is not None else set(owed)
    due = [owed[p] for p in sorted(owed, key=lambda p: owed[p]["name"]) if p in chosen and owed[p]["active"]]
    if not due:
        raise ApiError("Nobody chosen still has marks to give. Everyone's marks are in.", 422, code="no_recipients")
    busy = "You have sent many reminders this hour. Try again later."
    limits.hit(f"marking-remind:{principal.person_id}", SENDS_PER_HOUR, timedelta(hours=1), busy)
    send_id = uuid7()
    note_lines = f"\n\nNote from {principal.name}: {note}" if note else ""
    emails = 0

    for person in due:
        guide = [item for item in person["teams"] if item["as"] == "guide"]
        judge = [item for item in person["teams"] if item["as"] == "judge"]
        lines = [f"Your marks for {phase.name} are not all in yet. Please give them as soon as you can."]
        if guide:
            lines += ["", "As guide (your part, and every mark of a student who was absent):", *map(_team_line, guide)]
        if judge:
            lines += ["", "As judge:", *map(_team_line, judge)]
        lines += ["", "Open Judging in KIET Projects, choose the team, enter the marks and press Submit."]
        teams = len(person["teams"])
        emails += notifications.notify(
            db,
            [uuid.UUID(person["person_id"])],
            kind=KEY,
            key=f"{KEY}:{phase.id}:send:{send_id}",
            title=f"Marks still to give, {phase.name}: {teams} {'team' if teams == 1 else 'teams'}",
            body="\n".join(lines) + note_lines,
            staff_link="/staff/judge/",
        )

    # The dean and the sender: one list of everyone reminded, and the teams that have no guide.
    deans = _deans(db, department)
    summary_to = list(dict.fromkeys([person_id for person_id, _ in deans] + [principal.person_id]))
    lines = [f"These faculty members still have marks to give for {phase.name}. Each has been emailed what they owe.", ""]
    for person in due:
        parts = []
        for kind in ("guide", "judge"):
            codes = [results_group(item["code"]) for item in person["teams"] if item["as"] == kind]
            if codes:
                parts.append(f"{kind} of {', '.join(codes)}")
        students = sum(len(item["students"]) for item in person["teams"])
        lines.append(f"• {person['name']}: {'; '.join(parts)} ({students} {'student' if students == 1 else 'students'} to mark)")
    if no_guide:
        lines += ["", f"No guide assigned, so nobody gives the guide's marks: {', '.join(results_group(t['code']) for t in no_guide)}."]
    emails += notifications.notify(
        db,
        summary_to,
        kind=KEY,
        key=f"{KEY}:{phase.id}:summary:{send_id}",
        title=f"Marking pending, {phase.name}: {len(due)} faculty {'member' if len(due) == 1 else 'members'}",
        body="\n".join(lines) + note_lines,
        staff_link=f"/staff/messages/?tab=marking&run={phase.programme_run_id}&phase={phase.id}",
    )

    label = f"Marks pending at {phase.name}"
    message = Broadcast(
        id=send_id,
        sent_by=principal.person_id,
        department_id=department,
        audience={"kind": "marking", "phase_id": str(phase.id), "people": [person["person_id"] for person in due]},
        audience_label=f"{label}: {len(due)} judges and guides{', the dean' if deans else ''} and you",
        title=f"Reminder: marks pending at {phase.name}",
        body=note or f"Reminded {len(due)} faculty members; the list went to {'the dean and ' if deans else ''}the sender.",
        link=None,
        recipients=emails,
    )
    db.add(message)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(permissions.granting(principal, "marking.remind", target)),
        "marking.remind",
        "phase",
        phase.id,
        after={"people": [person["person_id"] for person in due], "deans": len(deans), "note": note, "emails": emails},
        department_id=department,
    )
    db.commit()
    return {
        "people": len(due),
        "deans": len(deans),
        "emails": emails,
        "email_on": get_settings().email_backend == "smtp",
        "teams_without_guide": [t["code"] for t in no_guide],
    }

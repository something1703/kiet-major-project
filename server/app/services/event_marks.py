"""Taking an event: attendance and, for a marked event, marks (docs/plan/06 §7).

The admin who creates an event may make it a marked event by choosing its total (50, 80, 100: any number) and, if they
like, splitting it into criteria. Staff named on the event as assessors take it: they mark each student present or
absent, then give marks per student, per criterion; the department's managers also take attendance. Nothing is
invented: an absent student has no marks, and a student whose marks are not all in has no total ("not marked yet").
Each criterion's score is the average of the assessors' marks (app/policy/marks.py), counted once every current
assessor has marked it. Students see their marks and remarks when a manager releases them; a change after that needs
a reason. Every change is in the activity log, in the same transaction.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..models import (
    Department,
    Event,
    EventAssessor,
    EventAttendance,
    EventCriterion,
    EventMark,
    EventRemark,
    Person,
    Section,
    Team,
    TeamMember,
)
from ..permissions import Grant, Principal, Target
from ..policy.marks import ATTENDANCE_WORDS, NO_MARKS, criterion_score, r2
from . import audit, events, notifications

MAX_TOTAL = Decimal(1000)
# Assessors may open the sheet this long before the start (to check the roster); "during the event" in practice.
OPENS_BEFORE = timedelta(hours=1)
LIVE = ("forming", "active")


def _target(event: Event, own: bool = False) -> Target:
    return Target(department_id=event.department_id, programme=event.programme, own=own)


def is_assessor(db: Session, event_id: uuid.UUID, person_id: uuid.UUID) -> bool:
    return db.get(EventAssessor, (event_id, person_id)) is not None


def criteria(db: Session, event_id: uuid.UUID) -> list[EventCriterion]:
    return list(db.scalars(select(EventCriterion).where(EventCriterion.event_id == event_id).order_by(EventCriterion.sort)))


def has_marks(db: Session, event_id: uuid.UUID) -> bool:
    return db.scalar(select(func.count()).select_from(EventMark).where(EventMark.event_id == event_id)) > 0


# ---------- Setting up: the total, its criteria, the assessors ----------


def set_rubric(
    db: Session,
    principal: Principal,
    event: Event,
    max_marks: Decimal | None,
    lines: list[dict[str, Any]] | None,
    grant: Grant,
    reason: str | None = None,
) -> None:
    """Makes the event marked (or not). Without lines, one criterion "Marks" carries the whole total. Changes only until the
    first mark is given. Called inside the caller's transaction; logged here."""
    if event.phase_id is not None and max_marks is not None:
        raise ApiError(
            "A presentation linked to a phase is marked with the phase's rubric, on the judging screen.", 422, code="phase_rubric"
        )
    if has_marks(db, event.id):
        raise ApiError("Marks have been given for this event, so its total and criteria can't change.", 409, code="marks_exist")
    if max_marks is not None:
        max_marks = r2(Decimal(str(max_marks)))
        if not Decimal(1) <= max_marks <= MAX_TOTAL:
            raise ApiError(f"The total is a number from 1 to {MAX_TOTAL}.", 422)
        lines = [dict(line) for line in lines] if lines else [{"title": "Marks", "max_marks": max_marks}]
        if len(lines) > 20:
            raise ApiError("Use at most 20 criteria.", 422)
        for line in lines:
            line["title"] = str(line.get("title") or "").strip()
            line["max_marks"] = r2(Decimal(str(line["max_marks"])))
            if not line["title"] or line["max_marks"] <= 0:
                raise ApiError("Each criterion needs a title and marks above 0.", 422)
        if sum(line["max_marks"] for line in lines) != max_marks:
            raise ApiError(
                f"The criteria add up to {r2(sum(line['max_marks'] for line in lines))}, not the total {r2(max_marks)}.",
                422,
                code="criteria_sum",
            )
    before = {"max_marks": event.max_marks, "criteria": [(c.title, c.max_marks) for c in criteria(db, event.id)]}
    db.execute(delete(EventCriterion).where(EventCriterion.event_id == event.id))
    event.max_marks = max_marks
    if max_marks is not None:
        db.add_all(
            EventCriterion(id=uuid7(), event_id=event.id, title=line["title"], max_marks=line["max_marks"], sort=i)
            for i, line in enumerate(lines or [])
        )
    db.flush()
    after = {"max_marks": event.max_marks, "criteria": [(c.title, c.max_marks) for c in criteria(db, event.id)]}
    if before != after:
        audit.record(
            db,
            principal.audit_actor(grant),
            "event.rubric",
            "event",
            event.id,
            before=before,
            after=after,
            reason=reason,
            department_id=event.department_id,
        )


def change_rubric(
    db: Session, principal: Principal, event_id: uuid.UUID, max_marks: Decimal | None, lines: list[dict[str, Any]] | None
) -> Event:
    event = _managed(db, principal, event_id, "events.manage", lock=True)
    grant = permissions.require(principal, "events.manage", _target(event))
    if event.status == "cancelled":
        raise ApiError("This event was cancelled.", 409)
    set_rubric(db, principal, event, max_marks, lines, grant)
    db.commit()
    return event


def _managed(db: Session, principal: Principal, event_id: uuid.UUID, action: str, lock: bool = False) -> Event:
    event = db.get(Event, event_id, with_for_update=lock)
    if event is None or not events._visible(db, principal, event):
        raise ApiError("This event was not found.", 404)
    permissions.require(principal, action, _target(event, own=is_assessor(db, event.id, principal.person_id)), entity=str(event.id))
    return event


def add_assessor(db: Session, principal: Principal, event_id: uuid.UUID, person_id: uuid.UUID) -> Event:
    event = _managed(db, principal, event_id, "events.manage", lock=True)
    grant = permissions.require(principal, "events.manage", _target(event))
    if event.status == "cancelled":
        raise ApiError("This event was cancelled.", 409)
    person = db.get(Person, person_id)
    if person is None or person.kind == "student" or not person.active:
        raise ApiError("Choose an active staff member.", 422)
    if is_assessor(db, event.id, person.id):
        raise ApiError(f"{person.name} already takes this event.", 409)
    db.add(EventAssessor(event_id=event.id, person_id=person.id, added_by=principal.person_id))
    db.flush()
    if event.status == "published":
        notifications.notify(
            db,
            [person.id],
            kind="event.assessor",
            key=f"event.assessor:{event.id}",
            title=f"You take: {event.title}",
            body=f"{events.when_text(event.starts_at, event.ends_at)}. Mark attendance"
            + (" and marks" if event.max_marks else "")
            + " on the event page.",
            staff_link=f"/staff/event/?id={event.id}",
            skip=principal.person_id,
        )
    audit.record(
        db,
        principal.audit_actor(grant),
        "event.assessor.add",
        "event",
        event.id,
        after={"assessor": person.name},
        department_id=event.department_id,
    )
    db.commit()
    return event


def remove_assessor(db: Session, principal: Principal, event_id: uuid.UUID, person_id: uuid.UUID, reason: str) -> Event:
    event = _managed(db, principal, event_id, "events.manage", lock=True)
    grant = permissions.require(principal, "events.manage", _target(event))
    row = db.get(EventAssessor, (event.id, person_id))
    if row is None:
        raise ApiError("They don't take this event.", 404)
    name = db.scalar(select(Person.name).where(Person.id == person_id))
    if db.scalar(select(func.count()).select_from(EventMark).where(EventMark.event_id == event.id, EventMark.assessor_id == person_id)):
        raise ApiError(
            f"{name} has given marks for this event. Marks are never removed, so they stay an assessor.", 409, code="marks_exist"
        )
    db.delete(row)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "event.assessor.remove",
        "event",
        event.id,
        before={"assessor": name},
        reason=reason,
        department_id=event.department_id,
    )
    db.commit()
    return event


def assessors(db: Session, event_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = db.execute(
        select(Person.id, Person.name, Department.code)
        .join(EventAssessor, EventAssessor.person_id == Person.id)
        .outerjoin(Department, Department.id == Person.department_id)
        .where(EventAssessor.event_id == event_id)
        .order_by(EventAssessor.added_at)
    ).all()
    return [{"id": r[0], "name": r[1], "department": r[2]} for r in rows]


# ---------- The roster and the results ----------


def _taking(event: Event) -> None:
    if event.status != "published":
        raise ApiError(
            "Attendance and marks are taken once the event is published." if event.status == "draft" else "This event was cancelled.", 409
        )
    if event.starts_at - OPENS_BEFORE > datetime.now(UTC):
        raise ApiError("Attendance and marks open an hour before the event starts.", 409, code="not_started")


def _students(db: Session, event: Event) -> dict[uuid.UUID, dict[str, Any]]:
    """Everyone the event concerns, with the team they are in for it (a team of the event's department, if any)."""
    ids = events.students(db, event)
    people = db.execute(
        select(Person.id, Person.name, Person.roll_no, Department.code, Section.name)
        .outerjoin(Department, Department.id == Person.department_id)
        .outerjoin(Section, Section.id == Person.section_id)
        .where(Person.id.in_(ids))
    ).all()
    teams = (
        select(TeamMember.person_id, Team.code)
        .join(Team, Team.id == TeamMember.team_id)
        .where(TeamMember.person_id.in_(ids), TeamMember.left_at.is_(None), Team.status.in_(LIVE))
    )
    if event.department_id is not None:
        teams = teams.where(Team.department_id == event.department_id)
    if event.programme is not None:
        teams = teams.where(Team.programme == event.programme)
    codes: dict[uuid.UUID, str] = {}
    for person_id, code in db.execute(teams):
        codes.setdefault(person_id, code)
    return {p[0]: {"id": p[0], "name": p[1], "roll_no": p[2], "department": p[3], "section": p[4], "team": codes.get(p[0])} for p in people}


def results(db: Session, event: Event) -> dict[uuid.UUID, dict[str, Any]]:
    """Per student: attendance, each criterion's marks (current assessors only), score and total; nothing filled in."""
    lines = criteria(db, event.id)
    current = [a["id"] for a in assessors(db, event.id)]
    attendance = {row.person_id: row for row in db.scalars(select(EventAttendance).where(EventAttendance.event_id == event.id))}
    marks: dict[tuple[uuid.UUID, uuid.UUID], dict[uuid.UUID, Decimal]] = {}
    for mark in db.scalars(select(EventMark).where(EventMark.event_id == event.id, EventMark.assessor_id.in_(current))):
        marks.setdefault((mark.student_id, mark.criterion_id), {})[mark.assessor_id] = mark.value
    out: dict[uuid.UUID, dict[str, Any]] = {}
    for student_id in _students(db, event):
        status = attendance[student_id].status if student_id in attendance else None
        scores = []
        for line in lines:
            given = marks.get((student_id, line.id), {})
            score = criterion_score(list(given.values()), len(current), line.max_marks) if given and status not in NO_MARKS else None
            scores.append({"criterion_id": line.id, "title": line.title, "max_marks": line.max_marks, "marks": given, "score": score})
        complete = bool(lines) and status not in NO_MARKS and all(s["score"] is not None for s in scores)
        out[student_id] = {
            "attendance": status,
            "criteria": scores,
            "total": r2(sum((s["score"] for s in scores), Decimal(0))) if complete else None,
            "state": "leave" if status == "leave" else "absent" if status == "absent" else "complete" if complete else "not_marked",
        }
    return out


def roster(db: Session, principal: Principal, event_id: uuid.UUID) -> dict[str, Any]:
    """The sheet for whoever takes or runs the event: students, attendance, and marks (an assessor's own; a manager's all,
    with scores and totals)."""
    event = events.get(db, principal, event_id)
    assessor = is_assessor(db, event.id, principal.person_id)
    see_all = permissions.can(principal, "events.marks_view", _target(event))
    if not assessor and not see_all and not permissions.can(principal, "events.attendance", _target(event)):
        permissions.require(principal, "events.attendance", _target(event), entity=str(event.id))
    people = _students(db, event)
    computed = results(db, event) if event.max_marks is not None else {}
    attendance = {row.person_id: row for row in db.scalars(select(EventAttendance).where(EventAttendance.event_id == event.id))}
    markers = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_({a.marked_by for a in attendance.values()}))).all())
    own_marks: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {}
    own_remarks: dict[uuid.UUID, str] = {}
    if assessor:
        own_marks = {
            (m.student_id, m.criterion_id): m.value
            for m in db.scalars(select(EventMark).where(EventMark.event_id == event.id, EventMark.assessor_id == principal.person_id))
        }
        own_remarks = dict(
            db.execute(
                select(EventRemark.student_id, EventRemark.text).where(
                    EventRemark.event_id == event.id, EventRemark.assessor_id == principal.person_id
                )
            ).all()
        )
    rows = []
    for person in sorted(people.values(), key=lambda p: (p["team"] or "~", p["name"])):
        row = attendance.get(person["id"])
        entry = {
            **person,
            "attendance": row.status if row else None,
            "attendance_by": markers.get(row.marked_by) if row else None,
            "attendance_at": row.marked_at if row else None,
        }
        if assessor:
            entry["my_marks"] = {str(line_id): value for (student, line_id), value in own_marks.items() if student == person["id"]}
            entry["my_remark"] = own_remarks.get(person["id"], "")
        if see_all and computed:
            result = computed[person["id"]]
            entry["state"] = result["state"]
            entry["total"] = result["total"]
            entry["scores"] = {str(s["criterion_id"]): s["score"] for s in result["criteria"]}
        rows.append(entry)
    counts = {"present": 0, "absent": 0, "leave": 0, "unmarked": 0}
    for entry in rows:
        counts[entry["attendance"] or "unmarked"] += 1
    return {
        "event_id": event.id,
        "can_take_attendance": assessor or permissions.can(principal, "events.attendance", _target(event)),
        "can_mark": assessor and event.max_marks is not None,
        "sees_all_marks": see_all,
        "criteria": [{"id": c.id, "title": c.title, "max_marks": c.max_marks} for c in criteria(db, event.id)],
        "assessors": assessors(db, event.id),
        "attendance": counts,
        "marked": sum(1 for r in computed.values() if r["state"] == "complete"),
        "students": rows,
    }


# ---------- Taking it ----------


def set_attendance(
    db: Session, principal: Principal, event_id: uuid.UUID, entries: list[dict[str, Any]], reason: str | None
) -> dict[str, int]:
    event = _managed(db, principal, event_id, "events.attendance", lock=True)
    grant = permissions.require(principal, "events.attendance", _target(event, own=is_assessor(db, event.id, principal.person_id)))
    _taking(event)
    if event.marks_released_at is not None and not reason:
        raise ApiError("The marks are released. Give a reason for changing attendance.", 422, code="reason_required")
    audience = events.students(db, event)
    wanted = {uuid.UUID(str(e["person_id"])): e["status"] for e in entries}
    if not wanted.keys() <= audience:
        raise ApiError("Someone listed is not on this event's roster.", 422)
    existing = {
        row.person_id: row
        for row in db.scalars(select(EventAttendance).where(EventAttendance.event_id == event.id, EventAttendance.person_id.in_(wanted)))
    }
    absent_with_marks = set(
        db.scalars(
            select(EventMark.student_id).where(
                EventMark.event_id == event.id, EventMark.student_id.in_([p for p, s in wanted.items() if s in NO_MARKS])
            )
        )
    )
    if absent_with_marks:
        names = db.scalars(select(Person.name).where(Person.id.in_(absent_with_marks)))
        raise ApiError(
            f"Already marked, so not absent or on leave: {', '.join(names)}. An absent student or one on leave has no marks.",
            409,
            code="has_marks",
        )
    changes: dict[str, list[Any]] = {}
    now = datetime.now(UTC)
    for person_id, status in wanted.items():
        before = existing[person_id].status if person_id in existing else None
        if before == status:
            continue
        db.execute(
            insert(EventAttendance)
            .values(event_id=event.id, person_id=person_id, status=status, marked_by=principal.person_id, marked_at=now)
            .on_conflict_do_update(
                index_elements=["event_id", "person_id"], set_={"status": status, "marked_by": principal.person_id, "marked_at": now}
            )
        )
        changes[str(person_id)] = [before, status]
    if changes:
        names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_(wanted))).all())
        audit.record(
            db,
            principal.audit_actor(grant),
            "event.attendance",
            "event",
            event.id,
            before={names[uuid.UUID(k)]: v[0] for k, v in changes.items()},
            after={names[uuid.UUID(k)]: v[1] for k, v in changes.items()},
            reason=reason,
            department_id=event.department_id,
        )
    db.commit()
    return {"changed": len(changes)}


def save_marks(
    db: Session,
    principal: Principal,
    event_id: uuid.UUID,
    student_id: uuid.UUID,
    values: dict[uuid.UUID, Decimal],
    remark: str | None,
    reason: str | None,
) -> dict[str, Any]:
    """An assessor's marks for one student (some or all criteria) and their remark."""
    event = _managed(db, principal, event_id, "events.mark", lock=True)
    grant = permissions.require(principal, "events.mark", _target(event, own=is_assessor(db, event.id, principal.person_id)))
    if event.max_marks is None:
        raise ApiError("This event is not marked: it has no total.", 409)
    _taking(event)
    if student_id not in events.students(db, event):
        raise ApiError("This student is not on this event's roster.", 422)
    status = db.scalar(select(EventAttendance.status).where(EventAttendance.event_id == event.id, EventAttendance.person_id == student_id))
    if status in NO_MARKS:
        raise ApiError(f"This student is marked {ATTENDANCE_WORDS[status]}, so has no marks. Mark them present first.", 409, code="absent")
    lines = {c.id: c for c in criteria(db, event.id)}
    existing = {
        m.criterion_id: m
        for m in db.scalars(
            select(EventMark).where(
                EventMark.event_id == event.id, EventMark.student_id == student_id, EventMark.assessor_id == principal.person_id
            )
        )
    }
    old_remark = db.get(EventRemark, (event.id, student_id, principal.person_id))
    changed = {cid: v for cid, v in values.items() if cid not in existing or existing[cid].value != v}
    remark_changed = remark is not None and remark != (old_remark.text if old_remark else "")
    if not changed and not remark_changed:
        return {"changed": 0}
    if event.marks_released_at is not None and not reason:
        raise ApiError("The marks are released to students. Give a reason for the change.", 422, code="reason_required")
    for criterion_id, value in changed.items():
        line = lines.get(criterion_id)
        if line is None:
            raise ApiError("A criterion is not this event's.", 422)
        if not Decimal(0) <= value <= line.max_marks:
            raise ApiError(f"{line.title}: give 0 to {r2(line.max_marks)}.", 422, code="out_of_range")
        if criterion_id in existing:
            existing[criterion_id].value = value
        else:
            db.add(
                EventMark(
                    id=uuid7(),
                    event_id=event.id,
                    criterion_id=criterion_id,
                    student_id=student_id,
                    assessor_id=principal.person_id,
                    value=value,
                )
            )
    if remark_changed:
        if old_remark is None:
            db.add(EventRemark(event_id=event.id, student_id=student_id, assessor_id=principal.person_id, text=remark))
        else:
            old_remark.text = remark
    db.flush()
    # Marking someone means they were there.
    if status is None:
        db.add(EventAttendance(event_id=event.id, person_id=student_id, status="present", marked_by=principal.person_id))
        db.flush()
    student = db.scalar(select(Person.name).where(Person.id == student_id))
    audit.record(
        db,
        principal.audit_actor(grant),
        "event.mark",
        "event",
        event.id,
        before={lines[c].title: existing[c].value for c in changed if c in existing}
        | ({"remark": old_remark.text} if remark_changed and old_remark else {}),
        after={"student": student} | {lines[c].title: v for c, v in changed.items()} | ({"remark": remark} if remark_changed else {}),
        reason=reason,
        department_id=event.department_id,
    )
    db.commit()
    return {"changed": len(changed) + int(remark_changed)}


def release(db: Session, principal: Principal, event_id: uuid.UUID) -> Event:
    event = _managed(db, principal, event_id, "events.release", lock=True)
    grant = permissions.require(principal, "events.release", _target(event))
    if event.max_marks is None:
        raise ApiError("This event is not marked: there is nothing to release.", 409)
    if event.status != "published":
        raise ApiError("Only a published event's marks are released.", 409)
    if event.marks_released_at is not None:
        raise ApiError("The marks are already released. Students see each later change.", 409)
    computed = results(db, event)
    if not any(r["state"] != "not_marked" for r in computed.values()):
        raise ApiError("No marks or attendance are in yet.", 409, code="nothing_to_release")
    event.marks_released_at, event.marks_released_by = datetime.now(UTC), principal.person_id
    db.flush()
    told = notifications.notify(
        db,
        computed.keys(),
        kind="event.marks",
        key=f"event.marks:{event.id}",
        title=f"Marks released: {event.title}",
        body="Open the event for your marks and the assessors' remarks.",
        student_link=f"/schedule/?event={event.id}",
        skip=principal.person_id,
    )
    states = {state: sum(1 for r in computed.values() if r["state"] == state) for state in ("complete", "absent", "leave", "not_marked")}
    audit.record(
        db,
        principal.audit_actor(grant),
        "event.release",
        "event",
        event.id,
        after=states | {"notified": told},
        department_id=event.department_id,
    )
    db.commit()
    return event


# ---------- What a student sees ----------


def my_result(db: Session, event: Event, student_id: uuid.UUID) -> dict[str, Any] | None:
    """A student's own marks and remarks, only once released. The assessors' names are not shown, only "Assessor 1"."""
    if event.max_marks is None or event.marks_released_at is None:
        return None
    result = results(db, event).get(student_id)
    if result is None:
        return None
    order = {a["id"]: f"Assessor {i}" for i, a in enumerate(assessors(db, event.id), start=1)}
    remarks = db.execute(
        select(EventRemark.assessor_id, EventRemark.text).where(
            EventRemark.event_id == event.id, EventRemark.student_id == student_id, EventRemark.text != ""
        )
    ).all()
    return {
        "state": result["state"],
        "total": result["total"],
        "max_marks": event.max_marks,
        "criteria": [{"title": s["title"], "max_marks": s["max_marks"], "score": s["score"]} for s in result["criteria"]],
        "remarks": [{"by": order.get(assessor, "Assessor"), "text": text} for assessor, text in remarks if assessor in order],
        "released_at": event.marks_released_at,
    }


def my_attendance(db: Session, event_id: uuid.UUID, student_id: uuid.UUID) -> str | None:
    return db.scalar(select(EventAttendance.status).where(EventAttendance.event_id == event_id, EventAttendance.person_id == student_id))


def my_released(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """Every released event result of the student, latest first (for the Results page)."""
    if principal.kind != "student":
        return []
    found = []
    for event in db.scalars(
        select(Event).where(Event.marks_released_at.is_not(None), Event.status == "published").order_by(Event.starts_at.desc())
    ):
        if not events.concerns(db, event, principal.person_id):
            continue
        result = my_result(db, event, principal.person_id)
        if result:
            found.append({"event_id": event.id, "title": event.title, "kind": event.kind, "starts_at": event.starts_at} | result)
    return found


# ---------- What a super admin (or a department) sees ----------


def overview(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """Every event in the reader's management scope (a super admin's: all) with attendance and marking progress."""
    permissions.require_any(principal, "events.manage")
    scope = permissions.scope_filter(principal, "events.manage", department=Event.department_id, programme=Event.programme)
    since = datetime.now(UTC) - timedelta(days=120)
    rows = list(db.scalars(select(Event).where(scope, Event.starts_at >= since).order_by(Event.starts_at.desc()).limit(300)))
    labels = events._labels(db, rows)
    out = []
    for event in rows:
        audience = events.students(db, event)
        seen = dict(
            db.execute(
                select(EventAttendance.status, func.count()).where(EventAttendance.event_id == event.id).group_by(EventAttendance.status)
            ).all()
        )
        present, absent, leave = seen.get("present", 0), seen.get("absent", 0), seen.get("leave", 0)
        complete = None
        if event.max_marks is not None and event.status == "published":
            complete = sum(1 for r in results(db, event).values() if r["state"] == "complete")
        out.append(
            {
                "id": event.id,
                "title": event.title,
                "kind": event.kind,
                "department": labels["department"].get(event.department_id),
                "starts_at": event.starts_at,
                "status": event.status,
                "students": len(audience),
                "present": present,
                "absent": absent,
                "leave": leave,
                "assessors": db.scalar(select(func.count()).select_from(EventAssessor).where(EventAssessor.event_id == event.id)),
                "max_marks": event.max_marks,
                "marked": complete,
                "released": event.marks_released_at is not None,
            }
        )
    return out

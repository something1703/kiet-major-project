"""Department events and the schedule (docs/plan/06-events-and-schedule.md).

An event belongs to a department (or the University) and concerns an audience: the department's students, narrowed by
batch and programme, plus the members of the department's live teams from other departments (a team belongs to its
leader's department, C25). A presentation linked to a phase concerns exactly that phase's teams. Publishing tells the
audience; a change of time or place, or a cancellation, tells them again with the reason; the worker reminds them the
day before (jobs/reminders.py).
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Select, and_, func, or_, select, union
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..models import (
    Batch,
    Department,
    Event,
    EventAssessor,
    Panel,
    PanelJudge,
    PanelSlot,
    Person,
    Phase,
    ProgrammeRun,
    Room,
    Submission,
    SubmissionSlot,
    Team,
    TeamMember,
    TeamMentor,
)
from ..permissions import Grant, Principal, Target
from . import audit, notifications

IST = ZoneInfo("Asia/Kolkata")
LIVE = ("forming", "active")
KIND_WORDS = {
    "presentation": "Presentation",
    "review": "Review",
    "submission": "Submission",
    "workshop": "Workshop",
    "orientation": "Orientation",
    "meeting": "Meeting",
    "other": "Event",
}
# Changes people are told about: when and where.
NOTIFIED_FIELDS = ("starts_at", "ends_at", "room_id", "venue", "link")
# Who an event concerns is fixed once it is published: cancel and create another to reach different people.
AUDIENCE_FIELDS = ("department_id", "programme", "batch_id", "phase_id")
EDITABLE = (
    "kind",
    "title",
    "description",
    "starts_at",
    "ends_at",
    "room_id",
    "venue",
    "link",
    "notify_staff",
    *AUDIENCE_FIELDS,
)
# An event without an end counts as this long for clashes.
DEFAULT_LENGTH = timedelta(hours=1)


def when_text(starts_at: datetime, ends_at: datetime | None = None) -> str:
    start = starts_at.astimezone(IST)
    text = f"{start:%a %-d %b, %-I:%M %p}"
    if ends_at is not None:
        end = ends_at.astimezone(IST)
        text += f" to {end:%-I:%M %p}" if end.date() == start.date() else f" to {end:%a %-d %b, %-I:%M %p}"
    return text


# ---------- The audience ----------


def _student_selects(event: Event, phase: Phase | None) -> list[Select]:
    """Selects of person ids the event concerns (students), to be combined with UNION."""
    members = (
        select(TeamMember.person_id.label("person_id"))
        .join(Team, Team.id == TeamMember.team_id)
        .join(ProgrammeRun, ProgrammeRun.id == Team.programme_run_id)
        .where(TeamMember.left_at.is_(None), Team.status.in_(LIVE))
    )
    if phase is not None:
        return [members.where(Team.programme_run_id == phase.programme_run_id)]
    direct = select(Person.id.label("person_id")).where(Person.kind == "student", Person.active)
    if event.department_id is not None:
        direct = direct.where(Person.department_id == event.department_id)
        members = members.where(Team.department_id == event.department_id)
    if event.batch_id is not None:
        direct = direct.where(Person.batch_id == event.batch_id)
        members = members.where(ProgrammeRun.batch_id == event.batch_id)
    if event.programme is not None:
        direct = direct.where(
            Person.batch_id.in_(
                select(ProgrammeRun.batch_id).where(ProgrammeRun.programme == event.programme, ProgrammeRun.status != "closed")
            )
        )
        members = members.where(Team.programme == event.programme)
    return [direct, members]


def _teams(db: Session, event: Event, phase: Phase | None) -> list[Team]:
    """The live teams the event concerns (for telling their mentors)."""
    query = select(Team).join(ProgrammeRun, ProgrammeRun.id == Team.programme_run_id).where(Team.status.in_(LIVE))
    if phase is not None:
        return list(db.scalars(query.where(Team.programme_run_id == phase.programme_run_id)))
    if event.department_id is not None:
        query = query.where(Team.department_id == event.department_id)
    if event.batch_id is not None:
        query = query.where(ProgrammeRun.batch_id == event.batch_id)
    if event.programme is not None:
        query = query.where(Team.programme == event.programme)
    return list(db.scalars(query))


def students(db: Session, event: Event) -> set[uuid.UUID]:
    phase = db.get(Phase, event.phase_id) if event.phase_id else None
    return set(db.scalars(union(*_student_selects(event, phase))))


def staff(db: Session, event: Event) -> set[uuid.UUID]:
    """With notify_staff: the mentors (or steering committee) of the teams concerned and the linked phase's judges."""
    phase = db.get(Phase, event.phase_id) if event.phase_id else None
    teams = _teams(db, event, phase)
    people = set(db.scalars(select(TeamMentor.person_id).where(TeamMentor.team_id.in_([t.id for t in teams]), TeamMentor.to_at.is_(None))))
    for committee_id in {t.committee_id for t in teams if t.committee_id}:
        people.update(notifications.holders(db, "committee_member", "committee", committee_id))
    if phase is not None:
        people.update(
            db.scalars(select(PanelJudge.person_id).join(Panel, Panel.id == PanelJudge.panel_id).where(Panel.phase_id == phase.id))
        )
    return people


def concerns(db: Session, event: Event, person_id: uuid.UUID) -> bool:
    phase = db.get(Phase, event.phase_id) if event.phase_id else None
    audience = union(*_student_selects(event, phase)).subquery()
    return bool(db.scalar(select(func.count()).select_from(audience).where(audience.c.person_id == person_id)))


def _student_candidates(db: Session, person: Person) -> Any:
    """A condition on Event that every event concerning the student meets (a superset, cheap to query); concerns()
    then decides each candidate exactly."""
    teams = db.execute(
        select(Team.department_id, Team.programme, Team.programme_run_id, ProgrammeRun.batch_id)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .join(ProgrammeRun, ProgrammeRun.id == Team.programme_run_id)
        .where(TeamMember.person_id == person.id, TeamMember.left_at.is_(None), Team.status.in_(LIVE))
    ).all()
    departments = {person.department_id} | {t.department_id for t in teams}
    batches = {person.batch_id} | {t.batch_id for t in teams}
    programmes = {t.programme for t in teams}
    if person.batch_id is not None:
        programmes |= set(
            db.scalars(select(ProgrammeRun.programme).where(ProgrammeRun.batch_id == person.batch_id, ProgrammeRun.status != "closed"))
        )
    runs = {t.programme_run_id for t in teams}
    return and_(
        Event.status != "draft",
        or_(Event.department_id.is_(None), Event.department_id.in_(departments - {None})),
        or_(Event.batch_id.is_(None), Event.batch_id.in_(batches - {None})),
        or_(Event.programme.is_(None), Event.programme.in_(programmes)),
        or_(Event.phase_id.is_(None), Event.phase_id.in_(select(Phase.id).where(Phase.programme_run_id.in_(runs)))),
    )


# ---------- Reading ----------


def _target(event: Event) -> Target:
    return Target(department_id=event.department_id, programme=event.programme)


def _may_manage(principal: Principal, event: Event) -> Grant | None:
    return permissions.granting(principal, "events.manage", _target(event))


def _get(db: Session, event_id: uuid.UUID, lock: bool = False) -> Event:
    event = db.get(Event, event_id, with_for_update=lock)
    if event is None:
        raise ApiError("This event was not found.", 404)
    return event


def _visible(db: Session, principal: Principal, event: Event) -> bool:
    if _may_manage(principal, event):
        return True
    if event.status == "draft":
        return False
    if principal.kind == "student":
        return concerns(db, event, principal.person_id)
    # Staff read any published event: they may be told about events of other departments (mentors, judges).
    return True


def get(db: Session, principal: Principal, event_id: uuid.UUID) -> Event:
    event = _get(db, event_id)
    if not _visible(db, principal, event):
        raise ApiError("This event was not found.", 404)
    return event


def _labels(db: Session, events: list[Event]) -> dict[str, dict[Any, str]]:
    departments = dict(db.execute(select(Department.id, Department.code).where(Department.id.in_({e.department_id for e in events}))).all())
    batches = dict(db.execute(select(Batch.id, Batch.name).where(Batch.id.in_({e.batch_id for e in events}))).all())
    phases = dict(db.execute(select(Phase.id, Phase.name).where(Phase.id.in_({e.phase_id for e in events}))).all())
    rooms = {r.id: f"{r.building} {r.name}" for r in db.scalars(select(Room).where(Room.id.in_({e.room_id for e in events})))}
    return {"department": departments, "batch": batches, "phase": phases, "room": rooms}


def out(db: Session, principal: Principal, event: Event, labels: dict[str, dict[Any, str]] | None = None) -> dict[str, Any]:
    labels = labels or _labels(db, [event])
    return {
        "id": event.id,
        "department_id": event.department_id,
        "department": labels["department"].get(event.department_id),
        "programme": event.programme,
        "batch_id": event.batch_id,
        "batch": labels["batch"].get(event.batch_id),
        "phase_id": event.phase_id,
        "phase": labels["phase"].get(event.phase_id),
        "kind": event.kind,
        "title": event.title,
        "description": event.description,
        "starts_at": event.starts_at,
        "ends_at": event.ends_at,
        "room_id": event.room_id,
        "room": labels["room"].get(event.room_id),
        "venue": event.venue,
        "link": event.link,
        "notify_staff": event.notify_staff,
        "status": event.status,
        "version": event.version,
        "published_at": event.published_at,
        "cancelled_at": event.cancelled_at,
        "cancel_reason": event.cancel_reason,
        "max_marks": event.max_marks,
        "marks_released_at": event.marks_released_at,
        "can_manage": _may_manage(principal, event) is not None,
    }


def detail(db: Session, principal: Principal, event_id: uuid.UUID) -> dict[str, Any]:
    event = get(db, principal, event_id)
    result = out(db, principal, event)
    from . import event_marks  # here: event_marks builds on this module

    result["my_slots"] = my_slots(db, principal.person_id, event.phase_id) if event.phase_id and event.status == "published" else []
    result["criteria"] = [{"id": c.id, "title": c.title, "max_marks": c.max_marks} for c in event_marks.criteria(db, event.id)]
    result["assessors"] = event_marks.assessors(db, event.id)
    result["is_assessor"] = any(a["id"] == principal.person_id for a in result["assessors"])
    if principal.kind == "student":
        result["my_attendance"] = event_marks.my_attendance(db, event.id, principal.person_id)
        result["my_result"] = event_marks.my_result(db, event, principal.person_id)
    if result["can_manage"]:
        result["audience"] = {"students": len(students(db, event)), "staff": len(staff(db, event)) if event.notify_staff else 0}
        result["clashes"] = clashes(db, event)
    return result


def listing(db: Session, principal: Principal, *, when: str = "upcoming", department_id: int | None = None) -> list[dict[str, Any]]:
    """Upcoming (not yet ended, soonest first) or past (latest first) events the reader may see."""
    now = datetime.now(UTC)
    query = select(Event)
    ended = func.coalesce(Event.ends_at, Event.starts_at + DEFAULT_LENGTH)
    query = (
        query.where(ended >= now).order_by(Event.starts_at)
        if when == "upcoming"
        else query.where(ended < now).order_by(Event.starts_at.desc())
    )
    if department_id is not None:
        query = query.where(Event.department_id == department_id)
    if principal.kind == "student":
        person = db.get(Person, principal.person_id)
        candidates = list(db.scalars(query.where(_student_candidates(db, person)).limit(300)))
        events = [e for e in candidates if concerns(db, e, person.id)][:100]
    else:
        managed = permissions.scope_filter(principal, "events.manage", department=Event.department_id, programme=Event.programme)
        departments = {principal.department_id} | {int(g.scope_id) for g in principal.grants if g.scope_type == "department" and g.scope_id}
        published = and_(Event.status != "draft", or_(Event.department_id.is_(None), Event.department_id.in_(departments - {None})))
        taking = and_(
            Event.status != "draft", Event.id.in_(select(EventAssessor.event_id).where(EventAssessor.person_id == principal.person_id))
        )
        events = list(db.scalars(query.where(or_(managed, published, taking)).limit(100)))
    labels = _labels(db, events)
    return [out(db, principal, e, labels) for e in events]


def options(db: Session, principal: Principal) -> dict[str, Any]:
    """What a manager may choose from: departments in their scope, their batches, phases and rooms."""
    permissions.require_any(principal, "events.manage")
    departments = [
        d
        for d in db.scalars(select(Department).where(Department.active).order_by(Department.code))
        if permissions.can(principal, "events.manage", Target(department_id=d.id))
    ]
    ids = [d.id for d in departments]
    batches = db.scalars(select(Batch).where(Batch.department_id.in_(ids)).order_by(Batch.admission_year.desc()))
    phases = db.execute(
        select(Phase, ProgrammeRun.programme, ProgrammeRun.name, Batch.department_id)
        .join(ProgrammeRun, ProgrammeRun.id == Phase.programme_run_id)
        .join(Batch, Batch.id == ProgrammeRun.batch_id)
        .where(Batch.department_id.in_(ids), ProgrammeRun.status != "closed")
        .order_by(ProgrammeRun.name, Phase.code)
    ).all()
    return {
        "university": permissions.can(principal, "events.manage", Target()),
        "departments": [{"id": d.id, "code": d.code, "name": d.name} for d in departments],
        "batches": [{"id": b.id, "name": b.name, "department_id": b.department_id} for b in batches],
        "phases": [
            {"id": p.id, "name": p.name, "run": run, "programme": programme, "department_id": department, "state": p.state}
            for p, programme, run, department in phases
        ],
        "rooms": [{"id": r.id, "label": f"{r.building} {r.name}"} for r in db.scalars(select(Room).order_by(Room.building, Room.name))],
    }


def clashes(db: Session, event: Event) -> list[str]:
    """Other live events and panels in the same room at an overlapping time. Shown, not refused."""
    if event.room_id is None or event.status == "cancelled":
        return []
    end = event.ends_at or event.starts_at + DEFAULT_LENGTH
    others = db.scalars(
        select(Event).where(
            Event.room_id == event.room_id,
            Event.id != event.id,
            Event.status != "cancelled",
            Event.starts_at < end,
            func.coalesce(Event.ends_at, Event.starts_at + DEFAULT_LENGTH) > event.starts_at,
        )
    )
    found = [f"{other.title} ({when_text(other.starts_at, other.ends_at)}) uses the same room." for other in others]
    panels = db.execute(
        select(Panel.name, Panel.starts_at, Phase.name)
        .join(Phase, Phase.id == Panel.phase_id)
        .where(Panel.room_id == event.room_id, Panel.starts_at >= event.starts_at, Panel.starts_at < end)
    ).all()
    found += [f"{name} of {phase} starts in this room at {when_text(starts)}." for name, starts, phase in panels]
    return found


def my_slots(db: Session, person_id: uuid.UUID, phase_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    """The person's presentation slots: their live teams on a panel (of one phase, or of any phase not yet published)."""
    query = (
        select(PanelSlot, Panel, Phase, Team.id, Team.code, Room)
        .join(Panel, Panel.id == PanelSlot.panel_id)
        .join(Phase, Phase.id == Panel.phase_id)
        .join(Team, Team.id == PanelSlot.team_id)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .outerjoin(Room, Room.id == Panel.room_id)
        .where(TeamMember.person_id == person_id, TeamMember.left_at.is_(None), Team.status.in_(LIVE))
    )
    query = query.where(Phase.id == phase_id) if phase_id else query.where(Phase.state.in_(("draft", "open")))
    return [
        {
            "phase_id": phase.id,
            "phase": phase.name,
            "team_id": team_id,
            "team": code,
            "panel": panel.name,
            "room": f"{room.building} {room.name}" if room else None,
            "starts_at": slot.starts_at or panel.starts_at,
        }
        for slot, panel, phase, team_id, code, room in db.execute(query.order_by(PanelSlot.starts_at, Panel.starts_at))
    ]


def agenda(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """A student's "To do": upcoming events, their presentation slots and the submissions still due, soonest first."""
    if principal.kind != "student":
        return []
    now = datetime.now(UTC)
    items: list[dict[str, Any]] = []
    for event in listing(db, principal, when="upcoming"):
        if event["starts_at"] > now + timedelta(days=60):
            continue
        place = event["room"] or event["venue"] or None
        items.append(
            {
                "kind": "event",
                "id": str(event["id"]),
                "title": event["title"],
                "label": KIND_WORDS[event["kind"]],
                "when": event["starts_at"],
                "ends_at": event["ends_at"],
                "where": place,
                "detail": "Cancelled" + (f": {event['cancel_reason']}" if event["cancel_reason"] else "")
                if event["status"] == "cancelled"
                else None,
                "cancelled": event["status"] == "cancelled",
                "link": f"/schedule/?event={event['id']}",
            }
        )
    for slot in my_slots(db, principal.person_id):
        if slot["starts_at"] is not None and slot["starts_at"] < now - DEFAULT_LENGTH:
            continue
        items.append(
            {
                "kind": "slot",
                "id": f"slot:{slot['phase_id']}:{slot['team_id']}",
                "title": f"Your presentation: {slot['phase']}",
                "label": "Presentation",
                "when": slot["starts_at"],
                "ends_at": None,
                "where": ", ".join(filter(None, [slot["panel"], slot["room"]])),
                "detail": f"Team {slot['team']}",
                "cancelled": False,
                "link": f"/team/?id={slot['team_id']}",
            }
        )
    due = db.execute(
        select(SubmissionSlot, Team.id, Team.code)
        .join(Phase, Phase.id == SubmissionSlot.phase_id)
        .join(Team, Team.programme_run_id == Phase.programme_run_id)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(
            TeamMember.person_id == principal.person_id,
            TeamMember.left_at.is_(None),
            Team.status.in_(LIVE),
            SubmissionSlot.due_at > now,
            SubmissionSlot.due_at <= now + timedelta(days=60),
            ~select(Submission.id).where(Submission.slot_id == SubmissionSlot.id, Submission.team_id == Team.id).exists(),
        )
    ).all()
    for slot, team_id, code in due:
        items.append(
            {
                "kind": "deadline",
                "id": f"due:{slot.id}:{team_id}",
                "title": f"Submit: {slot.title}",
                "label": "Deadline",
                "when": slot.due_at,
                "ends_at": None,
                "where": None,
                "detail": f"Team {code}",
                "cancelled": False,
                "link": f"/team/?id={team_id}#submissions",
            }
        )
    far = datetime.max.replace(tzinfo=UTC)
    return sorted(items, key=lambda item: item["when"] or far)


# ---------- Writing ----------


def _check(db: Session, values: dict[str, Any]) -> None:
    """Consistency of an event's fields (department, batch, phase and programme agree)."""
    department_id, batch_id, phase_id = values.get("department_id"), values.get("batch_id"), values.get("phase_id")
    if not values.get("title"):
        raise ApiError("Give the event a title.", 422)
    if values.get("ends_at") is not None and values["ends_at"] <= values["starts_at"]:
        raise ApiError("The end must be after the start.", 422)
    if values.get("link") and not str(values["link"]).startswith("https://"):
        raise ApiError("Online links start with https://.", 422)
    if department_id is not None and db.get(Department, department_id) is None:
        raise ApiError("This department was not found.", 404)
    if batch_id is not None:
        batch = db.get(Batch, batch_id)
        if batch is None or batch.department_id != department_id:
            raise ApiError("Choose a batch of the event's department.", 422)
    if values.get("room_id") is not None and db.get(Room, values["room_id"]) is None:
        raise ApiError("This room was not found.", 404)
    if phase_id is not None:
        run, batch = db.execute(
            select(ProgrammeRun, Batch)
            .join(Phase, Phase.programme_run_id == ProgrammeRun.id)
            .join(Batch, Batch.id == ProgrammeRun.batch_id)
            .where(Phase.id == phase_id)
        ).one_or_none() or (None, None)
        if run is None:
            raise ApiError("This phase was not found.", 404)
        if batch.department_id != department_id:
            raise ApiError("Choose a phase of the event's department.", 422)
        if values.get("programme") not in (None, run.programme) or values.get("batch_id") not in (None, batch.id):
            raise ApiError(f"The phase belongs to {run.name}: leave the programme and batch to it.", 422)
        values["programme"], values["batch_id"] = run.programme, batch.id


def create(db: Session, principal: Principal, data: dict[str, Any]) -> Event:
    values = {key: data.get(key) for key in EDITABLE if key in data}
    values.setdefault("kind", "other")
    for key, default in (("description", ""), ("venue", ""), ("notify_staff", False)):
        if values.get(key) is None:
            values[key] = default
    values["title"] = (values.get("title") or "").strip()
    values["starts_at"] = data["starts_at"]
    _check(db, values)
    grant = permissions.require(
        principal, "events.manage", Target(department_id=values.get("department_id"), programme=values.get("programme"))
    )
    event = Event(id=uuid7(), status="draft", created_by=principal.person_id, **{k: v for k, v in values.items() if v is not None})
    db.add(event)
    db.flush()
    audit.record(
        db, principal.audit_actor(grant), "event.create", "event", event.id, after=_snapshot(event), department_id=event.department_id
    )
    if data.get("max_marks") is not None:
        from . import event_marks

        event_marks.set_rubric(db, principal, event, data["max_marks"], data.get("criteria"), grant)
    db.commit()
    return event


def _snapshot(event: Event) -> dict[str, Any]:
    return {key: getattr(event, key) for key in (*EDITABLE, "status", "version")}


def _tell(db: Session, principal: Principal, event: Event, kind: str, key: str, title: str, body: str, personal: bool = False) -> int:
    """Notifies the event's students (and staff, if asked). With `personal`, a presentation's teams hear their own slot."""
    people = students(db, event)
    told = 0
    if personal and event.phase_id:
        slots = db.execute(
            select(PanelSlot.team_id, PanelSlot.starts_at, Panel.name, Panel.starts_at, Room)
            .join(Panel, Panel.id == PanelSlot.panel_id)
            .outerjoin(Room, Room.id == Panel.room_id)
            .where(Panel.phase_id == event.phase_id)
        ).all()
        for team_id, slot_start, panel, panel_start, room in slots:
            members = (
                set(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team_id, TeamMember.left_at.is_(None)))) & people
            )
            start = slot_start or panel_start
            where = ", ".join(filter(None, [panel, f"{room.building} {room.name}" if room else None]))
            told += notifications.notify(
                db,
                members,
                kind=kind,
                key=key,
                title=f"Your presentation: {event.title}",
                body=f"{when_text(start) if start else 'Time to be announced'}, {where}. {body}".strip(),
                student_link=f"/schedule/?event={event.id}",
                skip=principal.person_id,
            )
            people -= members
    told += notifications.notify(
        db, people, kind=kind, key=key, title=title, body=body, student_link=f"/schedule/?event={event.id}", skip=principal.person_id
    )
    if event.notify_staff:
        told += notifications.notify(
            db,
            staff(db, event),
            kind=kind,
            key=key,
            title=title,
            body=body,
            staff_link=f"/staff/event/?id={event.id}",
            skip=principal.person_id,
        )
    return told


def _place(db: Session, event: Event) -> str:
    room = db.get(Room, event.room_id) if event.room_id else None
    parts = [f"{room.building} {room.name}" if room else None, event.venue or None, event.link]
    return ", ".join(p for p in parts if p) or "place to be announced"


def update(db: Session, principal: Principal, event_id: uuid.UUID, changes: dict[str, Any], reason: str | None) -> Event:
    event = _get(db, event_id, lock=True)
    grant = _may_manage(principal, event)
    if grant is None:
        if not _visible(db, principal, event):
            raise ApiError("This event was not found.", 404)
        permissions.require(principal, "events.manage", _target(event), entity=str(event.id))
    if event.status == "cancelled":
        raise ApiError("This event was cancelled; create a new one instead.", 409)
    changes = {k: v for k, v in changes.items() if k in EDITABLE and getattr(event, k) != v}
    if not changes:
        return event
    published = event.status == "published"
    if published and any(k in AUDIENCE_FIELDS for k in changes):
        raise ApiError("Who an event is for can't change once it is published. Cancel it and create a new one.", 409)
    if published and not reason:
        raise ApiError("People were told about this event. Give a reason for the change; they will see it.", 422, code="reason_required")
    values = {**_snapshot(event), **changes}
    values["title"] = (values.get("title") or "").strip()
    _check(db, values)
    # Moving it to another department or programme needs the right there too.
    grant = permissions.require(principal, "events.manage", Target(department_id=values["department_id"], programme=values["programme"]))
    before = _snapshot(event)
    for key in EDITABLE:
        setattr(event, key, values[key])
    told = 0
    if published and any(k in NOTIFIED_FIELDS for k in changes):
        event.version += 1
        db.flush()
        told = _tell(
            db,
            principal,
            event,
            "event.changed",
            f"event.changed:{event.id}:{event.version}",
            f"Changed: {event.title}",
            f"Now {when_text(event.starts_at, event.ends_at)}, {_place(db, event)}. Why: {reason}",
        )
    db.flush()
    after = _snapshot(event) | ({"notified": told} if told else {})
    audit.record(
        db,
        principal.audit_actor(grant),
        "event.update",
        "event",
        event.id,
        before=before,
        after=after,
        reason=reason,
        department_id=event.department_id,
    )
    db.commit()
    return event


def publish(db: Session, principal: Principal, event_id: uuid.UUID) -> Event:
    event = _get(db, event_id, lock=True)
    grant = _may_manage(principal, event)
    if grant is None:
        if not _visible(db, principal, event):
            raise ApiError("This event was not found.", 404)
        permissions.require(principal, "events.manage", _target(event), entity=str(event.id))
    if event.status != "draft":
        raise ApiError(f"This event is already {event.status}.", 409)
    if event.starts_at <= datetime.now(UTC):
        raise ApiError("This event has already started. Change its time before publishing.", 409)
    event.status, event.published_at, event.published_by = "published", datetime.now(UTC), principal.person_id
    db.flush()
    body = f"{when_text(event.starts_at, event.ends_at)}, {_place(db, event)}." + (f" {event.description}" if event.description else "")
    told = _tell(
        db,
        principal,
        event,
        "event.published",
        f"event.published:{event.id}",
        f"{KIND_WORDS[event.kind]}: {event.title}",
        body[:600],
        personal=event.kind == "presentation",
    )
    audit.record(
        db,
        principal.audit_actor(grant),
        "event.publish",
        "event",
        event.id,
        before={"status": "draft"},
        after={"status": "published", "notified": told},
        department_id=event.department_id,
    )
    db.commit()
    return event


def cancel(db: Session, principal: Principal, event_id: uuid.UUID, reason: str) -> Event:
    event = _get(db, event_id, lock=True)
    grant = _may_manage(principal, event)
    if grant is None:
        if not _visible(db, principal, event):
            raise ApiError("This event was not found.", 404)
        permissions.require(principal, "events.manage", _target(event), entity=str(event.id))
    if event.status == "cancelled":
        raise ApiError("This event is already cancelled.", 409)
    before = event.status
    event.status, event.cancelled_at, event.cancel_reason = "cancelled", datetime.now(UTC), reason
    db.flush()
    told = 0
    if before == "published":
        told = _tell(
            db,
            principal,
            event,
            "event.cancelled",
            f"event.cancelled:{event.id}",
            f"Cancelled: {event.title}",
            f"It was planned for {when_text(event.starts_at, event.ends_at)}. Why: {reason}",
        )
    audit.record(
        db,
        principal.audit_actor(grant),
        "event.cancel",
        "event",
        event.id,
        before={"status": before},
        after={"status": "cancelled", "notified": told},
        reason=reason,
        department_id=event.department_id,
    )
    db.commit()
    return event


def remind(db: Session, today: date) -> int:
    """The day before (IST): everyone the event concerns hears it again. Called by the worker's morning job."""
    tomorrow = today + timedelta(days=1)
    start = datetime.combine(tomorrow, datetime.min.time(), IST)
    told = 0
    for event in db.scalars(
        select(Event).where(Event.status == "published", Event.starts_at >= start, Event.starts_at < start + timedelta(days=1))
    ):
        told += _tell(
            db,
            _system(),
            event,
            "event.reminder",
            f"event.reminder:{event.id}:{event.version}",
            f"Tomorrow: {event.title}",
            f"{when_text(event.starts_at, event.ends_at)}, {_place(db, event)}.",
            personal=event.kind == "presentation",
        )
    return told


def _system() -> Principal:
    """The worker acts as nobody: no one is skipped."""
    return Principal(person_id=uuid.UUID(int=0), name="KIET Projects", kind="system")

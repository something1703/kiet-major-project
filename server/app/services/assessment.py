"""Assessment set-up (Phase 4 steps 1-3): a phase's rubric from its template, its state, rooms, panels, judges and slots.

- A phase takes its components, criteria and bands from the active template of its code; the rubric may be edited until
  the first mark exists, then it is locked.
- States: draft → open → closed → published; a super admin may reopen with a reason. Opening needs a rubric; marks are
  entered only while open (the database enforces it too).
- Panels belong to a phase; each judge gets a judge role on the panel (that is what lets them mark its teams). Slots put
  teams in order; "auto-fill" spreads a run's teams across the panels evenly. Conflicts are reported, not hidden: a judge
  who supervises a team on their panel, a student presenting twice at the same time.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..db import violated_constraint
from ..errors import ApiError
from ..ids import uuid7
from ..models import (
    Band,
    Batch,
    Component,
    Criterion,
    Event,
    EventAssessor,
    Mark,
    Panel,
    PanelJudge,
    PanelSlot,
    Person,
    Phase,
    PhaseTemplate,
    ProgrammeRun,
    RoleAssignment,
    Room,
    Team,
    TeamMember,
    TeamMentor,
)
from ..permissions import Grant, Principal, Target
from . import audit, notifications

IST = ZoneInfo("Asia/Kolkata")
TRANSITIONS = {"open": ("draft", "closed"), "close": ("open",), "reopen": ("closed", "published")}


def phase_target(db: Session, phase: Phase) -> tuple[Target, int]:
    run = db.get(ProgrammeRun, phase.programme_run_id)
    department = db.scalar(select(Batch.department_id).where(Batch.id == run.batch_id))
    return Target(department_id=department, programme=run.programme), department


def _phase(db: Session, phase_id: uuid.UUID, lock: bool = False) -> Phase:
    phase = db.get(Phase, phase_id, with_for_update=lock)
    if phase is None:
        raise ApiError("This phase was not found.", 404)
    return phase


def has_marks(db: Session, phase_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(
            select(func.count())
            .select_from(Mark)
            .join(Criterion, Criterion.id == Mark.criterion_id)
            .join(Component, Component.id == Criterion.component_id)
            .where(Component.phase_id == phase_id)
        )
    )


# ---------- Rubric ----------


def rubric(db: Session, phase_id: uuid.UUID) -> list[dict[str, Any]]:
    components = list(db.scalars(select(Component).where(Component.phase_id == phase_id).order_by(Component.sort)))
    criteria = list(db.scalars(select(Criterion).where(Criterion.component_id.in_([c.id for c in components])).order_by(Criterion.sort)))
    bands = list(db.scalars(select(Band).where(Band.criterion_id.in_([c.id for c in criteria]))))
    order = {"excellent": 0, "good": 1, "average": 2, "poor": 3}
    return [
        {
            "id": component.id,
            "name": component.name,
            "assessor_kind": component.assessor_kind,
            "max_marks": component.max_marks,
            "criteria": [
                {
                    "id": criterion.id,
                    "title": criterion.title,
                    "max_marks": criterion.max_marks,
                    "advised_min": criterion.advised_min,
                    "advised_max": criterion.advised_max,
                    "bands": [
                        {"level": b.level, "min": b.min, "max": b.max}
                        for b in sorted((b for b in bands if b.criterion_id == criterion.id), key=lambda b: order[b.level])
                    ],
                }
                for criterion in criteria
                if criterion.component_id == component.id
            ],
        }
        for component in components
    ]


def apply_template(db: Session, principal: Principal, phase_id: uuid.UUID) -> Phase:
    """Copies the active template's rubric into the phase (replacing a rubric nobody has marked against yet)."""
    grant = permissions.require(principal, "settings.rubrics", entity=str(phase_id))
    phase = _phase(db, phase_id, lock=True)
    if has_marks(db, phase.id):
        raise ApiError("Marks exist for this phase, so its rubric is locked.", 409, code="locked")
    template = db.scalar(
        select(PhaseTemplate).where(PhaseTemplate.code == phase.code, PhaseTemplate.active).order_by(PhaseTemplate.version.desc())
    )
    if template is None:
        raise ApiError("No rubric template for this phase.", 409)
    old = list(db.scalars(select(Component.id).where(Component.phase_id == phase.id)))
    if old:
        criteria = list(db.scalars(select(Criterion.id).where(Criterion.component_id.in_(old))))
        db.execute(delete(Band).where(Band.criterion_id.in_(criteria)))
        db.execute(delete(Criterion).where(Criterion.id.in_(criteria)))
        db.execute(delete(Component).where(Component.id.in_(old)))
    for c_sort, part in enumerate(template.definition["components"]):
        total = sum(Decimal(str(c["max_marks"])) for c in part["criteria"])
        component = Component(
            id=uuid7(), phase_id=phase.id, name=part["name"], assessor_kind=part["assessor_kind"], max_marks=total, sort=c_sort
        )
        db.add(component)
        db.flush()
        for k_sort, item in enumerate(part["criteria"]):
            criterion = Criterion(
                id=uuid7(), component_id=component.id, title=item["title"], max_marks=Decimal(str(item["max_marks"])), sort=k_sort
            )
            db.add(criterion)
            db.flush()
            db.add_all(
                Band(id=uuid7(), criterion_id=criterion.id, level=b["level"], min=Decimal(b["min"]), max=Decimal(b["max"]))
                for b in item.get("bands", [])
            )
    db.flush()
    _, department = phase_target(db, phase)
    audit.record(
        db,
        principal.audit_actor(grant),
        "phase.rubric",
        "phase",
        phase.id,
        after={"template": f"{template.code} v{template.version}", "replaced": bool(old)},
        department_id=department,
    )
    db.commit()
    return phase


def change_criterion(
    db: Session, principal: Principal, criterion_id: uuid.UUID, title: str | None, max_marks: Decimal | None, reason: str
) -> Criterion:
    """Title or maximum of one criterion, before anyone has marked (C10 may change the splits)."""
    grant = permissions.require(principal, "settings.rubrics", entity=str(criterion_id))
    criterion = db.get(Criterion, criterion_id, with_for_update=True)
    if criterion is None:
        raise ApiError("This criterion was not found.", 404)
    component = db.get(Component, criterion.component_id, with_for_update=True)
    if has_marks(db, component.phase_id):
        raise ApiError("Marks exist for this phase, so its rubric is locked.", 409, code="locked")
    before = {"title": criterion.title, "max_marks": criterion.max_marks}
    if title:
        criterion.title = title
    if max_marks is not None:
        criterion.max_marks = max_marks
        db.flush()
        component.max_marks = db.scalar(select(func.sum(Criterion.max_marks)).where(Criterion.component_id == component.id))
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "phase.criterion",
        "criterion",
        criterion.id,
        before=before,
        after={"title": criterion.title, "max_marks": criterion.max_marks, "component_total": component.max_marks},
        reason=reason,
    )
    db.commit()
    return criterion


# ---------- State ----------


def transition(db: Session, principal: Principal, phase_id: uuid.UUID, action: str, reason: str | None) -> Phase:
    phase = _phase(db, phase_id, lock=True)
    target, department = phase_target(db, phase)
    if action == "reopen":
        grant = permissions.require(principal, "settings.rubrics", target, entity=str(phase.id))
        if not reason:
            raise ApiError("Give a reason for reopening: marks become editable again.", 422, code="reason_required")
    else:
        grant = permissions.require(principal, "phase.open_close", target, entity=str(phase.id))
    if phase.state not in TRANSITIONS[action]:
        raise ApiError(f"A {phase.state} phase cannot be {'opened' if action == 'open' else action + 'd'}.", 409)
    if action == "open" and not db.scalar(select(func.count()).select_from(Component).where(Component.phase_id == phase.id)):
        raise ApiError("Set up the phase's rubric before opening it.", 409, code="no_rubric")
    before = phase.state
    phase.state = {"open": "open", "close": "closed", "reopen": "open"}[action]
    now = datetime.now(UTC)
    if action == "open" and phase.opens_at is None:
        phase.opens_at = now
    if action == "close":
        phase.closes_at = now
    db.flush()
    if action == "open":
        judges = list(
            db.scalars(select(PanelJudge.person_id).join(Panel, Panel.id == PanelJudge.panel_id).where(Panel.phase_id == phase.id))
        )
        notifications.notify(
            db,
            judges,
            kind="phase.open",
            key=f"phase.open:{phase.id}:{now.isoformat()}",
            title=f"Marking is open: {phase.name}",
            body="Your panels and teams are on your judge home.",
            staff_link="/staff/judge/",
        )
    audit.record(
        db,
        principal.audit_actor(grant),
        f"phase.{action}",
        "phase",
        phase.id,
        before={"state": before},
        after={"state": phase.state},
        reason=reason,
        department_id=department,
    )
    db.commit()
    return phase


# ---------- Rooms ----------


def rooms(db: Session, principal: Principal) -> list[Room]:
    permissions.require_any(principal, "assessment.plan")
    return list(db.scalars(select(Room).order_by(Room.building, Room.name)))


def create_room(db: Session, principal: Principal, building: str, name: str, capacity: int | None, geofence_id: uuid.UUID | None) -> Room:
    permissions.require_any(principal, "assessment.plan")
    room = Room(id=uuid7(), building=building.strip(), name=name.strip(), capacity=capacity, geofence_id=geofence_id)
    db.add(room)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if violated_constraint(exc) == "uq_room_building_name":
            raise ApiError(f"{building} already has a room called {name}.", 409) from exc
        raise
    audit.record(
        db,
        principal.audit_actor(),
        "room.create",
        "room",
        room.id,
        after={"building": room.building, "name": room.name, "capacity": capacity},
    )
    db.commit()
    return room


# ---------- Panels, judges, slots ----------


def _plan_grant(db: Session, principal: Principal, phase: Phase) -> tuple[Grant, int]:
    target, department = phase_target(db, phase)
    return permissions.require(principal, "assessment.plan", target, entity=str(phase.id)), department


def create_panel(
    db: Session, principal: Principal, phase_id: uuid.UUID, name: str, room_id: uuid.UUID | None, starts_at: datetime | None
) -> Panel:
    phase = _phase(db, phase_id)
    grant, department = _plan_grant(db, principal, phase)
    if room_id is not None and db.get(Room, room_id) is None:
        raise ApiError("This room was not found.", 422)
    panel = Panel(id=uuid7(), phase_id=phase.id, name=name.strip(), room_id=room_id, starts_at=starts_at)
    db.add(panel)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "panel.create",
        "panel",
        panel.id,
        after={"name": panel.name, "phase": phase.code},
        department_id=department,
    )
    db.commit()
    return panel


def add_judge(db: Session, principal: Principal, panel_id: uuid.UUID, person_id: uuid.UUID, is_chair: bool) -> Panel:
    panel = db.get(Panel, panel_id)
    if panel is None:
        raise ApiError("This panel was not found.", 404)
    phase = _phase(db, panel.phase_id)
    grant, department = _plan_grant(db, principal, phase)
    person = db.get(Person, person_id)
    if person is None or person.kind == "student" or not person.active:
        raise ApiError("Judges are active KIET faculty or invited external examiners.", 422)
    if db.get(PanelJudge, (panel.id, person.id)) is not None:
        raise ApiError(f"{person.name} is already on this panel.", 409)
    role = RoleAssignment(
        id=uuid7(), person_id=person.id, role="judge", scope_type="panel", scope_id=str(panel.id), granted_by=principal.person_id
    )
    db.add(role)
    db.flush()
    db.add(PanelJudge(panel_id=panel.id, person_id=person.id, is_chair=is_chair, role_assignment_id=role.id))
    db.flush()
    notifications.notify(
        db,
        [person.id],
        kind="panel.judge",
        key=f"panel.judge:{panel.id}:{person.id}",
        title=f"You judge {panel.name} ({phase.name})",
        body="Your teams and their times are on your judge home.",
        staff_link="/staff/judge/",
    )
    audit.record(
        db,
        principal.audit_actor(grant),
        "panel.judge.add",
        "panel",
        panel.id,
        after={"judge": person.name, "chair": is_chair},
        department_id=department,
    )
    db.commit()
    return panel


def _when(at: datetime | None) -> str | None:
    return at.astimezone(IST).strftime("%d %b %Y %I:%M %p") if at else None


def set_marking_time(db: Session, principal: Principal, panel_id: uuid.UUID, closes_at: datetime | None, reason: str) -> Panel:
    """Until when the panel's judges may mark (None: while the phase is open). Judges with extra time keep it."""
    panel = db.get(Panel, panel_id, with_for_update=True)
    if panel is None:
        raise ApiError("This panel was not found.", 404)
    grant, department = _plan_grant(db, principal, _phase(db, panel.phase_id))
    if panel.marks_close_at == closes_at:
        raise ApiError("That is already the panel's marking time.", 422)
    before = panel.marks_close_at
    panel.marks_close_at = closes_at
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "panel.marking_time",
        "panel",
        panel.id,
        before={"marks_close_at": _when(before)},
        after={"panel": panel.name, "marks_close_at": _when(closes_at)},
        reason=reason,
        department_id=department,
    )
    db.commit()
    return panel


def set_judge_time(
    db: Session, principal: Principal, panel_id: uuid.UUID, person_id: uuid.UUID, until: datetime | None, reason: str
) -> Panel:
    """More marking time for one judge of the panel (None takes the extra time away). The judge is told."""
    panel = db.get(Panel, panel_id)
    judge = db.get(PanelJudge, (panel_id, person_id), with_for_update=True) if panel else None
    if judge is None:
        raise ApiError("This judge is not on the panel.", 404)
    phase = _phase(db, panel.phase_id)
    grant, department = _plan_grant(db, principal, phase)
    if judge.marks_until == until:
        raise ApiError("That is already this judge's marking time.", 422)
    before = judge.marks_until
    judge.marks_until = until
    db.flush()
    person = db.get(Person, person_id)
    if until is not None:
        notifications.notify(
            db,
            [person_id],
            kind="panel.marking_time",
            key=f"panel.marking_time:{panel.id}:{person_id}:{until.isoformat()}",
            title=f"You can mark {panel.name} until {until.astimezone(IST):%-I:%M %p on %-d %b}",
            body=f"{phase.name}: your teams are on your judge home.",
            staff_link="/staff/judge/",
        )
    audit.record(
        db,
        principal.audit_actor(grant),
        "panel.judge_time",
        "panel",
        panel.id,
        before={"marks_until": _when(before)},
        after={"panel": panel.name, "judge": person.name if person else str(person_id), "marks_until": _when(until)},
        reason=reason,
        department_id=department,
    )
    db.commit()
    return panel


def set_guidance(db: Session, principal: Principal, phase_id: uuid.UUID, note: str | None, ranges: list[dict[str, Any]]) -> None:
    """The department's instructions to everyone marking the phase, and an advised range per part (applied to each of
    its criteria, never above a criterion's maximum). Advice only: marks outside it are still accepted. Every judge of the
    phase's panels is told when it changes."""
    phase = _phase(db, phase_id, lock=True)
    target, department = phase_target(db, phase)
    grant = permissions.require(principal, "marking.guide", target, entity=str(phase.id))
    components = {c.id: c for c in db.scalars(select(Component).where(Component.phase_id == phase.id))}
    note = (note or "").strip() or None
    before: dict[str, Any] = {"note": phase.marking_note, "ranges": {}}
    after: dict[str, Any] = {"note": note, "ranges": {}}
    phase.marking_note = note
    for item in ranges:
        component = components.get(item["component_id"])
        if component is None:
            raise ApiError("That part is not in this phase's rubric.", 422)
        low, high = item.get("min"), item.get("max")
        if low is not None and high is not None and low > high:
            raise ApiError(f"{component.name}: the lowest advised mark is above the highest.", 422)
        for criterion in db.scalars(select(Criterion).where(Criterion.component_id == component.id)):
            if (low is not None and low > criterion.max_marks) or (high is not None and high > criterion.max_marks):
                raise ApiError(f"{criterion.title} is out of {criterion.max_marks:g}: advise marks within that.", 422)
            before["ranges"][criterion.title] = [criterion.advised_min, criterion.advised_max]
            criterion.advised_min, criterion.advised_max = low, high
            after["ranges"][criterion.title] = [low, high]
    if before == after:
        raise ApiError("Nothing has changed.", 422)
    db.flush()
    # Everyone who marks the phase: its panels' judges and the supervisors of its teams.
    judges = set(db.scalars(select(PanelJudge.person_id).join(Panel, Panel.id == PanelJudge.panel_id).where(Panel.phase_id == phase.id)))
    supervisors = set(
        db.scalars(
            select(TeamMentor.person_id)
            .join(Team, Team.id == TeamMentor.team_id)
            .where(Team.programme_run_id == phase.programme_run_id, Team.status.in_(("forming", "active")), TeamMentor.to_at.is_(None))
        )
    )
    if judges | supervisors:
        notifications.notify(
            db,
            sorted(judges | supervisors),
            kind="phase.marking_guidance",
            key=f"phase.marking_guidance:{phase.id}:{datetime.now(UTC).isoformat()}",
            title=f"Marking instructions for {phase.name}",
            body=(note or "The advised marks have changed.")[:300],
            staff_link="/staff/judge/",
        )
    audit.record(
        db,
        principal.audit_actor(grant),
        "phase.marking_guidance",
        "phase",
        phase.id,
        before=before,
        after=after,
        department_id=department,
    )
    db.commit()


def set_panel_note(db: Session, principal: Principal, panel_id: uuid.UUID, note: str | None) -> Panel:
    """Instructions for one panel's judges only (None or blank removes them). The panel's judges are told."""
    panel = db.get(Panel, panel_id, with_for_update=True)
    if panel is None:
        raise ApiError("This panel was not found.", 404)
    phase = _phase(db, panel.phase_id)
    target, department = phase_target(db, phase)
    grant = permissions.require(principal, "marking.guide", target, entity=str(panel.id))
    note = (note or "").strip() or None
    if note == panel.marking_note:
        raise ApiError("Nothing has changed.", 422)
    before = panel.marking_note
    panel.marking_note = note
    db.flush()
    judges = list(db.scalars(select(PanelJudge.person_id).where(PanelJudge.panel_id == panel.id)))
    if note and judges:
        notifications.notify(
            db,
            judges,
            kind="panel.marking_guidance",
            key=f"panel.marking_guidance:{panel.id}:{datetime.now(UTC).isoformat()}",
            title=f"Marking instructions for {panel.name}",
            body=note[:300],
            staff_link="/staff/judge/",
        )
    audit.record(
        db,
        principal.audit_actor(grant),
        "panel.marking_guidance",
        "panel",
        panel.id,
        before={"note": before},
        after={"panel": panel.name, "note": note},
        department_id=department,
    )
    db.commit()
    return panel


def remove_judge(db: Session, principal: Principal, panel_id: uuid.UUID, person_id: uuid.UUID, reason: str) -> Panel:
    panel = db.get(Panel, panel_id)
    judge = db.get(PanelJudge, (panel_id, person_id)) if panel else None
    if judge is None:
        raise ApiError("This judge is not on the panel.", 404)
    grant, department = _plan_grant(db, principal, _phase(db, panel.phase_id))
    if judge.role_assignment_id:
        role = db.get(RoleAssignment, judge.role_assignment_id, with_for_update=True)
        if role and role.revoked_at is None:
            role.revoked_at, role.revoke_reason = datetime.now(UTC), reason
    db.delete(judge)
    db.flush()
    name = db.scalar(select(Person.name).where(Person.id == person_id))
    audit.record(
        db,
        principal.audit_actor(grant),
        "panel.judge.remove",
        "panel",
        panel.id,
        before={"judge": name},
        reason=reason,
        department_id=department,
    )
    db.commit()
    return panel


def set_slots(db: Session, principal: Principal, panel_id: uuid.UUID, slots: list[dict[str, Any]]) -> Panel:
    """Replaces the panel's team order: [{team_id, starts_at?}] in order."""
    panel = db.get(Panel, panel_id, with_for_update=True)
    if panel is None:
        raise ApiError("This panel was not found.", 404)
    phase = _phase(db, panel.phase_id)
    grant, department = _plan_grant(db, principal, phase)
    team_ids = [uuid.UUID(str(slot["team_id"])) for slot in slots]
    if len(set(team_ids)) != len(team_ids):
        raise ApiError("A team is listed twice.", 422)
    found = {t.id: t for t in db.scalars(select(Team).where(Team.id.in_(team_ids)))}
    if any(found.get(t) is None or found[t].programme_run_id != phase.programme_run_id for t in team_ids):
        raise ApiError("Every team must belong to this phase's programme run.", 422)
    elsewhere = db.scalars(
        select(Team.code)
        .join(PanelSlot, PanelSlot.team_id == Team.id)
        .join(Panel, Panel.id == PanelSlot.panel_id)
        .where(Panel.phase_id == phase.id, Panel.id != panel.id, PanelSlot.team_id.in_(team_ids))
    ).all()
    if elsewhere:
        raise ApiError(f"Already on another panel of this phase: {', '.join(elsewhere)}.", 409)
    before = [str(t) for t in db.scalars(select(PanelSlot.team_id).where(PanelSlot.panel_id == panel.id).order_by(PanelSlot.sort))]
    db.execute(delete(PanelSlot).where(PanelSlot.panel_id == panel.id))
    db.flush()
    db.add_all(
        PanelSlot(id=uuid7(), panel_id=panel.id, team_id=team_id, starts_at=slot.get("starts_at"), sort=index)
        for index, (team_id, slot) in enumerate(zip(team_ids, slots, strict=True))
    )
    db.flush()
    for team_id, slot in zip(team_ids, slots, strict=True):
        members = list(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team_id, TeamMember.left_at.is_(None))))
        when = slot.get("starts_at")
        notifications.notify(
            db,
            members,
            kind="panel.slot",
            key=f"panel.slot:{panel.id}:{team_id}:{when}",
            title=f"Your {phase.name}: {panel.name}"
            + (f", {when.astimezone(IST):%a %-d %b, %-I:%M %p}" if isinstance(when, datetime) else ""),
            body="Bring the team; every member presents.",
            student_link=f"/team/?id={team_id}",
        )
    audit.record(
        db,
        principal.audit_actor(grant),
        "panel.slots",
        "panel",
        panel.id,
        before={"teams": before},
        after={"teams": [found[t].code for t in team_ids]},
        department_id=department,
    )
    db.commit()
    return panel


def auto_fill(db: Session, principal: Principal, phase_id: uuid.UUID) -> dict[str, list[str]]:
    """Spreads the run's live teams not yet on a panel across the phase's panels evenly (as at InnoTech26), keeping
    each panel's existing teams. Returns {panel name: [team codes added]}."""
    phase = _phase(db, phase_id)
    _plan_grant(db, principal, phase)
    panels = list(db.scalars(select(Panel).where(Panel.phase_id == phase.id).order_by(Panel.name)))
    if not panels:
        raise ApiError("Add panels first.", 409)
    placed = set(db.scalars(select(PanelSlot.team_id).join(Panel, Panel.id == PanelSlot.panel_id).where(Panel.phase_id == phase.id)))
    waiting = [
        t
        for t in db.scalars(
            select(Team).where(Team.programme_run_id == phase.programme_run_id, Team.status.in_(("forming", "active"))).order_by(Team.code)
        )
        if t.id not in placed
    ]
    counts = {p.id: db.scalar(select(func.count()).select_from(PanelSlot).where(PanelSlot.panel_id == p.id)) or 0 for p in panels}
    added: dict[uuid.UUID, list[Team]] = {p.id: [] for p in panels}
    for team in waiting:
        smallest = min(panels, key=lambda p: (counts[p.id], p.name))
        added[smallest.id].append(team)
        counts[smallest.id] += 1
    for panel in panels:
        if added[panel.id]:
            existing = [
                {"team_id": t} for t in db.scalars(select(PanelSlot.team_id).where(PanelSlot.panel_id == panel.id).order_by(PanelSlot.sort))
            ]
            set_slots(db, principal, panel.id, existing + [{"team_id": t.id} for t in added[panel.id]])
    return {p.name: [t.code for t in added[p.id]] for p in panels}


PANEL_LENGTH = timedelta(hours=1)
SLOT_GAP = timedelta(minutes=15)


def panel_window(panel: Panel, slot_starts: list[datetime]) -> tuple[datetime, datetime] | None:
    """When a panel sits: from its start (or first slot) to its last slot plus the usual gap between its slots; an hour
    when it has no timed slots. None without any time. An estimate for clash warnings only."""
    times = sorted(t for t in slot_starts if t is not None)
    start = min([t for t in (panel.starts_at, *times[:1]) if t is not None], default=None)
    if start is None:
        return None
    if not times:
        return start, start + PANEL_LENGTH
    gaps = sorted(b - a for a, b in pairwise(times) if b > a)
    gap = gaps[len(gaps) // 2] if gaps else SLOT_GAP
    return start, max(times[-1] + gap, start + gap)


def _windows(db: Session, panels: list[Panel]) -> dict[uuid.UUID, tuple[datetime, datetime]]:
    starts: dict[uuid.UUID, list[datetime]] = {}
    for panel_id, at in db.execute(select(PanelSlot.panel_id, PanelSlot.starts_at).where(PanelSlot.panel_id.in_([p.id for p in panels]))):
        starts.setdefault(panel_id, []).append(at)
    found = {}
    for panel in panels:
        window = panel_window(panel, starts.get(panel.id, []))
        if window:
            found[panel.id] = window
    return found


def clashes(db: Session, panels: list[Panel]) -> list[str]:
    """Rooms and judges booked twice at once: these panels against every other panel (any phase or department) and
    against live events in the same room or assessed by the same judge. Warnings: nothing is refused."""
    mine = _windows(db, panels)
    if not mine:
        return []
    low, high = min(w[0] for w in mine.values()) - timedelta(days=1), max(w[1] for w in mine.values()) + timedelta(days=1)
    nearby = list(db.scalars(select(Panel).where(Panel.starts_at.is_not(None), Panel.starts_at.between(low, high))))
    nearby += [
        p
        for p in db.scalars(select(Panel).where(Panel.id.in_(select(PanelSlot.panel_id).where(PanelSlot.starts_at.between(low, high)))))
        if p not in nearby
    ]
    nearby = list({p.id: p for p in [*nearby, *panels]}.values())
    windows = _windows(db, nearby)
    judges: dict[uuid.UUID, set[uuid.UUID]] = {}
    for panel_id, person_id in db.execute(select(PanelJudge.panel_id, PanelJudge.person_id).where(PanelJudge.panel_id.in_(windows))):
        judges.setdefault(panel_id, set()).add(person_id)
    names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_(set().union(*judges.values()) if judges else set()))).all())
    phases = dict(db.execute(select(Phase.id, Phase.name).where(Phase.id.in_({p.phase_id for p in nearby}))).all())
    rooms = {r.id: f"{r.building} {r.name}" for r in db.scalars(select(Room).where(Room.id.in_({p.room_id for p in nearby if p.room_id})))}
    by_id = {p.id: p for p in nearby}
    found: list[str] = []
    seen: set[tuple] = set()

    def when(at: datetime) -> str:
        return at.astimezone(IST).strftime("%d %b %H:%M")

    for panel in panels:
        if panel.id not in windows:
            continue
        start, end = windows[panel.id]
        for other_id, (other_start, other_end) in windows.items():
            if other_id == panel.id or not (start < other_end and other_start < end):
                continue
            other = by_id[other_id]
            pair = tuple(sorted((str(panel.id), str(other_id))))
            label = f"{other.name} of {phases.get(other.phase_id, 'another phase')} ({when(other_start)})"
            if panel.room_id and panel.room_id == other.room_id and (pair, "room") not in seen:
                seen.add((pair, "room"))
                found.append(f"{panel.name} and {label} use {rooms.get(panel.room_id, 'the same room')} at the same time.")
            for judge in sorted(judges.get(panel.id, set()) & judges.get(other_id, set()), key=lambda j: names.get(j, "")):
                if (pair, judge) not in seen:
                    seen.add((pair, judge))
                    found.append(f"{names.get(judge, 'A judge')} sits on {panel.name} and {label} at the same time.")
        live = select(Event).where(
            Event.status != "cancelled", Event.starts_at < end, func.coalesce(Event.ends_at, Event.starts_at + PANEL_LENGTH) > start
        )
        if panel.room_id:
            for event in db.scalars(live.where(Event.room_id == panel.room_id)):
                found.append(
                    f"{panel.name} and the event {event.title} ({when(event.starts_at)}) use {rooms.get(panel.room_id, 'the same room')}."
                )
        panel_judges = judges.get(panel.id, set())
        if panel_judges:
            for event, person_id in db.execute(
                live.add_columns(EventAssessor.person_id)
                .join(EventAssessor, EventAssessor.event_id == Event.id)
                .where(EventAssessor.person_id.in_(panel_judges))
            ):
                found.append(
                    f"{names.get(person_id, 'A judge')} sits on {panel.name} and assesses {event.title} ({when(event.starts_at)})."
                )
    return found


def plan(db: Session, principal: Principal, phase_id: uuid.UUID) -> dict[str, Any]:
    """The phase's panels with judges and slots, and the conflicts found."""
    phase = _phase(db, phase_id)
    target, _ = phase_target(db, phase)
    if not permissions.can(principal, "assessment.plan", target) and not permissions.can(principal, "marks.view_unpublished", target):
        permissions.require(principal, "assessment.plan", target, entity=str(phase.id))
    panels = list(db.scalars(select(Panel).where(Panel.phase_id == phase.id).order_by(Panel.name)))
    rooms_by_id = {r.id: r for r in db.scalars(select(Room).where(Room.id.in_({p.room_id for p in panels if p.room_id})))}
    judges = db.execute(
        select(PanelJudge.panel_id, Person.id, Person.name, PanelJudge.is_chair, PanelJudge.marks_until)
        .join(Person, Person.id == PanelJudge.person_id)
        .where(PanelJudge.panel_id.in_([p.id for p in panels]))
    ).all()
    slots = db.execute(
        select(PanelSlot.panel_id, Team.id, Team.code, Team.title, PanelSlot.starts_at)
        .join(Team, Team.id == PanelSlot.team_id)
        .where(PanelSlot.panel_id.in_([p.id for p in panels]))
        .order_by(PanelSlot.sort)
    ).all()
    supervises = set(
        db.execute(
            select(TeamMentor.person_id, TeamMentor.team_id).where(
                TeamMentor.team_id.in_([s[1] for s in slots]), TeamMentor.to_at.is_(None)
            )
        ).all()
    )
    conflicts = []
    for panel in panels:
        for _, judge_id, judge_name, *_ in (j for j in judges if j[0] == panel.id):
            for _, team_id, code, _, _ in (s for s in slots if s[0] == panel.id):
                if (judge_id, team_id) in supervises:
                    conflicts.append(f"{judge_name} mentors {code} on {panel.name}: their panel marks for it are left out.")
    return {
        "phase": {"id": phase.id, "code": phase.code, "name": phase.name, "state": phase.state, "marking_note": phase.marking_note},
        "rubric": rubric(db, phase.id),
        "locked": has_marks(db, phase.id),
        "can_guide": permissions.can(principal, "marking.guide", target),
        "panels": [
            {
                "id": p.id,
                "name": p.name,
                "room": f"{rooms_by_id[p.room_id].building} {rooms_by_id[p.room_id].name}" if p.room_id in rooms_by_id else None,
                "starts_at": p.starts_at,
                "marks_close_at": p.marks_close_at,
                "marking_note": p.marking_note,
                "judges": [{"id": j[1], "name": j[2], "is_chair": j[3], "marks_until": j[4]} for j in judges if j[0] == p.id],
                "slots": [{"team_id": s[1], "code": s[2], "title": s[3], "starts_at": s[4]} for s in slots if s[0] == p.id],
            }
            for p in panels
        ],
        "conflicts": conflicts,
        "clashes": clashes(db, panels),
    }

"""Marking (Phase 4 step 4). A judge marks the panel components of the teams on their panels, a supervisor (or a Mini
team's committee) the supervisor component, each student per criterion. Marks change only while the phase is open (the
database refuses otherwise); after "Submit team" every change needs a reason and is kept as a mark_revision. A super admin
may correct a mark in a closed phase, with a reason, through a session flag the database trigger checks.

Nothing is filled in: a mark is never assumed zero. A student absent or on leave at the review gets no marks from the
judges; their guide gives all of their marks (11 Dec 2026), and until then they show as absent and awaiting marks.
A judge who also guides the team marks it as a judge and, separately, as its guide (11 Dec 2026).
"""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import exists, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..models import (
    AssessorRemark,
    AssessorSheet,
    Attendance,
    Component,
    Criterion,
    Mark,
    MarkRevision,
    Panel,
    PanelJudge,
    PanelSlot,
    Person,
    Phase,
    RoleAssignment,
    Room,
    Team,
    TeamMember,
    TeamMentor,
)
from ..permissions import Grant, Principal, Target
from ..policy.marks import ATTENDANCE_WORDS, NO_MARKS
from . import assessment, audit, notifications, results

KIND_ACTION = {"panel": "marks.panel", "external": "marks.panel", "supervisor": "marks.supervisor"}


def marking_target(db: Session, phase: Phase, team: Team) -> Target:
    panels = frozenset(
        str(p)
        for p in db.scalars(
            select(PanelSlot.panel_id)
            .join(Panel, Panel.id == PanelSlot.panel_id)
            .where(Panel.phase_id == phase.id, PanelSlot.team_id == team.id)
        )
    )
    committees = frozenset({str(team.committee_id)}) if team.committee_id else frozenset()
    return Target(
        department_id=team.department_id,
        programme=team.programme,
        team_ids=frozenset({str(team.id)}),
        panel_ids=panels,
        committee_ids=committees,
    )


def _mentors(db: Session, team: Team, person_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(select(exists().where(TeamMentor.team_id == team.id, TeamMentor.person_id == person_id, TeamMentor.to_at.is_(None))))
    )


def is_guide(db: Session, principal: Principal, phase: Phase, team: Team) -> bool:
    """The team's guide: its current supervisor; for a team without one (a Mini team with a committee), whoever marks
    its supervisor part. The guide gives the marks of the team's students absent at a review."""
    supervisors = set(
        db.scalars(
            select(TeamMentor.person_id).where(TeamMentor.team_id == team.id, TeamMentor.kind == "supervisor", TeamMentor.to_at.is_(None))
        )
    )
    if supervisors:
        return principal.person_id in supervisors
    grant = permissions.granting(principal, "marks.supervisor", marking_target(db, phase, team))
    return grant is not None and grant.role != "super_admin"


def judges_team(db: Session, phase: Phase, team: Team, person_id: uuid.UUID) -> bool:
    """Whether the person sits on the panel that judges this team in this phase."""
    return person_id in results._required(db, phase, team)[1]


def mark_route(db: Session, principal: Principal, phase: Phase, team: Team, component: Component) -> tuple[Grant | None, bool]:
    """(the grant to mark this component of this team, or None; True when it covers only students absent at the review).
    A judge marks the panel part of present students; the supervisor part is the team's supervisor's; the guide marks
    every part for students who were absent. A judge who guides the team does both, kept apart by part and student.

    The team's own guide marks it as its guide and nothing else (12 Dec 2026): a guide who is also a super admin, or a
    judge on another panel, is never asked for the judges' part of their own team's students who presented, unless
    they sit on that team's panel. Their own part is given as its guide (the mentor grant where they hold one)."""
    if principal.person_id in results._guides(db, team) and not judges_team(db, phase, team, principal.person_id):
        if component.assessor_kind == "supervisor":
            target = marking_target(db, phase, team)
            mentor = next(
                (g for g in principal.grants if g.role in ("mentor", "committee_member") and permissions.covers(g, target)),
                None,
            )
            return (mentor or own_grant(db, principal, phase, team, component)), False
        absent_grant = permissions.granting(principal, "marks.absent", marking_target(db, phase, team))
        return (absent_grant, True) if absent_grant is not None else (None, False)
    grant = own_grant(db, principal, phase, team, component)
    if grant is not None:
        return grant, False
    if is_guide(db, principal, phase, team):
        absent_grant = permissions.granting(principal, "marks.absent", marking_target(db, phase, team))
        if absent_grant is not None:
            return absent_grant, True
    return None, False


def may_mark(db: Session, principal: Principal, phase: Phase, team: Team, component: Component) -> Grant | None:
    return mark_route(db, principal, phase, team, component)[0]


def own_grant(db: Session, principal: Principal, phase: Phase, team: Team, component: Component) -> Grant | None:
    """The grant to mark this component for students who were present, or None."""
    grant = permissions.granting(principal, KIND_ACTION[component.assessor_kind], marking_target(db, phase, team))
    if grant is None:
        return None
    if component.assessor_kind == "supervisor" and grant.role == "mentor":
        supervises = db.scalar(
            select(
                exists().where(
                    TeamMentor.team_id == team.id,
                    TeamMentor.person_id == principal.person_id,
                    TeamMentor.kind == "supervisor",
                    TeamMentor.to_at.is_(None),
                )
            )
        )
        if not supervises:
            return None
    return grant


def load(db: Session, phase_id: uuid.UUID, team_id: uuid.UUID) -> tuple[Phase, Team]:
    phase = db.get(Phase, phase_id)
    team = db.get(Team, team_id)
    if phase is None or team is None or team.programme_run_id != phase.programme_run_id:
        raise ApiError("This team is not assessed in this phase.", 404)
    return phase, team


def judge_deadline(db: Session, phase: Phase, team: Team, person_id: uuid.UUID) -> datetime | None:
    """When this judge's marking time for the team ends: the later of their panel's closing time and any extra time given
    to them (migration 0019). None: no limit beyond the phase being open."""
    row = db.execute(
        select(Panel.marks_close_at, PanelJudge.marks_until)
        .join(PanelJudge, PanelJudge.panel_id == Panel.id)
        .join(PanelSlot, PanelSlot.panel_id == Panel.id)
        .where(Panel.phase_id == phase.id, PanelSlot.team_id == team.id, PanelJudge.person_id == person_id)
    ).first()
    times = [t for t in (row or ()) if t is not None]
    return max(times) if times else None


def _within_time(db: Session, grant: Grant | None, phase: Phase, team: Team, person_id: uuid.UUID) -> None:
    """A judge changes nothing after their marking time; staff who correct marks are not judges and are not limited."""
    if grant is None or grant.role != "judge":
        return
    deadline = judge_deadline(db, phase, team, person_id)
    if deadline is not None and datetime.now(UTC) > deadline:
        raise ApiError(
            f"Your marking time for this panel ended at {deadline.astimezone(assessment.IST):%-I:%M %p on %-d %b}. "
            "Ask the project coordinator if you need more time.",
            409,
            code="marking_time_over",
        )


def _students(db: Session, team: Team) -> list[Person]:
    return list(
        db.scalars(
            select(Person)
            .join(TeamMember, TeamMember.person_id == Person.id)
            .where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))
            .order_by(Person.name)
        )
    )


# ---------- Judge home ----------


def my_panels(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """Panels the reader judges in open or closed phases, with their teams in slot order and how far marking is."""
    rows = db.execute(
        select(Panel, Phase, PanelJudge.marks_until)
        .join(PanelJudge, PanelJudge.panel_id == Panel.id)
        .join(Phase, Phase.id == Panel.phase_id)
        .where(PanelJudge.person_id == principal.person_id, Phase.state.in_(("open", "closed")))
        .order_by(Panel.starts_at.nulls_last(), Panel.name)
    ).all()
    out = []
    for panel, phase, extra in rows:
        slots = db.execute(
            select(Team, PanelSlot.starts_at)
            .join(PanelSlot, PanelSlot.team_id == Team.id)
            .where(PanelSlot.panel_id == panel.id)
            .order_by(PanelSlot.sort)
        ).all()
        submitted = set(
            db.scalars(
                select(AssessorSheet.team_id).where(
                    AssessorSheet.phase_id == phase.id,
                    AssessorSheet.assessor_id == principal.person_id,
                    AssessorSheet.submitted_at.is_not(None),
                )
            )
        )
        room = db.get(Room, panel.room_id) if panel.room_id else None
        out.append(
            {
                "panel_id": panel.id,
                "panel": panel.name,
                "room": f"{room.building} {room.name}" if room else None,
                "phase_id": phase.id,
                "phase": phase.name,
                "state": phase.state,
                "marking_note": phase.marking_note,
                "panel_note": panel.marking_note,
                # The judge's own marking deadline: the panel's closing time or their extra time, whichever is later.
                "marks_until": max((t for t in (panel.marks_close_at, extra) if t is not None), default=None),
                "teams": [
                    {
                        "team_id": team.id,
                        "code": team.code,
                        "title": team.title,
                        "starts_at": starts,
                        # A judge who guides the team and submitted only their guide marks still has the judge part to do.
                        "submitted": team.id in submitted
                        and (not _mentors(db, team, principal.person_id) or _has_panel_marks(db, phase, team, principal.person_id)),
                        # The judge also guides this team: they mark it twice, as a judge and as its guide.
                        "guides": _mentors(db, team, principal.person_id),
                        "conflict": False,
                    }
                    for team, starts in slots
                ],
            }
        )
    return out


def _has_panel_marks(db: Session, phase: Phase, team: Team, person_id: uuid.UUID) -> bool:
    panel = (
        select(Criterion.id)
        .join(Component, Component.id == Criterion.component_id)
        .where(Component.phase_id == phase.id, Component.assessor_kind != "supervisor")
    )
    return bool(db.scalar(select(exists().where(Mark.team_id == team.id, Mark.assessor_id == person_id, Mark.criterion_id.in_(panel)))))


def my_guide_teams(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """Teams the reader supervises in phases open for marking whose rubric has a supervisor part: the guide's way in to
    their marking (the Judging page and the marking banner). Only teams the supervisor-marks rule lets them mark."""
    rows = db.execute(
        select(Team, Phase)
        .join(TeamMentor, TeamMentor.team_id == Team.id)
        .join(Phase, Phase.programme_run_id == Team.programme_run_id)
        .where(
            TeamMentor.person_id == principal.person_id,
            TeamMentor.kind == "supervisor",
            TeamMentor.to_at.is_(None),
            Phase.state == "open",
            # A supervisor part to mark, or students absent at the review, whose marks the guide gives.
            exists().where(Component.phase_id == Phase.id, Component.assessor_kind == "supervisor")
            | exists().where(Attendance.phase_id == Phase.id, Attendance.team_id == Team.id, Attendance.status.in_(NO_MARKS)),
        )
        .order_by(Phase.code, Team.code)
    ).all()
    submitted = {
        (phase_id, team_id)
        for phase_id, team_id in db.execute(
            select(AssessorSheet.phase_id, AssessorSheet.team_id).where(
                AssessorSheet.assessor_id == principal.person_id, AssessorSheet.submitted_at.is_not(None)
            )
        )
    }
    out: list[dict[str, Any]] = []
    for team, phase in rows:
        target = marking_target(db, phase, team)
        if not any(permissions.granting(principal, action, target) for action in ("marks.supervisor", "marks.absent")):
            continue
        absent = (
            db.scalar(
                select(func.count())
                .select_from(Attendance)
                .where(Attendance.phase_id == phase.id, Attendance.team_id == team.id, Attendance.status.in_(NO_MARKS))
            )
            or 0
        )
        given_for = [] if (phase.id, team.id) in submitted else results.given_for_guide(db, phase, team)
        out.append(
            {
                "phase_id": phase.id,
                "phase": phase.name,
                "marking_note": phase.marking_note,
                "team_id": team.id,
                "code": team.code,
                "title": team.title,
                "submitted": (phase.id, team.id) in submitted,
                # 17 Dec 2026: who gave every mark of the guide's part in their place; the guide has nothing left to do.
                "given_for_you": given_for,
                # Students absent or on leave at the review: their guide gives their marks.
                "absent": absent,
            }
        )
    return out


# ---------- The team sheet ----------


def sheet(db: Session, principal: Principal, phase_id: uuid.UUID, team_id: uuid.UUID) -> dict[str, Any]:
    phase, team = load(db, phase_id, team_id)
    routes = {
        c.id: absent_only
        for c in db.scalars(select(Component).where(Component.phase_id == phase.id).order_by(Component.sort))
        for grant, absent_only in [mark_route(db, principal, phase, team, c)]
        if grant is not None
    }
    if not routes:
        raise ApiError("You don't mark this team in this phase.", 403, code="forbidden")
    guide = is_guide(db, principal, phase, team)
    # absent_only: the reader marks this part only for students absent at the review (as their guide).
    rubric = [{**c, "absent_only": routes[c["id"]]} for c in assessment.rubric(db, phase.id) if c["id"] in routes]
    students = _students(db, team)
    criteria = [k["id"] for c in rubric for k in c["criteria"]]
    marks = list(
        db.scalars(select(Mark).where(Mark.criterion_id.in_(criteria), Mark.team_id == team.id, Mark.assessor_id == principal.person_id))
    )
    attendance_of = {
        a.person_id: a.status for a in db.scalars(select(Attendance).where(Attendance.phase_id == phase.id, Attendance.team_id == team.id))
    }
    # Cells where every judge has marked: a super admin changes those marks on the team's marks page.
    filled_cells: list[dict[str, Any]] = []
    if permissions.can(principal, "marks.revise_other"):
        # A super admin sees on each cell the mark that counts, whoever gave it, and a save changes that one (12 Dec 2026).
        guides, admins, judges, required = _cell_context(db, phase, team)
        judges = judges - {principal.person_id}
        kind_of = {k["id"]: c["assessor_kind"] for c in rubric for k in c["criteria"]}
        everyone = [m for m in db.scalars(select(Mark).where(Mark.team_id == team.id, Mark.criterion_id.in_(criteria)))]
        names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_({m.assessor_id for m in everyone}))).tuples().all())
        own = {(m.criterion_id, m.student_id): m for m in marks}
        shown: dict[tuple[uuid.UUID, uuid.UUID], Mark] = {}
        for k in criteria:
            for student in students:
                away = attendance_of.get(student.id) in NO_MARKS
                others = [
                    m for m in everyone if m.criterion_id == k and m.student_id == student.id and m.assessor_id != principal.person_id
                ]
                filled = [] if away and guide else filling_marks(kind_of[k], away, others, guides, admins, judges, required)
                if len(filled) == 1:
                    shown[(k, student.id)] = filled[0]
                elif filled:
                    filled_cells.append(
                        {
                            "criterion_id": k,
                            "student_id": student.id,
                            "marks": [{"by": names.get(m.assessor_id, ""), "value": m.value} for m in filled],
                        }
                    )
                elif (k, student.id) in own:
                    shown[(k, student.id)] = own[(k, student.id)]
        marks = list(shown.values())
    remarks = list(
        db.scalars(
            select(AssessorRemark).where(
                AssessorRemark.team_id == team.id,
                AssessorRemark.assessor_id == principal.person_id,
                AssessorRemark.component_id.in_(list(routes)),
            )
        )
    )
    attendance = {
        a.person_id: a.status for a in db.scalars(select(Attendance).where(Attendance.phase_id == phase.id, Attendance.team_id == team.id))
    }
    own_sheet = db.get(AssessorSheet, (phase.id, team.id, principal.person_id))
    # The team's panel's own instructions, for its judges (supervisors see only the phase's instructions for everyone).
    panel_note = db.scalar(
        select(Panel.marking_note)
        .join(PanelSlot, PanelSlot.panel_id == Panel.id)
        .join(PanelJudge, PanelJudge.panel_id == Panel.id)
        .where(Panel.phase_id == phase.id, PanelSlot.team_id == team.id, PanelJudge.person_id == principal.person_id)
    )
    return {
        "phase": {"id": phase.id, "code": phase.code, "name": phase.name, "state": phase.state, "marking_note": phase.marking_note},
        "panel_note": panel_note,
        "team": {"id": team.id, "code": team.code, "title": team.title, "programme": team.programme},
        "components": rubric,
        "students": [{"id": s.id, "name": s.name, "roll_no": s.roll_no, "attendance": attendance.get(s.id, "unmarked")} for s in students],
        # The guide gives the marks of students absent at the review; nobody else marks them.
        "you_guide": guide,
        # On the panel that judges this team: a judge who also guides it gives both parts, apart.
        "you_judge": judges_team(db, phase, team, principal.person_id),
        # A super admin gives an absent student's marks too (12 Dec 2026), and corrects the guide's.
        "marks_absent": guide or permissions.can(principal, "marks.revise_other"),
        "filled": filled_cells,
        "marks": [
            {"id": m.id, "criterion_id": m.criterion_id, "student_id": m.student_id, "value": m.value, "version": m.version} for m in marks
        ],
        "remarks": [{"component_id": r.component_id, "student_id": r.student_id, "remark": r.remark} for r in remarks],
        "submitted_at": own_sheet.submitted_at if own_sheet else None,
        # 17 Dec 2026: the guide's part was given in full by a super admin in their place (their names); nothing left to do.
        "given_for_you": results.given_for_guide(db, phase, team) if guide and not (own_sheet and own_sheet.submitted_at) else [],
        "demo_shown": own_sheet.demo_shown if own_sheet else None,
        "can_attendance": permissions.can(principal, "attendance.mark", marking_target(db, phase, team)),
        "marks_until": judge_deadline(db, phase, team, principal.person_id),
    }


def filling_marks(
    kind: str, away: bool, others: list[Mark], guides: set[uuid.UUID], admins: set[uuid.UUID], judges: set[uuid.UUID], required: int
) -> list[Mark]:
    """Of the marks others gave on one cell, those that already fill it (the same order results use), so that a super admin
    changes one of them rather than adding a mark of their own that would not count (12 Dec 2026). Empty: the super admin's
    own mark counts there: for an absent student the guide gave none; on the guide's part nobody else gave one; on a judges'
    part not every judge has marked, and the super admin's mark stands in for those who have not."""
    if away:
        return ([m for m in others if not guides or m.assessor_id in guides] or [m for m in others if m.assessor_id in admins])[:1]
    if kind == "supervisor":
        return [m for m in others if m.assessor_id not in admins]
    if not judges:
        return []
    judged = [m for m in others if m.assessor_id in judges]
    return judged if len(judged) >= required else []


def _cell_context(db: Session, phase: Phase, team: Team) -> tuple[set[uuid.UUID], set[uuid.UUID], set[uuid.UUID], int]:
    """(the team's guides, the super admins, the panel judges whose marks count, panel marks required)."""
    required, judges = results._required(db, phase, team)
    return results._guides(db, team), results._admins(db), judges, required


def _override(db: Session, principal: Principal, phase: Phase, reason: str | None) -> None:
    """Marks move only while the phase is open; a super admin may correct a closed one, with a reason (the database
    trigger reads the flag, for this transaction only)."""
    if phase.state == "open":
        return
    if not permissions.can(principal, "marks.revise_other") or not reason:
        raise ApiError("Marking is not open for this phase.", 409, code="phase_not_open")
    db.execute(text("SELECT set_config('kpp.mark_override', :reason, true)"), {"reason": reason[:200]})


def put_mark(
    db: Session,
    principal: Principal,
    *,
    phase_id: uuid.UUID,
    team_id: uuid.UUID,
    criterion_id: uuid.UUID,
    student_id: uuid.UUID,
    value: Decimal | None,
    version: int | None,
    reason: str | None,
) -> dict[str, Any]:
    """Saves one cell. value None removes the mark (a student marked by mistake). `version` is the one the screen read:
    if someone (or another tab) changed it since, both values come back and nothing is saved."""
    phase, team = load(db, phase_id, team_id)
    criterion = db.get(Criterion, criterion_id)
    component = db.get(Component, criterion.component_id) if criterion else None
    if component is None or component.phase_id != phase.id:
        raise ApiError("This criterion is not in this phase.", 422)
    grant, absent_only = mark_route(db, principal, phase, team, component)
    if grant is None:
        raise ApiError("You don't mark this part for this team.", 403, code="forbidden")
    if student_id not in {s.id for s in _students(db, team)}:
        raise ApiError("This student is not in the team.", 422)
    status = db.scalar(select(Attendance.status).where(Attendance.phase_id == phase.id, Attendance.person_id == student_id))
    if status in NO_MARKS:
        # Absent or on leave: only their guide marks them (any part), and no judge's marking time applies.
        if value is not None and grant.role != "super_admin" and not is_guide(db, principal, phase, team):
            raise ApiError(
                f"This student is marked {ATTENDANCE_WORDS[status]}. Their guide gives their marks for this review.", 409, code="absent"
            )
    else:
        if absent_only:
            raise ApiError("You give marks here only for students absent at the review. The judges mark the others.", 403, code="forbidden")
        _within_time(db, grant, phase, team, principal.person_id)
    if value is not None and (value < 0 or value > criterion.max_marks):
        raise ApiError(f"Enter a mark from 0 to {criterion.max_marks}.", 422)
    away = status in NO_MARKS
    if value is not None and (grant.role == "super_admin" or away) and not (away and is_guide(db, principal, phase, team)):
        # A super admin saving over a mark that already counts changes that mark, with a reason, instead of adding a second one
        # (12 Dec 2026): the guide's for an absent student or on the guide's part, a judge's once every judge has marked.
        guides, admins, judges, required = _cell_context(db, phase, team)
        others = list(
            db.scalars(
                select(Mark).where(
                    Mark.team_id == team.id,
                    Mark.criterion_id == criterion.id,
                    Mark.student_id == student_id,
                    Mark.assessor_id != principal.person_id,
                )
            )
        )
        filled = filling_marks(component.assessor_kind, away, others, guides, admins, judges - {principal.person_id}, required)
        names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_([m.assessor_id for m in filled]))).tuples().all())
        if len(filled) > 1:
            given = ", ".join(f"{names.get(m.assessor_id, '')} {_show(m.value)}" for m in filled)
            raise ApiError(
                f"Every judge has marked this ({given}). Change a judge's mark from the team's marks page in Assessment.",
                409,
                code="judges_marked",
            )
        if filled:
            if not reason:
                who = names.get(filled[0].assessor_id) or "Someone"
                raise ApiError(f"{who} already gave this mark. Give a reason to change it.", 422, code="reason_required")
            changed = correct_mark(
                db,
                principal,
                phase_id=phase.id,
                team_id=team.id,
                criterion_id=criterion.id,
                student_id=student_id,
                assessor_id=filled[0].assessor_id,
                value=value,
                reason=reason,
            )
            return {"id": changed["id"], "value": changed["value"], "version": changed["version"]}
    _override(db, principal, phase, reason)
    submitted = db.scalar(
        select(AssessorSheet.submitted_at).where(
            AssessorSheet.phase_id == phase.id, AssessorSheet.team_id == team.id, AssessorSheet.assessor_id == principal.person_id
        )
    )
    if submitted and phase.state == "open" and not _covered_by_submission(db, principal, team, criterion, student_id, status, submitted):
        # Not a change to a submitted mark: the first mark in a part the reader had not marked at all when they submitted
        # (a judge who also guides the team, whose panel part is theirs since 11 Dec 2026), or for an absent student.
        submitted = None
    if (submitted or phase.state != "open") and not reason:
        raise ApiError("You submitted this team's sheet. Give a reason for the change.", 422, code="reason_required")
    mark = db.scalar(
        select(Mark)
        .where(Mark.criterion_id == criterion.id, Mark.student_id == student_id, Mark.assessor_id == principal.person_id)
        .with_for_update()
    )
    if mark is not None and version is not None and mark.version != version:
        raise ApiError(f"This mark was changed elsewhere to {mark.value}. Reload to see it.", 409, code="conflict")
    old = mark.value if mark else None
    if value is None:
        if mark is None:
            return {"id": None, "value": None, "version": 0}
        if submitted or phase.state != "open":
            revision = MarkRevision(
                id=uuid7(), mark_id=mark.id, old_value=old, new_value=None, reason=reason or "", changed_by=principal.person_id
            )
            db.add(revision)
            db.flush()
            _tell_guide_edit(db, principal, phase, team, criterion, student_id, old, None, reason or "", principal.person_id, revision.id)
        db.delete(mark)
        result = {"id": None, "value": None, "version": 0}
        mark_id = mark.id
    else:
        if mark is None:
            mark = Mark(
                id=uuid7(),
                criterion_id=criterion.id,
                team_id=team.id,
                student_id=student_id,
                assessor_id=principal.person_id,
                value=value,
                version=1,
            )
            db.add(mark)
        elif mark.value == value:
            return {"id": mark.id, "value": mark.value, "version": mark.version}
        else:
            mark.value, mark.version = value, mark.version + 1
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise ApiError("This mark was saved from another tab at the same moment. Reload to see it.", 409, code="conflict") from exc
        if submitted or phase.state != "open":
            revision = MarkRevision(
                id=uuid7(), mark_id=mark.id, old_value=old, new_value=value, reason=reason or "", changed_by=principal.person_id
            )
            db.add(revision)
            db.flush()
            _tell_guide_edit(db, principal, phase, team, criterion, student_id, old, value, reason or "", principal.person_id, revision.id)
        result = {"id": mark.id, "value": mark.value, "version": mark.version}
        mark_id = mark.id
    # Every save is in the log; after submitting, with the reason (CLAUDE.md: marks are real).
    audit.record(
        db,
        principal.audit_actor(grant),
        "marks.revise" if (submitted or phase.state != "open") else "marks.save",
        "mark",
        mark_id,
        before={"value": old},
        after={"value": value, "criterion": criterion.title, "student_id": student_id, "phase": phase.code},
        reason=reason,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return result


def _covered_by_submission(
    db: Session, principal: Principal, team: Team, criterion: Criterion, student_id: uuid.UUID, status: str | None, submitted: datetime
) -> bool:
    """Whether this cell was part of what the reader submitted: it holds their mark already, or the student was present
    and the reader had marked this part of the team before submitting."""
    own = (Mark.team_id == team.id) & (Mark.assessor_id == principal.person_id)
    if db.scalar(select(exists().where(own, Mark.criterion_id == criterion.id, Mark.student_id == student_id))):
        return True
    if status in NO_MARKS:
        return False
    part = select(Criterion.id).where(Criterion.component_id == criterion.component_id)
    return bool(db.scalar(select(exists().where(own, Mark.criterion_id.in_(part), Mark.created_at <= submitted))))


def put_attendance(db: Session, principal: Principal, phase_id: uuid.UUID, team_id: uuid.UUID, student_id: uuid.UUID, status: str) -> None:
    phase, team = load(db, phase_id, team_id)
    grant = permissions.require(principal, "attendance.mark", marking_target(db, phase, team), entity=str(team.id))
    if phase.state != "open":
        raise ApiError("Attendance is taken while the phase is open.", 409, code="phase_not_open")
    _within_time(db, grant, phase, team, principal.person_id)
    if student_id not in {s.id for s in _students(db, team)}:
        raise ApiError("This student is not in the team.", 422)
    row = db.get(Attendance, (phase.id, student_id), with_for_update=True)
    before = row.status if row else "unmarked"
    if row is None:
        row = Attendance(phase_id=phase.id, person_id=student_id, team_id=team.id)
        db.add(row)
    row.status, row.marked_by, row.marked_at = status, principal.person_id, datetime.now(UTC)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "attendance.mark",
        "team",
        team.id,
        before={"status": before},
        after={"student_id": student_id, "status": status},
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()


def put_remark(
    db: Session,
    principal: Principal,
    phase_id: uuid.UUID,
    team_id: uuid.UUID,
    component_id: uuid.UUID,
    student_id: uuid.UUID | None,
    remark: str,
) -> None:
    phase, team = load(db, phase_id, team_id)
    component = db.get(Component, component_id)
    if component is None or component.phase_id != phase.id:
        raise ApiError("This component is not in this phase.", 422)
    grant, absent_only = mark_route(db, principal, phase, team, component)
    if grant is None:
        raise ApiError("You don't mark this part for this team.", 403, code="forbidden")
    if absent_only:
        status = db.scalar(select(Attendance.status).where(Attendance.phase_id == phase.id, Attendance.person_id == student_id))
        if student_id is None or status not in NO_MARKS:
            raise ApiError("As the guide, you write remarks here only for students absent at the review.", 403, code="forbidden")
    else:
        _within_time(db, grant, phase, team, principal.person_id)
    row = db.scalar(
        select(AssessorRemark).where(
            AssessorRemark.component_id == component.id,
            AssessorRemark.team_id == team.id,
            AssessorRemark.assessor_id == principal.person_id,
            AssessorRemark.student_id.is_(None) if student_id is None else AssessorRemark.student_id == student_id,
        )
    )
    before = row.remark if row else None
    if row is None:
        row = AssessorRemark(
            id=uuid7(),
            phase_id=phase.id,
            component_id=component.id,
            team_id=team.id,
            student_id=student_id,
            assessor_id=principal.person_id,
            remark=remark,
        )
        db.add(row)
    else:
        row.remark = remark
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "marks.remark",
        "team",
        team.id,
        before={"remark": before},
        after={"remark": remark, "student_id": student_id},
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()


def submit_sheet(db: Session, principal: Principal, phase_id: uuid.UUID, team_id: uuid.UUID, demo_shown: bool | None) -> dict[str, Any]:
    """ "Submit team": every present student has a mark on each of the reader's criteria, each component has a team remark
    (Mini: a live demo, or a remark saying why not). Later changes need a reason."""
    data = sheet(db, principal, phase_id, team_id)
    phase, team = load(db, phase_id, team_id)
    present = [s for s in data["students"] if s["attendance"] not in NO_MARKS]
    given = {(m["criterion_id"], m["student_id"]) for m in data["marks"]}
    # The reader's own parts, for students who were present. Absent students' marks (the guide's) are not needed to submit.
    own = [c for c in data["components"] if not c.get("absent_only")]
    missing = [f"{s['name']}: {k['title']}" for c in own for k in c["criteria"] for s in present if (k["id"], s["id"]) not in given]
    if missing:
        raise ApiError("Marks still missing: " + "; ".join(missing[:5]) + ("…" if len(missing) > 5 else "") + ".", 422, code="incomplete")
    team_remarks = {r["component_id"] for r in data["remarks"] if r["student_id"] is None and r["remark"].strip()}
    # A team remark is about the students who presented: with the whole team absent, the guide submits without one.
    lacking = [c["name"] for c in own if c["id"] not in team_remarks] if present else []
    if lacking:
        raise ApiError(f"Write a remark for the team ({', '.join(lacking)}) before submitting.", 422, code="remark_required")
    if team.programme == "mini" and demo_shown is None:
        raise ApiError("Say whether the team showed a working demonstration.", 422, code="demo")
    row = db.get(AssessorSheet, (phase.id, team.id, principal.person_id), with_for_update=True)
    if row is None:
        row = AssessorSheet(phase_id=phase.id, team_id=team.id, assessor_id=principal.person_id)
        db.add(row)
    # Submitting again is fine: a judge who also guides the team submits once more after giving their judge marks.
    row.submitted_at, row.demo_shown = datetime.now(UTC), demo_shown
    db.flush()
    audit.record(
        db,
        principal.audit_actor(),
        "marks.submit",
        "team",
        team.id,
        after={
            "phase": phase.code,
            "students_marked": len(present),
            "absent": sum(1 for s in data["students"] if s["attendance"] == "absent"),
            "on_leave": sum(1 for s in data["students"] if s["attendance"] == "leave"),
            "demo_shown": demo_shown,
        },
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return sheet(db, principal, phase_id, team_id)


# ---------- Corrections by a super admin ----------


def _show(value: Decimal | None) -> str:
    """8.50 -> 8.5 and 10.00 -> 10 (Decimal.normalize alone would write 1E+1)."""
    if value is None:
        return "no mark"
    text_value = f"{value:f}"
    return text_value.rstrip("0").rstrip(".") if "." in text_value else text_value


def _coordinators(db: Session, team: Team) -> list[uuid.UUID]:
    """Who hears of a guide's change to a mark: the department's project coordinators for the programme, else its dean
    and department admin."""
    coordinators = list(
        db.scalars(
            select(RoleAssignment.person_id).where(
                RoleAssignment.role == "project_coordinator",
                RoleAssignment.scope_type == "department",
                RoleAssignment.scope_id == str(team.department_id),
                RoleAssignment.revoked_at.is_(None),
                or_(RoleAssignment.programme.is_(None), RoleAssignment.programme == team.programme),
            )
        )
    )
    if coordinators:
        return coordinators
    return notifications.holders(db, "dean", "department", team.department_id) + notifications.holders(
        db, "dept_admin", "department", team.department_id
    )


def _tell_guide_edit(
    db: Session,
    principal: Principal,
    phase: Phase,
    team: Team,
    criterion: Criterion,
    student_id: uuid.UUID,
    old: Decimal | None,
    new: Decimal | None,
    reason: str,
    assessor_id: uuid.UUID,
    revision_id: uuid.UUID,
) -> None:
    """12 Dec 2026: a team's guide changing a mark already given on that team (their own after submitting, or a judge's as a
    super admin) is emailed to the project coordinators, with the old and new mark and the reason. Marks saved while still
    scoring, before submitting, are not changes and send nothing."""
    if principal.person_id not in results._guides(db, team):
        return
    names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_({student_id, assessor_id}))).tuples().all())
    student = names.get(student_id, "a student")
    whose = "their own mark" if assessor_id == principal.person_id else f"the mark {names.get(assessor_id, 'a judge')} gave"
    notifications.notify(
        db,
        _coordinators(db, team),
        kind="marks.guide_edit",
        key=f"marks.guide_edit:{revision_id}",
        title=f"{principal.name} changed a mark for {team.code}, a team they guide",
        body=(
            f"{principal.name} is the guide of {team.code} and changed {whose}.\n\n"
            f"Review: {phase.name}\nStudent: {student}\nCriterion: {criterion.title}\n"
            f"Mark: {_show(old)} -> {_show(new)} (out of {_show(criterion.max_marks)})\nReason given: {reason}\n\n"
            "Open the team's marks in KIET Projects to see every judge's marks and the history of this one."
        ),
        staff_link=f"/staff/assessment/marks/?phase={phase.id}&team={team.id}",
        skip=principal.person_id,
    )


def _correction_grant(db: Session, principal: Principal, phase: Phase, team: Team) -> Grant:
    return permissions.require(principal, "marks.revise_other", marking_target(db, phase, team), entity=str(team.id))


def all_marks(db: Session, principal: Principal, phase_id: uuid.UUID, team_id: uuid.UUID) -> dict[str, Any]:
    """Every assessor's marks for the team, with who gave them and each earlier value: what a super admin needs to see
    before correcting one."""
    phase, team = load(db, phase_id, team_id)
    target = marking_target(db, phase, team)
    permissions.require(principal, "marks.view_each", target, entity=str(team.id))
    rubric = assessment.rubric(db, phase.id)
    criteria = {k["id"]: k for c in rubric for k in c["criteria"]}
    marks = list(db.scalars(select(Mark).where(Mark.team_id == team.id, Mark.criterion_id.in_(list(criteria)))))
    revisions = list(
        db.scalars(select(MarkRevision).where(MarkRevision.mark_id.in_([m.id for m in marks])).order_by(MarkRevision.changed_at))
    )
    remarks = list(
        db.scalars(
            select(AssessorRemark)
            .where(AssessorRemark.phase_id == phase.id, AssessorRemark.team_id == team.id)
            .order_by(AssessorRemark.updated_at)
        )
    )
    people = {m.assessor_id for m in marks} | {r.changed_by for r in revisions if r.changed_by} | {r.assessor_id for r in remarks}
    names = {p.id: p.name for p in db.scalars(select(Person).where(Person.id.in_(people)))}
    sheets = {
        s.assessor_id: s.submitted_at
        for s in db.scalars(select(AssessorSheet).where(AssessorSheet.phase_id == phase.id, AssessorSheet.team_id == team.id))
    }
    judges = set(
        db.scalars(
            select(PanelJudge.person_id)
            .join(PanelSlot, PanelSlot.panel_id == PanelJudge.panel_id)
            .join(Panel, Panel.id == PanelSlot.panel_id)
            .where(Panel.phase_id == phase.id, PanelSlot.team_id == team.id)
        )
    )
    guides = set(db.scalars(select(TeamMentor.person_id).where(TeamMentor.team_id == team.id, TeamMentor.to_at.is_(None))))
    attendance = {
        a.person_id: a.status for a in db.scalars(select(Attendance).where(Attendance.phase_id == phase.id, Attendance.team_id == team.id))
    }
    admins = frozenset(
        db.scalars(select(RoleAssignment.person_id).where(RoleAssignment.role == "super_admin", RoleAssignment.revoked_at.is_(None)))
    )
    supervisors = db.scalars(
        select(Person.name)
        .join(TeamMentor, TeamMentor.person_id == Person.id)
        .where(TeamMentor.team_id == team.id, TeamMentor.kind == "supervisor", TeamMentor.to_at.is_(None))
        .order_by(Person.name)
    ).all()
    assessor_ids = {m.assessor_id for m in marks}
    return {
        "phase": {"id": phase.id, "code": phase.code, "name": phase.name, "state": phase.state},
        "team": {"id": team.id, "code": team.code, "title": team.title},
        # Only a super admin corrects another assessor's mark; the others read.
        "can_correct": permissions.can(principal, "marks.revise_other", target),
        "components": rubric,
        "students": [
            {"id": s.id, "name": s.name, "roll_no": s.roll_no, "attendance": attendance.get(s.id, "unmarked")} for s in _students(db, team)
        ],
        # The team's guide (current supervisor), who gives the marks of students absent at the review.
        "guides": list(supervisors),
        # Each assessor's role for this team: a panel judge, its guide, or both (their two parts are shown apart).
        "assessors": [
            {"id": a, "name": names.get(a, ""), "submitted_at": sheets.get(a), "role": _role(a, judges, guides, admins)}
            for a in sorted(assessor_ids, key=lambda a: (_role(a, judges, guides, admins) in ("guide", "admin"), names.get(a, "")))
        ],
        # Every assessor's remarks (12 Dec 2026): on the whole team, or on one student.
        "remarks": [
            {
                "assessor_id": r.assessor_id,
                "by": names.get(r.assessor_id, ""),
                "role": _role(r.assessor_id, judges, guides, admins),
                "component_id": r.component_id,
                "student_id": r.student_id,
                "remark": r.remark,
                "at": r.updated_at,
            }
            for r in remarks
        ],
        "marks": [
            {
                "id": m.id,
                "criterion_id": m.criterion_id,
                "student_id": m.student_id,
                "assessor_id": m.assessor_id,
                "value": m.value,
                "version": m.version,
                "history": [
                    {"old": r.old_value, "new": r.new_value, "reason": r.reason, "by": names.get(r.changed_by, ""), "at": r.changed_at}
                    for r in revisions
                    if r.mark_id == m.id
                ],
            }
            for m in marks
        ],
    }


def _role(person_id: uuid.UUID, judges: set[uuid.UUID], guides: set[uuid.UUID], admins: frozenset[uuid.UUID] = frozenset()) -> str:
    if person_id in judges and person_id in guides:
        return "judge_and_guide"
    if person_id in judges:
        return "judge"
    if person_id in guides:
        return "guide"
    return "admin" if person_id in admins else "other"


def correct_mark(
    db: Session,
    principal: Principal,
    *,
    phase_id: uuid.UUID,
    team_id: uuid.UUID,
    criterion_id: uuid.UUID,
    student_id: uuid.UUID,
    assessor_id: uuid.UUID,
    value: Decimal,
    reason: str,
) -> dict[str, Any]:
    """A super admin changes a mark another assessor gave, at any time once marking has started, with a reason. After
    results are published the change is in live results at once; students see it when the phase is published again.
    Only marks that exist: nobody enters a mark on an assessor's behalf (CLAUDE.md: marks are real). The old value, the
    reason and who changed it are kept as a revision and in the activity log."""
    phase, team = load(db, phase_id, team_id)
    grant = _correction_grant(db, principal, phase, team)
    if phase.state == "draft":
        raise ApiError("Marking has not started for this phase.", 409, code="phase_not_open")
    mark = db.scalar(
        select(Mark)
        .where(Mark.criterion_id == criterion_id, Mark.student_id == student_id, Mark.assessor_id == assessor_id, Mark.team_id == team.id)
        .with_for_update()
    )
    if mark is None:
        raise ApiError("This assessor has no mark here to correct. Marks are entered only by the assessor.", 404)
    criterion = db.get(Criterion, criterion_id)
    if value < 0 or value > criterion.max_marks:
        raise ApiError(f"Enter a mark from 0 to {criterion.max_marks}.", 422)
    # A student absent or on leave at the review has marks from their guide only (11 Dec 2026), so a mark that exists
    # there is the guide's and is corrected like any other, including when the whole team was absent.
    if mark.value == value:
        raise ApiError("That is already the mark.", 422)
    if phase.state != "open":
        db.execute(text("SELECT set_config('kpp.mark_override', :reason, true)"), {"reason": reason[:200]})
    old = mark.value
    revision = MarkRevision(id=uuid7(), mark_id=mark.id, old_value=old, new_value=value, reason=reason, changed_by=principal.person_id)
    db.add(revision)
    mark.value, mark.version = value, mark.version + 1
    db.flush()
    _tell_guide_edit(db, principal, phase, team, criterion, student_id, old, value, reason, assessor_id, revision.id)
    # Published results are a frozen copy: say so, so the admin publishes again for students to see the change.
    result = {"id": mark.id, "value": mark.value, "version": mark.version, "publish_again": phase.state == "published"}
    assessor = db.get(Person, assessor_id)
    audit.record(
        db,
        principal.audit_actor(grant),
        "marks.correct",
        "mark",
        mark.id,
        before={"value": old},
        after={
            "value": value,
            "assessor": assessor.name if assessor else str(assessor_id),
            "criterion": criterion.title,
            "student_id": student_id,
            "phase": phase.code,
        },
        reason=reason,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return result

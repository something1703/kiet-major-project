"""Results (Phase 4 step 7): computed from stored marks with app/policy/marks.py, never typed in or stored by hand.

- Live results for staff who may see unpublished marks: per team, per student, each criterion with its assessors' marks,
  how many were required, and "awaiting marks" where any is missing.
- Marking progress per phase: which teams are complete, partial or not started, per assessor.
- Publish (super admin): a frozen snapshot per student (published_result), a new version on every republish; students are
  notified. Students only ever read published snapshots, never live marks.
Required assessors per criterion: panel components need every judge of the team's panel (a judge who also guides the
team counts as a judge, and marks its supervisor part separately, 11 Dec 2026); the supervisor component needs one mark.
A student absent or on leave needs one mark per criterion, from their guide (11 Dec 2026).
"""

import io
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import distinct, func, select, true, tuple_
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
    Panel,
    PanelJudge,
    PanelSlot,
    Person,
    Phase,
    PublishedResult,
    Rejection,
    RoleAssignment,
    Room,
    Team,
    TeamMember,
    TeamMentor,
)
from ..permissions import Principal
from ..policy import marks as policy
from ..policy.marks import NO_MARKS
from . import assessment, audit, notifications, teams

IST = ZoneInfo("Asia/Kolkata")


def _required(db: Session, phase: Phase, team: Team) -> tuple[int, set[uuid.UUID]]:
    """(panel marks required, the judges whose panel marks count) for this team in this phase."""
    judges = set(
        db.scalars(
            select(PanelJudge.person_id)
            .join(PanelSlot, PanelSlot.panel_id == PanelJudge.panel_id)
            .join(Panel, Panel.id == PanelSlot.panel_id)
            .where(Panel.phase_id == phase.id, PanelSlot.team_id == team.id)
        )
    )
    return max(1, len(judges)), judges


def _guides(db: Session, team: Team) -> set[uuid.UUID]:
    """Who gives an absent student's marks: the team's supervisor, or (no supervisor, a Mini team) anyone who may."""
    return set(
        db.scalars(
            select(TeamMentor.person_id).where(TeamMentor.team_id == team.id, TeamMentor.kind == "supervisor", TeamMentor.to_at.is_(None))
        )
    )


def _admins(db: Session) -> set[uuid.UUID]:
    """Super admins, who may give an absent student's marks too (12 Dec 2026): the guide's mark counts first, theirs when the
    guide has given none."""
    return set(
        db.scalars(select(RoleAssignment.person_id).where(RoleAssignment.role == "super_admin", RoleAssignment.revoked_at.is_(None)))
    )


def given_for_guide(db: Session, phase: Phase, team: Team, rows: list[dict[str, Any]] | None = None) -> list[str]:
    """17 Dec 2026: when every mark of the guide's part is in and the team's guide gave none of them (a super admin gave
    them in the guide's place), the names of those who gave them; else an empty list. Then the guide has nothing left to
    do: no sheet to submit, and no reminder. A guide who gave any of the marks still submits their own sheet."""
    guides = _guides(db, team)
    if not guides:
        return []
    rows = rows if rows is not None else team_results(db, phase, team)
    present = {r["student_id"] for r in rows if not r["absent"]}
    away = {r["student_id"] for r in rows if r["absent"]}
    supervisor_part = set(_supervisor_criteria(db, phase.id))
    cells = {(k, s) for k in supervisor_part for s in present} | {(k, s) for k in _criteria(db, phase.id) for s in away}
    if not cells:
        return []
    admins = _admins(db)
    by_cell: dict[tuple[uuid.UUID, uuid.UUID], set[uuid.UUID]] = {}
    for criterion_id, student_id, assessor_id in db.execute(
        select(Mark.criterion_id, Mark.student_id, Mark.assessor_id).where(
            Mark.team_id == team.id, Mark.student_id.in_(present | away), Mark.criterion_id.in_({k for k, _ in cells})
        )
    ).all():
        if (criterion_id, student_id) in cells:
            by_cell.setdefault((criterion_id, student_id), set()).add(assessor_id)
    if any(guides & who for who in by_cell.values()):
        return []
    # Every cell has a super admin's mark: the guide's part, or any part of a student who was absent.
    if any(not (by_cell.get(cell, set()) & admins) for cell in cells):
        return []
    gave = set().union(*by_cell.values()) & admins
    return sorted(db.scalars(select(Person.name).where(Person.id.in_(gave))).all())


def team_results(db: Session, phase: Phase, team: Team) -> list[dict[str, Any]]:
    """Each current student's breakdown for the phase. Pure reading; permissions are the caller's."""
    rubric = assessment.rubric(db, phase.id)
    criteria_ids = [k["id"] for c in rubric for k in c["criteria"]]
    marks = list(db.scalars(select(Mark).where(Mark.team_id == team.id, Mark.criterion_id.in_(criteria_ids))))
    panel_required, counted_judges = _required(db, phase, team)
    guides = _guides(db, team)
    admins = _admins(db)
    students = list(
        db.scalars(
            select(Person)
            .join(TeamMember, TeamMember.person_id == Person.id)
            .where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))
            .order_by(Person.name)
        )
    )
    no_marks = {
        a.person_id: a.status
        for a in db.scalars(
            select(Attendance).where(Attendance.phase_id == phase.id, Attendance.team_id == team.id, Attendance.status.in_(NO_MARKS))
        )
    }
    absent = set(no_marks)
    remarks = list(db.scalars(select(AssessorRemark).where(AssessorRemark.phase_id == phase.id, AssessorRemark.team_id == team.id)))
    assessors = {
        p.id: p.name
        for p in db.scalars(select(Person).where(Person.id.in_({m.assessor_id for m in marks} | {r.assessor_id for r in remarks})))
    }
    rejected = db.scalar(
        select(Rejection.remark)
        .where(Rejection.team_id == team.id, Rejection.target_kind == "phase", Rejection.target_id == phase.id)
        .order_by(Rejection.rejected_at.desc())
    )
    out = []
    for student in students:
        parts = []
        for component in rubric:
            kind = component["assessor_kind"]
            away = student.id in absent
            required = 1 if kind == "supervisor" or away else panel_required
            rows = []
            for criterion in component["criteria"]:
                here = [m for m in marks if m.criterion_id == criterion["id"] and m.student_id == student.id]
                need = required
                if away:
                    # The guide's mark; a super admin's only where the guide has given none (never both, never averaged).
                    given = [m for m in here if not guides or m.assessor_id in guides] or [m for m in here if m.assessor_id in admins][:1]
                elif kind == "supervisor":
                    # The guide's (or the committee's) mark; a super admin's only where nobody else has given one.
                    given = [m for m in here if m.assessor_id not in admins] or [m for m in here if m.assessor_id in admins][:1]
                elif not counted_judges:
                    given = here
                else:
                    given = [m for m in here if m.assessor_id in counted_judges]
                    # Never the team's own guide (12 Dec 2026): their marks on the judges' part stay apart and never count.
                    stand_in = [m for m in here if m.assessor_id in admins and m.assessor_id not in counted_judges | guides]
                    if len(given) < required and stand_in:
                        # A super admin's mark stands in for the judges who gave none (12 Dec 2026): it counts once, with the
                        # judges' marks that exist, and is set aside once every judge has marked.
                        given = [*given, stand_in[0]]
                        need = len(given)
                rows.append((str(criterion["id"]), criterion["title"], criterion["max_marks"], need, [m.value for m in given]))
            parts.append((str(component["id"]), component["name"], rows))
        # An absent student's result is complete once their guide has given every mark; they are still shown as absent.
        result = policy.phase_result(phase.code, parts, phase.aggregation)
        out.append(
            {
                "rejected": rejected,
                "student_id": student.id,
                "name": student.name,
                "roll_no": student.roll_no,
                "absent": student.id in absent,
                "on_leave": no_marks.get(student.id) == "leave",
                "complete": result.complete,
                "total": result.score,
                "max_marks": result.max_marks,
                "components": [
                    {
                        "id": c.component_id,
                        "name": c.name,
                        "max_marks": c.max_marks,
                        "score": c.score,
                        "criteria": [
                            {
                                "id": k.criterion_id,
                                "title": k.title,
                                "max_marks": k.max_marks,
                                "required": k.required,
                                "given": len(k.marks),
                                "score": k.score,
                            }
                            for k in c.criteria
                        ],
                        "remarks": [
                            {
                                "by": assessors.get(r.assessor_id, ""),
                                "remark": r.remark,
                                "at": r.updated_at,
                                "for_student": r.student_id is not None,
                            }
                            for r in remarks
                            if str(r.component_id) == c.component_id and r.student_id in (None, student.id)
                        ],
                    }
                    for c in result.components
                ],
            }
        )
    return out


def live(db: Session, principal: Principal, phase_id: uuid.UUID, team_id: uuid.UUID) -> list[dict[str, Any]]:
    phase = db.get(Phase, phase_id)
    team = teams.get_visible(db, principal, team_id)
    if phase is None or phase.programme_run_id != team.programme_run_id:
        raise ApiError("This team is not assessed in this phase.", 404)
    teams.require(db, principal, "marks.view_unpublished", team)
    return team_results(db, phase, team)


def _marker_state(sheet: AssessorSheet | None, has_marks: bool) -> str:
    if sheet is not None and sheet.submitted_at is not None:
        return "submitted"
    return "marking" if sheet is not None or has_marks else "not_started"


def for_team(db: Session, principal: Principal, team_id: uuid.UUID) -> dict[str, Any]:
    """Every review (phase) of the team's run that has opened, with its live results and who has marked: the team page's
    Marks tab (marks.view_unpublished). Computed from stored marks; a missing mark stays missing."""
    team = teams.get_visible(db, principal, team_id)
    teams.require(db, principal, "marks.view_unpublished", team)
    phases = list(
        db.scalars(
            select(Phase)
            .where(Phase.programme_run_id == team.programme_run_id, Phase.state != "draft")
            .order_by(Phase.opens_at.asc().nulls_last(), Phase.code)
        )
    )
    out = []
    for phase in phases:
        judges = set(
            db.scalars(
                select(PanelJudge.person_id)
                .join(PanelSlot, PanelSlot.panel_id == PanelJudge.panel_id)
                .join(Panel, Panel.id == PanelSlot.panel_id)
                .where(Panel.phase_id == phase.id, PanelSlot.team_id == team.id)
            )
        )
        sheets = {
            s.assessor_id: s
            for s in db.scalars(select(AssessorSheet).where(AssessorSheet.phase_id == phase.id, AssessorSheet.team_id == team.id))
        }
        # A sheet row appears on submitting; before that, the marks entered show who has started.
        criteria = select(Criterion.id).join(Component, Component.id == Criterion.component_id).where(Component.phase_id == phase.id)
        started = set(db.scalars(select(Mark.assessor_id).where(Mark.team_id == team.id, Mark.criterion_id.in_(criteria)).distinct()))
        people = judges | set(sheets) | started
        names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_(people))).tuples().all())

        markers = sorted(
            (
                {
                    "name": names.get(person_id, ""),
                    "judge": person_id in judges,
                    "state": _marker_state(sheets.get(person_id), person_id in started),
                    "submitted_at": sheets[person_id].submitted_at if person_id in sheets else None,
                }
                for person_id in people
            ),
            key=lambda m: (not m["judge"], m["name"]),
        )
        out.append(
            {
                "id": phase.id,
                "code": phase.code,
                "name": phase.name,
                "state": phase.state,
                "published_at": phase.published_at,
                "markers": markers,
                "students": team_results(db, phase, team),
            }
        )
    # Each judge's marks and remarks (marks.view_each, 12 Dec 2026): admins, and the team's guide.
    can_see_each = teams.granting(db, principal, "marks.view_each", team) is not None
    return {"team_id": team.id, "phases": out, "can_see_each": can_see_each}


def progress(db: Session, principal: Principal, phase_id: uuid.UUID) -> dict[str, Any]:
    """Marking progress: each team's state per phase, and which assessors have submitted."""
    phase = db.get(Phase, phase_id)
    if phase is None:
        raise ApiError("This phase was not found.", 404)
    target, _ = assessment.phase_target(db, phase)
    permissions.require(principal, "marks.view_unpublished", target, entity=str(phase.id))
    rows = []
    for team in db.scalars(
        select(Team)
        .where(Team.programme_run_id == phase.programme_run_id, Team.status.in_(("forming", "active", "completed")))
        .order_by(Team.code)
    ):
        results = team_results(db, phase, team)
        # Judging is about the students who presented; those absent or on leave are counted apart and marked by their guide.
        present = [r for r in results if not r["absent"]]
        away = [r for r in results if r["absent"]]
        complete = sum(1 for r in present if r["complete"])
        started = (
            db.scalar(select(func.count()).select_from(Mark).where(Mark.team_id == team.id, Mark.criterion_id.in_(_criteria(db, phase.id))))
            or 0
        )
        submitted_ids = set(
            db.scalars(
                select(AssessorSheet.assessor_id).where(
                    AssessorSheet.phase_id == phase.id, AssessorSheet.team_id == team.id, AssessorSheet.submitted_at.is_not(None)
                )
            )
        )
        state = "complete" if present and complete == len(present) else "partial" if started else "missing"
        if not present and away:
            # The whole team was absent: nothing for the judges, so the team waits on its guide's marks alone.
            marked = sum(1 for r in away if r["complete"])
            state = "complete" if marked == len(away) else "partial" if started else "missing"
        _, counted = _required(db, phase, team)
        # A judge is waiting until they have submitted and given every panel mark of the students who presented (a judge
        # who also guides the team may have submitted their guide marks only).
        panel = _panel_criteria(db, phase.id)
        given = dict(
            db.execute(
                select(Mark.assessor_id, func.count())
                .where(
                    Mark.team_id == team.id,
                    Mark.criterion_id.in_(panel),
                    Mark.student_id.in_([r["student_id"] for r in present]),
                    Mark.assessor_id.in_(counted),
                )
                .group_by(Mark.assessor_id)
            ).all()
        )
        guide_ids = _guides(db, team)
        names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_(counted | guide_ids | submitted_ids))).all())
        needed = len(panel) * len(present)
        waiting = sorted(names[j] for j in counted if j not in submitted_ids or given.get(j, 0) < needed)
        guide = sorted(names[g] for g in guide_ids)
        # The guide's marks, kept apart from the judges (11 Dec 2026): their own (supervisor) part for the students who
        # presented, and every part for the students who were absent or on leave.
        supervisor_part = _supervisor_criteria(db, phase.id)
        every_part = _criteria(db, phase.id)
        admin_ids = _admins(db)
        # Marks of the absent: the guide's, and a super admin's (12 Dec 2026); one counts per criterion and student.
        by_guide = Mark.assessor_id.in_(guide_ids | admin_ids) if guide_ids else true()
        guide_given = (
            db.scalar(
                select(func.count())
                .select_from(Mark)
                .where(
                    Mark.team_id == team.id,
                    Mark.criterion_id.in_(supervisor_part),
                    Mark.student_id.in_([r["student_id"] for r in present]),
                )
            )
            or 0
        ) + (
            db.scalar(
                select(func.count(distinct(tuple_(Mark.criterion_id, Mark.student_id))))
                .select_from(Mark)
                .where(
                    Mark.team_id == team.id,
                    Mark.criterion_id.in_(every_part),
                    Mark.student_id.in_([r["student_id"] for r in away]),
                    by_guide,
                )
            )
            or 0
        )
        admin_gave = bool(
            away
            and db.scalar(
                select(func.count())
                .select_from(Mark)
                .where(
                    Mark.team_id == team.id,
                    Mark.criterion_id.in_(every_part),
                    Mark.student_id.in_([r["student_id"] for r in away]),
                    Mark.assessor_id.in_(admin_ids),
                )
            )
        )
        guide_needed = len(supervisor_part) * len(present) + len(every_part) * len(away)
        given_for = given_for_guide(db, phase, team, results) if guide_ids and not guide_ids & submitted_ids else []
        if not guide_needed:
            guide_state = "none"
        elif not guide_ids:
            guide_state = "no_guide" if team.programme == "major" else ("submitted" if guide_given >= guide_needed else "waiting")
        elif guide_given >= guide_needed and (guide_ids & submitted_ids or (not present and admin_gave)):
            # A team absent as a whole has no sheet to submit for a super admin who gave its marks.
            guide_state = "submitted"
        elif given_for:
            # 17 Dec 2026: a super admin gave every mark of the guide's part; the guide has nothing left to do.
            guide_state = "given_for_guide"
        elif guide_given:
            guide_state = "marking"
        else:
            guide_state = "waiting"
        rows.append(
            {
                "team_id": team.id,
                "code": team.code,
                "students": len(present),
                "complete_students": complete,
                "state": state,
                # Judges and the guide apart: a guide who is not on the panel is never listed with the judges.
                "submitted_by": sorted(names[j] for j in counted & submitted_ids),
                "waiting_for": waiting,
                # The same people by id, for reminders (services/pending_marks).
                "waiting_ids": sorted(str(j) for j in counted if j not in submitted_ids or given.get(j, 0) < needed),
                "guide_ids": sorted(str(g) for g in guide_ids),
                # The guide's part: none (the rubric has no supervisor part), no_guide, waiting, marking, submitted, or
                # given_for_guide (a super admin gave every mark in the guide's place; guide_given_by names them).
                "guide_state": guide_state,
                "guide_given_by": given_for,
                "guide_marks": [min(guide_given, guide_needed), guide_needed],
                # Absent or on leave: not judged; their guide gives their marks.
                "absent": len(away),
                "absent_marked": sum(1 for r in away if r["complete"]),
                "guide": guide,
            }
        )
    return {"phase": {"id": phase.id, "code": phase.code, "name": phase.name, "state": phase.state}, "teams": rows}


def _judge_marks(db: Session, phase: Phase, team: Team, panel_criteria: list[uuid.UUID]) -> tuple[list[tuple[uuid.UUID, str, bool]], dict]:
    """The team's panel judges as (id, name, counted), counted ones first, and each judge's marks per student on the panel
    criteria: {(judge, student): [values]}. Every judge of the panel counts, also one who guides the team."""
    judges = list(
        db.execute(
            select(Person.id, Person.name)
            .join(PanelJudge, PanelJudge.person_id == Person.id)
            .join(PanelSlot, PanelSlot.panel_id == PanelJudge.panel_id)
            .join(Panel, Panel.id == PanelSlot.panel_id)
            .where(Panel.phase_id == phase.id, PanelSlot.team_id == team.id)
            .distinct()
        ).tuples()
    )
    _, counted = _required(db, phase, team)
    ordered = sorted(((pid, name, pid in counted) for pid, name in judges), key=lambda j: (not j[2], j[1]))
    given: dict[tuple[uuid.UUID, uuid.UUID], list[Decimal]] = {}
    if panel_criteria:
        for mark in db.scalars(select(Mark).where(Mark.team_id == team.id, Mark.criterion_id.in_(panel_criteria))):
            given.setdefault((mark.assessor_id, mark.student_id), []).append(mark.value)
    return ordered, given


def results_table(db: Session, principal: Principal, phase_id: uuid.UUID, judges: bool = False) -> dict[str, Any]:
    """The phase's live results, one row per student, for staff who may see unpublished marks: panel, attendance, each
    part, the total. A part or total that is not complete stays empty and the row says "Awaiting marks": nothing is
    filled in. The Excel and PDF downloads are both made from this, so they always agree.

    With judges=True, each panel judge's own total for the student follows (only when that judge has marked every panel
    criterion for them; otherwise blank), then who has not marked them yet. Real marks only, never an average filled in."""
    phase = db.get(Phase, phase_id)
    if phase is None:
        raise ApiError("This phase was not found.", 404)
    target, _ = assessment.phase_target(db, phase)
    permissions.require(principal, "marks.view_unpublished", target, entity=str(phase.id))
    rubric = assessment.rubric(db, phase.id)
    panels = {
        team_id: f"{name}{f' ({building} {room})' if room else ''}"
        for team_id, name, building, room in db.execute(
            select(PanelSlot.team_id, Panel.name, Room.building, Room.name)
            .join(Panel, Panel.id == PanelSlot.panel_id)
            .outerjoin(Room, Room.id == Panel.room_id)
            .where(Panel.phase_id == phase.id)
        )
    }
    seen = {
        person_id: status
        for person_id, status in db.execute(select(Attendance.person_id, Attendance.status).where(Attendance.phase_id == phase.id))
    }
    panel_parts = [c for c in rubric if c["assessor_kind"] != "supervisor"]
    panel_criteria = [k["id"] for c in panel_parts for k in c["criteria"]]
    panel_max = sum((Decimal(c["max_marks"]) for c in panel_parts), Decimal(0))
    teams_in_run = list(
        db.scalars(
            select(Team)
            .where(Team.programme_run_id == phase.programme_run_id, Team.status.in_(("forming", "active", "completed")))
            .order_by(Team.code)
        )
    )
    per_team = {team.id: _judge_marks(db, phase, team, panel_criteria) for team in teams_in_run} if judges and panel_criteria else {}
    slots = max((len(found[0]) for found in per_team.values()), default=0)
    head = [
        "Group",
        "Team",
        "Panel",
        "Roll number",
        "Name",
        "Attendance",
        *(f"{c['name']} (/{float(c['max_marks']):g})" for c in rubric),
        "Total",
        "Out of",
        "State",
    ]
    for number in range(1, slots + 1):
        head += [f"Judge {number}", f"Judge {number} marks (/{float(panel_max):g})"]
    if slots:
        head.append("Not marked yet by")
    rows: list[list[Any]] = []
    for team in teams_in_run:
        for row in team_results(db, phase, team):
            scores = {str(c["id"]): c["score"] for c in row["components"]}
            if row["absent"]:
                away = "On leave" if row.get("on_leave") else "Absent"
                state = f"{away}, marked by guide" if row["complete"] else f"{away}, awaiting guide's marks"
            else:
                state = "Rejected" if row["rejected"] else "Complete" if row["complete"] else "Awaiting marks"
            words = {"present": "Present", "absent": "Absent", "leave": "On leave"}
            attendance = words.get(seen.get(row["student_id"], "unmarked"), "Not marked")
            rows.append(
                [
                    group_number(team.code),
                    team.code,
                    panels.get(team.id, "No panel"),
                    row["roll_no"],
                    row["name"],
                    attendance,
                    *(_cell(scores.get(str(c["id"]))) for c in rubric),
                    _cell(row["total"]) if row["complete"] else None,
                    _cell(row["max_marks"]),
                    state,
                    *_judge_cells(per_team.get(team.id), row, slots, len(panel_criteria)),
                ]
            )
    return {
        "title": phase.name,
        "subtitle": "Published results" if phase.state == "published" else "Not published: live marks, still changing",
        "made": f"Exported {datetime.now(UTC).astimezone(IST).strftime('%d %b %Y %H:%M')} (India time) by {principal.name}",
        "file": f"results-{phase.code}-{str(phase.id)[:8]}",
        "parts": len(rubric),
        "judges": slots,
        "head": head,
        "rows": rows,
    }


def _judge_cells(found: tuple[list[tuple[uuid.UUID, str, bool]], dict] | None, row: dict[str, Any], slots: int, criteria: int) -> list[Any]:
    """Each judge's name and own total for one student, padded to the widest panel, then who has not marked them yet."""
    if not slots:
        return []
    judges, given = found or ([], {})
    away = row["absent"] or row.get("on_leave")
    cells: list[Any] = []
    missing = []
    for judge_id, name, counted in judges:
        values = given.get((judge_id, row["student_id"]), [])
        cells += [
            name,
            _cell(sum(values, Decimal(0))) if len(values) == criteria else None,
        ]
        if counted and not away and len(values) < criteria:
            missing.append(name if not values else f"{name} ({len(values)} of {criteria} criteria)")
    cells += [None, None] * (slots - len(judges))
    cells.append(", ".join(missing) if missing else ("" if away else "No one"))
    return cells


def export_xlsx(db: Session, principal: Principal, phase_id: uuid.UUID, judges: bool = False) -> tuple[str, bytes]:
    """results_table as an Excel file."""
    table = results_table(db, principal, phase_id, judges)
    workbook = Workbook()
    page = workbook.active
    page.title = "Results"
    page.append([f"{table['title']} · {table['subtitle']}"])
    page["A1"].font = Font(bold=True, size=13)
    page.append([table["made"]])
    page.append([])
    page.append(table["head"])
    for cell in page[4]:
        cell.font = Font(bold=True)
    for row in table["rows"]:
        page.append(row)
    page.freeze_panes = "A5"
    widths = (
        8,
        14,
        26,
        18,
        30,
        12,
        *(16 for _ in range(table["parts"])),
        10,
        8,
        16,
        *(26, 14) * table["judges"],
        *((40,) if table["judges"] else ()),
    )
    for index, width in enumerate(widths, start=1):
        page.column_dimensions[page.cell(row=4, column=index).column_letter].width = width
    out = io.BytesIO()
    workbook.save(out)
    return f"{table['file']}.xlsx", out.getvalue()


def group_number(code: str) -> int | None:
    """The department's group number from the team code ("MJ26-IT-007" → 7): codes are numbered in the department's
    group order, so this is the number judges and the department use."""
    tail = code.rsplit("-", 1)[-1]
    return int(tail) if tail.isdigit() else None


def _cell(value: Any) -> float | None:
    return None if value is None else float(value)


def _supervisor_criteria(db: Session, phase_id: uuid.UUID) -> list[uuid.UUID]:
    """The criteria of the guide's own part (the supervisor part)."""
    return list(
        db.scalars(
            select(Criterion.id)
            .join(Component, Component.id == Criterion.component_id)
            .where(Component.phase_id == phase_id, Component.assessor_kind == "supervisor")
        )
    )


def _panel_criteria(db: Session, phase_id: uuid.UUID) -> list[uuid.UUID]:
    """The criteria the panel judges mark (every part but the supervisor's)."""
    return list(
        db.scalars(
            select(Criterion.id)
            .join(Component, Component.id == Criterion.component_id)
            .where(Component.phase_id == phase_id, Component.assessor_kind != "supervisor")
        )
    )


def _criteria(db: Session, phase_id: uuid.UUID) -> list[uuid.UUID]:
    return list(
        db.scalars(select(Criterion.id).join(Component, Component.id == Criterion.component_id).where(Component.phase_id == phase_id))
    )


def publish(db: Session, principal: Principal, phase_id: uuid.UUID, confirm_name: str, reason: str | None) -> dict[str, Any]:
    """Freezes every student's result. Incomplete students are published as "awaiting marks", never with a partial total."""
    grant = permissions.require(principal, "phase.publish", entity=str(phase_id))
    phase = db.get(Phase, phase_id, with_for_update=True)
    if phase is None:
        raise ApiError("This phase was not found.", 404)
    if confirm_name.strip() != phase.name:
        raise ApiError(f'Type the phase name exactly ("{phase.name}") to publish.', 422, code="confirm")
    if phase.state != "closed":
        raise ApiError("Close marking before publishing.", 409)
    republish = bool(db.scalar(select(func.count()).select_from(PublishedResult).where(PublishedResult.phase_id == phase.id)))
    if republish and not reason:
        raise ApiError("This phase was published before. Give the reason for publishing again.", 422, code="reason_required")
    now = datetime.now(UTC)
    count = incomplete = 0
    students: list[uuid.UUID] = []
    for team in db.scalars(
        select(Team).where(Team.programme_run_id == phase.programme_run_id, Team.status.in_(("forming", "active", "completed")))
    ):
        for result in team_results(db, phase, team):
            version = (
                db.scalar(
                    select(func.max(PublishedResult.version)).where(
                        PublishedResult.phase_id == phase.id, PublishedResult.student_id == result["student_id"]
                    )
                )
                or 0
            ) + 1
            db.add(
                PublishedResult(
                    id=uuid7(),
                    phase_id=phase.id,
                    student_id=result["student_id"],
                    team_id=team.id,
                    breakdown=_jsonable(result),
                    total=result["total"],
                    complete=result["complete"],
                    version=version,
                    published_by=principal.person_id,
                )
            )
            students.append(result["student_id"])
            count += 1
            incomplete += 0 if result["complete"] else 1
    phase.state, phase.published_at, phase.published_by = "published", now, principal.person_id
    db.flush()
    notifications.notify(
        db,
        students,
        kind="results.published",
        key=f"results.published:{phase.id}:{now.isoformat()}",
        title=f"Your {phase.name} results are {'updated' if republish else 'out'}",
        body="Your assessors' remarks on each part are on your results page.",
        student_link="/results/",
    )
    _, department = assessment.phase_target(db, phase)
    audit.record(
        db,
        principal.audit_actor(grant),
        "phase.publish",
        "phase",
        phase.id,
        before={"state": "closed"},
        after={"state": "published", "students": count, "awaiting_marks": incomplete, "republish": republish},
        reason=reason,
        department_id=department,
    )
    db.commit()
    return {"students": count, "awaiting_marks": incomplete}


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    if isinstance(value, Decimal | uuid.UUID | datetime):
        return str(value)
    return value


def mine(db: Session, principal: Principal) -> dict[str, Any]:
    """A student's published results: the latest version of each phase that is published now, as remarks only. Reopening a
    phase hides them again until the next publish (the admin's lock). Live marks are never read here."""
    if principal.kind != "student":
        raise ApiError("Results pages for staff are per team.", 403, code="forbidden")
    latest = (
        select(PublishedResult.phase_id, func.max(PublishedResult.version).label("v"))
        .where(PublishedResult.student_id == principal.person_id)
        .group_by(PublishedResult.phase_id)
        .subquery()
    )
    rows = db.execute(
        select(PublishedResult, Phase.name, Phase.code)
        .join(latest, (latest.c.phase_id == PublishedResult.phase_id) & (latest.c.v == PublishedResult.version))
        .join(Phase, Phase.id == PublishedResult.phase_id)
        .where(PublishedResult.student_id == principal.person_id, Phase.state == "published")
        .order_by(Phase.code)
    ).all()
    # Students see their assessors' remarks only, never a mark or a total (11 Dec 2026). Staff still see every mark.
    phases = [
        {
            "phase": name,
            "code": code,
            "version": r.version,
            "published_at": r.published_at,
            "absent": bool(r.breakdown.get("absent")),
            "on_leave": bool(r.breakdown.get("on_leave")),
            "rejected": r.breakdown.get("rejected"),
            "parts": [
                {
                    "name": c["name"],
                    "remarks": [{"by": m["by"], "remark": m["remark"], "at": m["at"]} for m in c.get("remarks") or []],
                }
                for c in r.breakdown.get("components") or []
            ],
        }
        for r, name, code in rows
    ]
    return {"phases": phases}

"""Who missed a review (added 9 Dec 2026). A student sees their own attendance at each review; a guide sees which of their
teams' students were marked absent or on leave at a review that is open or closed, so they can follow up.

Read only, and worked out from the attendance table on every request: when a judge corrects absent back to present, the
alert goes at once. Nothing is stored and nothing here changes data, so there is no activity-log entry.
"""

import io
from datetime import UTC, datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from .. import permissions
from ..errors import ApiError
from ..models import Attendance, Person, Phase, Team, TeamMember, TeamMentor
from ..permissions import Principal, Target
from ..policy.marks import NO_MARKS
from . import assessment

# A review still being marked or waiting to be published: what a guide is alerted about. Published reviews are history.
CURRENT = ("open", "closed")


def mine(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """The student's attendance at every review that has started, newest first. "Not marked yet" rows are left out."""
    if principal.kind != "student":
        raise ApiError("Attendance for staff is shown per team.", 403, code="forbidden")
    rows = db.execute(
        select(Attendance, Phase, Team)
        .join(Phase, Phase.id == Attendance.phase_id)
        .join(Team, Team.id == Attendance.team_id)
        .where(Attendance.person_id == principal.person_id, Attendance.status != "unmarked", Phase.state != "draft")
        .order_by(Attendance.marked_at.desc().nulls_last(), Phase.code)
    ).all()
    out = []
    for row, phase, team in rows:
        if not permissions.can(principal, "attendance.view", Target(department_id=team.department_id, programme=team.programme, own=True)):
            continue
        out.append(
            {
                "phase_id": phase.id,
                "phase": phase.name,
                "phase_state": phase.state,
                "current": phase.state in CURRENT,
                "team_id": team.id,
                "team_code": team.code,
                "status": row.status,
                "marked_at": row.marked_at,
            }
        )
    return out


def my_teams(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """Students marked absent or on leave at a current review, in the teams the reader guides or co-guides now.
    One entry per review and team, its students by name."""
    marker = aliased(Person)
    rows = db.execute(
        select(Attendance, Phase, Team, Person, marker.name)
        .join(Phase, Phase.id == Attendance.phase_id)
        .join(Team, Team.id == Attendance.team_id)
        .join(Person, Person.id == Attendance.person_id)
        .join(TeamMember, (TeamMember.team_id == Team.id) & (TeamMember.person_id == Person.id) & TeamMember.left_at.is_(None))
        .outerjoin(marker, marker.id == Attendance.marked_by)
        .where(
            Attendance.status.in_(NO_MARKS),
            Phase.state.in_(CURRENT),
            select(TeamMentor.id)
            .where(TeamMentor.team_id == Team.id, TeamMentor.person_id == principal.person_id, TeamMentor.to_at.is_(None))
            .exists(),
        )
        # Team by team in group order; in each, the absent before those on leave ("absent" sorts before "leave").
        .order_by(Phase.code, Team.code, Attendance.status, Person.name)
    ).all()
    groups: dict[tuple[Any, Any], dict[str, Any]] = {}
    allowed: dict[Any, bool] = {}
    for row, phase, team, student, marked_by in rows:
        if team.id not in allowed:
            target = Target(
                department_id=team.department_id,
                programme=team.programme,
                team_ids=frozenset({str(team.id)}),
                committee_ids=frozenset({str(team.committee_id)}) if team.committee_id else frozenset(),
            )
            allowed[team.id] = permissions.can(principal, "attendance.view", target)
        if not allowed[team.id]:
            continue
        group = groups.setdefault(
            (phase.id, team.id),
            {"phase_id": phase.id, "phase": phase.name, "team_id": team.id, "code": team.code, "title": team.title, "students": []},
        )
        group["students"].append(
            {
                "id": student.id,
                "name": student.name,
                "roll_no": student.roll_no,
                "status": row.status,
                "marked_at": row.marked_at,
                "marked_by": marked_by,
            }
        )
    return list(groups.values())


ATTENDANCE_WORDS = {"present": "Present", "absent": "Absent", "leave": "On leave", "unmarked": "Not marked"}


def attendance_xlsx(db: Session, principal: Principal, phase_id: Any) -> tuple[str, bytes]:
    """Every student of the review's teams with their attendance (11 Dec 2026): present, absent, on leave or not marked,
    with the team, its guide and who marked it. One sheet for all, one for the absent and on leave."""
    phase = db.get(Phase, phase_id)
    if phase is None:
        raise ApiError("This review was not found.", 404)
    target, _ = assessment.phase_target(db, phase)
    permissions.require(principal, "attendance.view", target, entity=str(phase.id))
    marker = aliased(Person)
    rows = db.execute(
        select(Team, Person, Attendance.status, marker.name, Attendance.marked_at)
        .join(TeamMember, (TeamMember.team_id == Team.id) & TeamMember.left_at.is_(None))
        .join(Person, Person.id == TeamMember.person_id)
        .outerjoin(Attendance, (Attendance.phase_id == phase.id) & (Attendance.person_id == Person.id))
        .outerjoin(marker, marker.id == Attendance.marked_by)
        .where(Team.programme_run_id == phase.programme_run_id, Team.status.in_(("forming", "active", "completed")))
        .order_by(Team.code, Person.name)
    ).all()
    guides: dict[Any, list[str]] = {}
    for team_id, name in db.execute(
        select(TeamMentor.team_id, Person.name)
        .join(Person, Person.id == TeamMentor.person_id)
        .where(TeamMentor.to_at.is_(None), TeamMentor.team_id.in_({team.id for team, *_ in rows}))
        .order_by(TeamMentor.kind.desc(), Person.name)
    ):
        guides.setdefault(team_id, []).append(name)
    head = ["Team", "Title", "Guide", "Roll no", "Student", "Attendance", "Marked by", "Marked at (India time)"]
    table = [
        [
            team.code,
            team.title,
            ", ".join(guides.get(team.id, [])) or "No guide",
            student.roll_no,
            student.name,
            ATTENDANCE_WORDS[status or "unmarked"],
            marked_by,
            marked_at.astimezone(assessment.IST).strftime("%d %b %Y %H:%M") if marked_at else None,
        ]
        for team, student, status, marked_by, marked_at in rows
    ]
    counts = {word: sum(1 for row in table if row[5] == word) for word in ATTENDANCE_WORDS.values()}
    workbook = Workbook()
    away = [r for r in table if r[5] in ("Absent", "On leave")]
    for index, (title, body) in enumerate((("Everyone", table), ("Absent and on leave", away))):
        page = workbook.active if index == 0 else workbook.create_sheet()
        page.title = title
        page.append([f"{phase.name} · attendance"])
        page["A1"].font = Font(bold=True, size=13)
        page.append([", ".join(f"{n} {word.lower()}" for word, n in counts.items()) + f" · {len(table)} students"])
        page.append([f"Exported {datetime.now(UTC).astimezone(assessment.IST):%d %b %Y %H:%M} (India time) by {principal.name}"])
        page.append(head)
        for cell in page[4]:
            cell.font = Font(bold=True)
        for row in body:
            page.append(row)
        page.freeze_panes = "A5"
        for column, width in zip("ABCDEFGH", (16, 40, 28, 16, 28, 12, 24, 20), strict=True):
            page.column_dimensions[column].width = width
    out = io.BytesIO()
    workbook.save(out)
    return f"attendance-{phase.code}-{str(phase.id)[:8]}.xlsx", out.getvalue()

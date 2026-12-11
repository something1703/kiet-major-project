"""Insights (docs/plan/05 §"Insights"): the numbers behind the charts on /staff/insights, counted from the records themselves.

Read through `kpi.view`, like the KPI tiles: the University view (no department) is the super admin's and adds a
department-by-department breakdown; a department's view splits by programme and batch instead. Nothing here is stored or
estimated: every figure is a count of rows as they are now, and a share is only given where its whole is above zero.
The activity chart is included only for a reader who may also read the activity log in that scope (`log.view`).
"""

from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from .. import permissions
from ..models import (
    AssessorSheet,
    Attendance,
    AuditLog,
    BankEntry,
    Batch,
    Component,
    Criterion,
    Department,
    Event,
    EventAttendance,
    Mark,
    Panel,
    PanelJudge,
    Person,
    Phase,
    ProgrammeRun,
    Proposal,
    RegistrationWindow,
    RoleAssignment,
    Section,
    StudentRegistration,
    Team,
    TeamMember,
    TeamMentor,
    TeamRequest,
)
from ..permissions import Principal, Target
from . import kpis
from .events import IST

LIVE = ("forming", "active")
TEAM_STATUSES = ("forming", "active", "completed", "withdrawn")
BANK_STATUSES = ("submitted", "in_review", "returned", "approved", "rejected", "retired")
PROPOSAL_STATUSES = ("draft", "submitted", "returned", "supervisor_approved", "approved", "rejected")
PROGRAMMES = {"major": "Major Project", "mini": "Mini Project"}
ACTIVITY_DAYS = 30
MONTHS_BACK = 5
MONTHS_AHEAD = 2


def _where(column, department_id: int | None) -> tuple:
    return () if department_id is None else (column == department_id,)


def _month(day: date, shift: int) -> date:
    index = day.year * 12 + day.month - 1 + shift
    return date(index // 12, index % 12 + 1, 1)


def _teams_by_status(db: Session, department_id: int | None, codes: dict[int, str]) -> list[dict[str, Any]]:
    if department_id is None:
        group, label = Team.department_id, lambda key: codes.get(key, str(key))
    else:
        group, label = Team.programme, lambda key: PROGRAMMES.get(key, key)
    rows: dict[Any, Counter] = {}
    for key, status, n in db.execute(
        select(group, Team.status, func.count()).where(*_where(Team.department_id, department_id)).group_by(group, Team.status)
    ):
        rows.setdefault(key, Counter())[status] = n
    out = [{"label": label(key)} | {status: rows[key].get(status, 0) for status in TEAM_STATUSES} for key in rows]
    return sorted(out, key=lambda row: row["label"])


def _placement(db: Session, department_id: int | None, codes: dict[int, str]) -> list[dict[str, Any]]:
    """Active students, and how many are in a forming or active team, per department (University) or batch (department)."""
    in_team = (
        select(TeamMember.person_id).join(Team, Team.id == TeamMember.team_id).where(TeamMember.left_at.is_(None), Team.status.in_(LIVE))
    )
    placed = Person.id.in_(in_team)
    if department_id is None:
        query = select(Person.department_id, func.count(), func.count().filter(placed)).group_by(Person.department_id)
        label = lambda key: codes.get(key, "No department") if key is not None else "No department"  # noqa: E731
    else:
        query = (
            select(Batch.name, func.count(), func.count().filter(placed))
            .select_from(Person)
            .outerjoin(Batch, Batch.id == Person.batch_id)
            .where(Person.department_id == department_id)
            .group_by(Batch.name)
        )
        label = lambda key: key or "No batch"  # noqa: E731
    rows = db.execute(query.where(Person.kind == "student", Person.active)).all()
    return sorted(({"label": label(key), "students": total, "in_team": n} for key, total, n in rows if total), key=lambda row: row["label"])


def _bank(db: Session, department_id: int | None) -> list[dict[str, Any]]:
    found = dict(
        db.execute(
            select(BankEntry.status, func.count()).where(*_where(BankEntry.department_id, department_id)).group_by(BankEntry.status)
        ).all()
    )
    return [{"status": status, "count": found.get(status, 0)} for status in BANK_STATUSES]


def _proposals(db: Session, department_id: int | None) -> list[dict[str, Any]]:
    """Each live team's latest proposal, by status (teams with none counted as "none")."""
    latest = select(Proposal.team_id, func.max(Proposal.version).label("v")).group_by(Proposal.team_id).subquery()
    rows = db.execute(
        select(Proposal.status, func.count())
        .join(latest, and_(latest.c.team_id == Proposal.team_id, latest.c.v == Proposal.version))
        .join(Team, Team.id == Proposal.team_id)
        .where(Team.status.in_(LIVE), *_where(Team.department_id, department_id))
        .group_by(Proposal.status)
    ).all()
    found = dict(rows)
    live = db.scalar(select(func.count()).select_from(Team).where(Team.status.in_(LIVE), *_where(Team.department_id, department_id))) or 0
    out = [{"status": status, "count": found.get(status, 0)} for status in PROPOSAL_STATUSES]
    return [{"status": "none", "count": max(live - sum(found.values()), 0)}, *out]


def _mentors(db: Session, department_id: int | None) -> dict[str, Any]:
    """How many live teams each current mentor has (supervisor or co-supervisor), and live teams with no supervisor."""
    live = select(Team.id).where(Team.status.in_(LIVE), *_where(Team.department_id, department_id))
    loads = db.scalars(
        select(func.count(func.distinct(TeamMentor.team_id)))
        .where(TeamMentor.to_at.is_(None), TeamMentor.team_id.in_(live))
        .group_by(TeamMentor.person_id)
    ).all()
    buckets = Counter(str(n) if n < 6 else "6+" for n in loads)
    supervised = select(TeamMentor.team_id).where(TeamMentor.to_at.is_(None), TeamMentor.kind == "supervisor")
    # A Mini team is guided by its steering committee: with a committee it is not "without a supervisor" (11 Dec 2026).
    by_committee = (Team.programme == "mini") & Team.committee_id.is_not(None)
    unsupervised = list(
        db.scalars(select(Team.code).where(Team.id.in_(live), Team.id.not_in(supervised), ~by_committee).order_by(Team.code))
    )
    return {
        "load": [{"teams": key, "mentors": buckets.get(key, 0)} for key in ("1", "2", "3", "4", "5", "6+")],
        "mentors": len(loads),
        "without_supervisor": len(unsupervised),
        # Which teams, so the number can be checked (the first ten).
        "without_supervisor_codes": unsupervised[:10],
    }


def _events(db: Session, department_id: int | None, today: date) -> list[dict[str, Any]]:
    """Published events per month (five months back to two ahead), with attendance marked at them."""
    first, end = _month(today, -MONTHS_BACK), _month(today, MONTHS_AHEAD + 1)
    month = func.date_trunc("month", func.timezone("Asia/Kolkata", Event.starts_at))
    where = (
        Event.status == "published",
        Event.starts_at >= datetime(first.year, first.month, 1, tzinfo=UTC) - timedelta(hours=6),
        Event.starts_at < datetime(end.year, end.month, 1, tzinfo=UTC),
        *_where(Event.department_id, department_id),
    )
    counts = {m.date(): n for m, n in db.execute(select(month, func.count()).where(*where).group_by(month))}
    marked: dict[date, Counter] = {}
    for m, status, n in db.execute(
        select(month, EventAttendance.status, func.count())
        .join(EventAttendance, EventAttendance.event_id == Event.id)
        .where(*where)
        .group_by(month, EventAttendance.status)
    ):
        marked.setdefault(m.date(), Counter())[status] = n
    out = []
    for shift in range(-MONTHS_BACK, MONTHS_AHEAD + 1):
        m = _month(today, shift)
        seen = marked.get(m, Counter())
        out.append(
            {
                "month": m.isoformat()[:7],
                "events": counts.get(m, 0),
                "present": seen["present"],
                "absent": seen["absent"],
                "leave": seen["leave"],
            }
        )
    return out


def _activity(db: Session, department_id: int | None, today: date) -> list[dict[str, Any]]:
    since = today - timedelta(days=ACTIVITY_DAYS - 1)
    day = func.date(func.timezone("Asia/Kolkata", AuditLog.at))
    found = dict(
        db.execute(
            select(day, func.count())
            .where(AuditLog.at >= datetime(since.year, since.month, since.day, tzinfo=UTC) - timedelta(hours=6), day >= since)
            .where(*_where(AuditLog.department_id, department_id))
            .group_by(day)
        ).all()
    )
    return [
        {"date": (since + timedelta(days=i)).isoformat(), "count": found.get(since + timedelta(days=i), 0)} for i in range(ACTIVITY_DAYS)
    ]


def _kpi_matrix(db: Session, departments: list[Department]) -> list[dict[str, Any]]:
    """Every KPI for every active department: the University view's comparison."""
    rows = []
    for department in departments:
        cells = {}
        for key in kpis.KPIS:
            applies, meets = kpis.meeting(db, key, department.id)
            cells[key] = {"numerator": len(meets), "denominator": len(applies)}
        rows.append({"department": department.code, "name": department.name, "kpis": cells})
    return rows


def dashboard(db: Session, principal: Principal, department_id: int | None, today: date | None = None) -> dict[str, Any]:
    department_id = kpis._scope(db, principal, department_id)
    today = today or datetime.now(IST).date()
    departments = list(db.scalars(select(Department).where(Department.active).order_by(Department.code)))
    codes = {d.id: d.code for d in departments}
    in_scope = _where(Team.department_id, department_id)
    live_teams = db.scalar(select(func.count()).select_from(Team).where(Team.status.in_(LIVE), *in_scope)) or 0
    placement = _placement(db, department_id, codes)
    mentors = _mentors(db, department_id)
    upcoming = (
        db.scalar(
            select(func.count())
            .select_from(Event)
            .where(
                Event.status == "published",
                Event.starts_at >= datetime.now(UTC),
                Event.starts_at < datetime.now(UTC) + timedelta(days=30),
                *_where(Event.department_id, department_id),
            )
        )
        or 0
    )
    log_target = Target() if department_id is None else Target(department_id=department_id)
    return {
        "department_id": department_id,
        "generated_at": datetime.now(UTC),
        "headline": {
            "students": sum(row["students"] for row in placement),
            "in_team": sum(row["in_team"] for row in placement),
            "live_teams": live_teams,
            "without_supervisor": mentors["without_supervisor"],
            "without_supervisor_codes": mentors["without_supervisor_codes"],
            "mentors": mentors["mentors"],
            "upcoming_events": upcoming,
        },
        "teams_by_status": _teams_by_status(db, department_id, codes),
        "placement": placement,
        "bank": _bank(db, department_id),
        "proposals": _proposals(db, department_id),
        "mentor_load": mentors["load"],
        "events": _events(db, department_id, today),
        "activity": _activity(db, department_id, today) if permissions.can(principal, "log.view", log_target) else None,
        "kpis": _kpi_matrix(db, departments) if department_id is None else None,
        "kpi_labels": {key: label for key, (label, _target, _direction) in kpis.KPIS.items()},
        "kpi_targets": {key: {"target": target, "direction": direction} for key, (_label, target, direction) in kpis.KPIS.items()},
    }


# ---------- Overview: the staff home page's dashboard (docs/plan/05 §"Insights") ----------

MARKED_TEAMS = ("forming", "active", "completed")
PHASE_ORDER = {"open": 0, "closed": 1, "published": 2}
OVERVIEW_PHASES = 12


def _people(db: Session, department_id: int | None, codes: dict[int, str]) -> dict[str, Any]:
    """Active people by kind, the staff holding each role, and (University view) students and faculty per department."""
    where = (Person.active, *_where(Person.department_id, department_id))
    kinds = dict(db.execute(select(Person.kind, func.count()).where(*where).group_by(Person.kind)).all())
    roles = dict(
        db.execute(
            select(RoleAssignment.role, func.count(func.distinct(RoleAssignment.person_id)))
            .join(Person, Person.id == RoleAssignment.person_id)
            .where(RoleAssignment.revoked_at.is_(None), *where)
            .group_by(RoleAssignment.role)
        ).all()
    )
    by_department = []
    if department_id is None:
        found: dict[int | None, Counter] = {}
        for dept, kind, n in db.execute(
            select(Person.department_id, Person.kind, func.count()).where(Person.active).group_by(Person.department_id, Person.kind)
        ):
            found.setdefault(dept, Counter())[kind] = n
        by_department = sorted(
            (
                {
                    "label": codes.get(dept, "No department") if dept is not None else "No department",
                    "students": c["student"],
                    "faculty": c["faculty"],
                }
                for dept, c in found.items()
                if c["student"] or c["faculty"]
            ),
            key=lambda row: row["label"],
        )
    return {
        "students": kinds.get("student", 0),
        "faculty": kinds.get("faculty", 0),
        "external": kinds.get("external", 0),
        "roles": [{"role": role, "people": roles.get(role, 0)} for role in ROLE_ORDER],
        "by_department": by_department,
    }


ROLE_ORDER = (
    "super_admin",
    "dean",
    "dept_admin",
    "project_coordinator",
    "class_coordinator",
    "mentor",
    "committee_member",
    "judge",
    "external_examiner",
)


def _structure(db: Session, department_id: int | None) -> dict[str, Any]:
    batches = select(Batch.id).where(*_where(Batch.department_id, department_id))
    return {
        "departments": db.scalar(
            select(func.count()).select_from(Department).where(Department.active, *_where(Department.id, department_id))
        )
        or 0,
        "batches": db.scalar(select(func.count()).select_from(Batch).where(*_where(Batch.department_id, department_id))) or 0,
        "sections": db.scalar(select(func.count()).select_from(Section).where(Section.batch_id.in_(batches))) or 0,
        "runs": db.scalar(
            select(func.count()).select_from(ProgrammeRun).where(ProgrammeRun.status != "closed", ProgrammeRun.batch_id.in_(batches))
        )
        or 0,
    }


def _programmes(db: Session, department_id: int | None) -> list[dict[str, Any]]:
    found: dict[str, Counter] = {}
    for programme, status, n in db.execute(
        select(Team.programme, Team.status, func.count())
        .where(*_where(Team.department_id, department_id))
        .group_by(Team.programme, Team.status)
    ):
        found.setdefault(programme, Counter())[status] = n
    return [
        {"programme": key, "label": PROGRAMMES[key]} | {status: found.get(key, Counter())[status] for status in TEAM_STATUSES}
        for key in PROGRAMMES
    ]


def _assessment(db: Session, principal: Principal, department_id: int | None) -> list[dict[str, Any]]:
    """Phases that have opened, with how far marking has got: counts of teams and rows, never marks themselves.

    Only phases whose unpublished marks the reader may see (`marks.view_unpublished`, as on the marking-progress view)."""
    rows = db.execute(
        select(Phase, ProgrammeRun, Batch, Department)
        .join(ProgrammeRun, ProgrammeRun.id == Phase.programme_run_id)
        .join(Batch, Batch.id == ProgrammeRun.batch_id)
        .join(Department, Department.id == Batch.department_id)
        .where(Phase.state.in_(tuple(PHASE_ORDER)), *_where(Batch.department_id, department_id))
    ).all()
    rows = sorted(rows, key=lambda r: (PHASE_ORDER[r[0].state], -(r[0].opens_at or r[0].created_at).timestamp(), r[3].code))
    out = []
    for phase, run, batch, department in rows:
        if len(out) >= OVERVIEW_PHASES:
            break
        if not permissions.can(principal, "marks.view_unpublished", Target(department_id=department.id, programme=run.programme)):
            continue
        teams = select(Team.id).where(Team.programme_run_id == run.id, Team.status.in_(MARKED_TEAMS))
        criteria = select(Criterion.id).join(Component, Component.id == Criterion.component_id).where(Component.phase_id == phase.id)
        total = db.scalar(select(func.count()).select_from(Team).where(Team.id.in_(teams))) or 0
        started = (
            db.scalar(select(func.count(func.distinct(Mark.team_id))).where(Mark.criterion_id.in_(criteria), Mark.team_id.in_(teams))) or 0
        )
        submitted = (
            db.scalar(
                select(func.count(func.distinct(AssessorSheet.team_id))).where(
                    AssessorSheet.phase_id == phase.id, AssessorSheet.submitted_at.is_not(None), AssessorSheet.team_id.in_(teams)
                )
            )
            or 0
        )
        attendance = dict(
            db.execute(select(Attendance.status, func.count()).where(Attendance.phase_id == phase.id).group_by(Attendance.status)).all()
        )
        out.append(
            {
                "id": phase.id,
                "phase": phase.name,
                "run": run.name,
                "programme": run.programme,
                "batch": batch.name,
                "department": department.code,
                "state": phase.state,
                "teams": total,
                "marks_started": started,
                "sheet_submitted": submitted,
                "marks": db.scalar(select(func.count()).select_from(Mark).where(Mark.criterion_id.in_(criteria))) or 0,
                "panels": db.scalar(select(func.count()).select_from(Panel).where(Panel.phase_id == phase.id)) or 0,
                "judges": db.scalar(
                    select(func.count(func.distinct(PanelJudge.person_id)))
                    .join(Panel, Panel.id == PanelJudge.panel_id)
                    .where(Panel.phase_id == phase.id)
                )
                or 0,
                "present": attendance.get("present", 0),
                "absent": attendance.get("absent", 0),
                "published_at": phase.published_at,
            }
        )
    return out


def _registration(db: Session, department_id: int | None) -> dict[str, Any]:
    now = datetime.now(UTC)
    runs = select(ProgrammeRun.id).join(Batch, Batch.id == ProgrammeRun.batch_id).where(*_where(Batch.department_id, department_id))
    return {
        "pending_accounts": db.scalar(
            select(func.count())
            .select_from(StudentRegistration)
            .where(StudentRegistration.status == "pending", *_where(StudentRegistration.department_id, department_id))
        )
        or 0,
        "team_requests_waiting": db.scalar(
            select(func.count()).select_from(TeamRequest).where(TeamRequest.status == "submitted", TeamRequest.programme_run_id.in_(runs))
        )
        or 0,
        "team_requests_forming": db.scalar(
            select(func.count()).select_from(TeamRequest).where(TeamRequest.status == "open", TeamRequest.programme_run_id.in_(runs))
        )
        or 0,
        "open_windows": db.scalar(
            select(func.count())
            .select_from(RegistrationWindow)
            .where(RegistrationWindow.opens_at <= now, RegistrationWindow.closes_at > now, RegistrationWindow.programme_run_id.in_(runs))
        )
        or 0,
    }


def _coming_up(db: Session, department_id: int | None, codes: dict[int, str]) -> list[dict[str, Any]]:
    now = datetime.now(UTC)
    events = db.scalars(
        select(Event)
        .where(Event.status == "published", Event.starts_at >= now - timedelta(hours=3), *_where(Event.department_id, department_id))
        .order_by(Event.starts_at)
        .limit(6)
    )
    return [
        {
            "id": e.id,
            "title": e.title,
            "kind": e.kind,
            "starts_at": e.starts_at,
            "department": codes.get(e.department_id, "University") if e.department_id else "University",
        }
        for e in events
    ]


def _bank_all(db: Session, department_id: int | None) -> list[dict[str, Any]]:
    """Project Bank ideas by status, drafts included (the home page shows whether the bank is in use at all)."""
    found = dict(
        db.execute(
            select(BankEntry.status, func.count()).where(*_where(BankEntry.department_id, department_id)).group_by(BankEntry.status)
        ).all()
    )
    return [{"status": status, "count": found.get(status, 0)} for status in ("draft", *BANK_STATUSES)]


def _projects(db: Session, department_id: int | None) -> dict[str, int]:
    """Where each working team's project comes from: a Project Bank idea, the team's own title, or no title yet."""
    live = (Team.status.in_(LIVE), *_where(Team.department_id, department_id))
    from_bank = db.scalar(select(func.count()).select_from(Team).where(*live, Team.bank_entry_id.is_not(None))) or 0
    own_title = (
        db.scalar(select(func.count()).select_from(Team).where(*live, Team.bank_entry_id.is_(None), func.trim(Team.title) != "")) or 0
    )
    no_idea = (*live, Team.bank_entry_id.is_(None))
    untitled = db.scalar(select(func.count()).select_from(Team).where(*no_idea, func.trim(Team.title) == "")) or 0
    return {"from_bank": from_bank, "own_title": own_title, "untitled": untitled}


def overview(db: Session, principal: Principal, department_id: int | None) -> dict[str, Any]:
    """Everything the staff home page charts, besides `dashboard`: people, structure, programmes, where projects come from,
    the Project Bank, assessment progress, registration and what is coming up. Read only, counted from the records now."""
    department_id = kpis._scope(db, principal, department_id)
    codes = {d.id: d.code for d in db.scalars(select(Department))}
    return {
        "department_id": department_id,
        "generated_at": datetime.now(UTC),
        "people": _people(db, department_id, codes),
        "structure": _structure(db, department_id),
        "programmes": _programmes(db, department_id),
        "assessment": _assessment(db, principal, department_id),
        "registration": _registration(db, department_id),
        "coming_up": _coming_up(db, department_id, codes),
        "projects": _projects(db, department_id),
        "bank": _bank_all(db, department_id),
    }

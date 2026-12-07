"""Team requests (docs/plan/07-registration-and-messages.md §3).

A student asks for a team while the run's team registration window is open: they lead it, and name the other members
by roll number. Each invited member accepts or declines in the portal. With everyone accepted and the size within the
run's limits, the leader sends it; a coordinator approves (the team is formed through teams.create, with every check a
team formed by staff gets) or rejects with a reason. Students still never create or change a team themselves.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..imports import sheet
from ..models import (
    Batch,
    Department,
    Person,
    ProgrammeRun,
    RegistrationWindow,
    RoleAssignment,
    Team,
    TeamMember,
    TeamRequest,
    TeamRequestMember,
)
from ..permissions import Principal, Target
from . import audit, notifications
from . import teams as team_service
from .registration import window_open

LIVE = ("open", "submitted")


def _now() -> datetime:
    return datetime.now(UTC)


def _student(db: Session, principal: Principal) -> Person:
    if principal.kind != "student":
        raise ApiError("Only students ask for teams here; staff form teams on the Teams page.", 403, code="forbidden")
    return db.get(Person, principal.person_id)


def _run(db: Session, run_id: uuid.UUID) -> tuple[ProgrammeRun, Batch, Department]:
    run = db.get(ProgrammeRun, run_id)
    if run is None:
        raise ApiError("This programme run was not found.", 404)
    batch = db.get(Batch, run.batch_id)
    return run, batch, db.get(Department, batch.department_id)


def _get(db: Session, request_id: uuid.UUID, lock: bool = False) -> TeamRequest:
    request = db.get(TeamRequest, request_id, with_for_update=lock)
    if request is None:
        raise ApiError("This team request was not found.", 404)
    return request


def _members(db: Session, request_id: uuid.UUID) -> list[tuple[TeamRequestMember, Person]]:
    return list(
        db.execute(
            select(TeamRequestMember, Person)
            .join(Person, Person.id == TeamRequestMember.person_id)
            .where(TeamRequestMember.request_id == request_id)
            .order_by(Person.name)
        ).all()
    )


def _out(db: Session, request: TeamRequest, viewer: uuid.UUID | None = None) -> dict[str, Any]:
    run, batch, department = _run(db, request.programme_run_id)
    members = _members(db, request.id)
    team = db.get(Team, request.team_id) if request.team_id else None
    window = db.scalar(select(RegistrationWindow).where(RegistrationWindow.programme_run_id == run.id, RegistrationWindow.kind == "team"))
    return {
        "id": request.id,
        "run_id": run.id,
        "run": run.name,
        "programme": run.programme,
        "batch": batch.name,
        "department": department.code,
        "team_min": run.team_min,
        "team_max": run.team_max,
        "team_preferred": run.team_preferred,
        "title": request.title,
        "size_exception_reason": request.size_exception_reason,
        "status": request.status,
        "leader_id": request.leader_id,
        "members": [
            {
                "id": person.id,
                "name": person.name,
                "roll_no": person.roll_no,
                "department": db.get(Department, person.department_id).code if person.department_id else None,
                "status": member.status,
                "is_leader": person.id == request.leader_id,
            }
            for member, person in members
        ],
        "submitted_at": request.submitted_at,
        "decided_at": request.decided_at,
        "decision_reason": request.decision_reason,
        "team_id": request.team_id,
        "team_code": team.code if team else None,
        "closes_at": window.closes_at if window else None,
        "i_lead": viewer == request.leader_id,
        "my_status": next((m.status for m, p in members if p.id == viewer), None),
        "created_at": request.created_at,
    }


def _people_by_roll(db: Session, rolls: list[str]) -> list[Person]:
    cleaned = []
    for roll in rolls:
        try:
            cleaned.append(sheet.identifier(roll, "roll number"))
        except sheet.CellError as exc:
            raise ApiError(str(exc), 422) from exc
    if len(set(cleaned)) != len(cleaned):
        raise ApiError("The same roll number is listed twice.", 422)
    found = {
        p.roll_no.upper(): p for p in db.scalars(select(Person).where(func.upper(Person.roll_no).in_(cleaned), Person.kind == "student"))
    }
    missing = [roll for roll in cleaned if roll not in found]
    if missing:
        raise ApiError(
            f"No student account with roll number {', '.join(missing)}. They register first (Sign in → Register).", 422, code="unknown_roll"
        )
    return [found[roll] for roll in cleaned]


def _check_free(db: Session, run: ProgrammeRun, people: list[Person], request_id: uuid.UUID | None = None) -> None:
    """Nobody leads another live request, or has accepted one, in this run."""
    busy = db.execute(
        select(Person.name)
        .join(TeamRequestMember, TeamRequestMember.person_id == Person.id)
        .join(TeamRequest, TeamRequest.id == TeamRequestMember.request_id)
        .where(
            TeamRequestMember.person_id.in_([p.id for p in people]),
            TeamRequestMember.status == "accepted",
            TeamRequest.programme_run_id == run.id,
            TeamRequest.status.in_(LIVE),
            TeamRequest.id != (request_id or uuid.UUID(int=0)),
        )
    ).all()
    if busy:
        raise ApiError(
            "Already in another team request: " + ", ".join(name for (name,) in busy) + ". They withdraw from it first.",
            409,
            code="in_another_request",
        )


def _tell(db: Session, people: list[uuid.UUID], kind: str, key: str, title: str, body: str, skip: uuid.UUID | None = None) -> None:
    notifications.notify(
        db, people, kind=kind, key=key, title=title, body=body, student_link="/team/", staff_link="/staff/registration/", skip=skip
    )


def _coordinators(db: Session, department_id: int, programme: str) -> list[uuid.UUID]:
    """The department admins, and the department's project coordinators for this programme (or for both)."""
    return list(
        set(
            db.scalars(
                select(RoleAssignment.person_id).where(
                    RoleAssignment.role.in_(("dept_admin", "project_coordinator")),
                    RoleAssignment.scope_type == "department",
                    RoleAssignment.scope_id == str(department_id),
                    RoleAssignment.revoked_at.is_(None),
                    RoleAssignment.programme.is_(None) | (RoleAssignment.programme == programme),
                )
            )
        )
    )


# ---------- The student's side ----------


def mine(db: Session, principal: Principal) -> dict[str, Any]:
    """The student's live and recent requests, and the runs they may ask for a team in now."""
    me = _student(db, principal)
    request_ids = db.scalars(
        select(TeamRequestMember.request_id)
        .join(TeamRequest, TeamRequest.id == TeamRequestMember.request_id)
        .where(TeamRequestMember.person_id == me.id)
        .order_by(TeamRequest.created_at.desc())
        .limit(10)
    ).all()
    requests = [_out(db, db.get(TeamRequest, rid), me.id) for rid in request_ids]
    runs = []
    if me.batch_id:
        for run in db.scalars(select(ProgrammeRun).where(ProgrammeRun.batch_id == me.batch_id, ProgrammeRun.status != "closed")):
            window = window_open(db, run.id, "team")
            in_team = db.scalar(
                select(Team.code)
                .join(TeamMember, TeamMember.team_id == Team.id)
                .where(
                    TeamMember.person_id == me.id,
                    TeamMember.programme == run.programme,
                    TeamMember.left_at.is_(None),
                    Team.status.in_(("forming", "active")),
                )
            )
            runs.append(
                {
                    "run_id": run.id,
                    "run": run.name,
                    "programme": run.programme,
                    "team_min": run.team_min,
                    "team_max": run.team_max,
                    "team_preferred": run.team_preferred,
                    "open": window is not None,
                    "closes_at": window.closes_at if window else None,
                    "team_code": in_team,
                }
            )
    return {"requests": requests, "runs": runs}


def create(
    db: Session, principal: Principal, run_id: uuid.UUID, rolls: list[str], title: str, size_exception_reason: str | None
) -> dict[str, Any]:
    me = _student(db, principal)
    permissions.require(principal, "team_request.create", Target(own=True), entity="team_request")
    run, batch, department = _run(db, run_id)
    if me.batch_id is None or db.get(Batch, me.batch_id).admission_year != batch.admission_year:
        raise ApiError(f"{run.name} is for the {batch.admission_year} batch.", 422)
    if me.department_id != department.id:
        raise ApiError(
            f"A team belongs to its leader's department, so a {department.code} student leads a {department.code} team. "
            "Ask a classmate of that department to lead, or ask for a team in your own department.",
            422,
            code="leader_department",
        )
    if window_open(db, run.id, "team") is None:
        raise ApiError(f"Team registration for {run.name} is not open.", 409, code="registration_closed")
    others = _people_by_roll(db, [r for r in rolls if r.strip()])
    if any(p.id == me.id for p in others):
        raise ApiError("You lead the team: list only the other members.", 422)
    people = [me, *others]
    team_service.check_students(db, run, batch, [p.id for p in people])
    if len(people) > run.team_max:
        raise ApiError(f"A {run.programme.title()} Project team has at most {run.team_max} students.", 422)
    _check_free(db, run, [me])
    if db.scalar(
        select(TeamRequest.id).where(TeamRequest.programme_run_id == run.id, TeamRequest.leader_id == me.id, TeamRequest.status.in_(LIVE))
    ):
        raise ApiError("You already lead a team request in this run. Change it or withdraw it.", 409, code="in_another_request")
    request = TeamRequest(
        id=uuid7(),
        programme_run_id=run.id,
        leader_id=me.id,
        title=title.strip(),
        size_exception_reason=(size_exception_reason or "").strip() or None,
        status="open",
    )
    db.add(request)
    db.flush()
    db.add(TeamRequestMember(request_id=request.id, person_id=me.id, status="accepted", responded_at=_now()))
    db.add_all(TeamRequestMember(request_id=request.id, person_id=p.id, status="invited") for p in others)
    db.flush()
    _tell(
        db,
        [p.id for p in others],
        "team_request.invited",
        f"team_request.invited:{request.id}",
        f"{me.name} invited you to their team",
        f"{run.name}. Open My team to accept or decline.",
    )
    audit.record(
        db,
        principal.audit_actor(),
        "team_request.create",
        "team_request",
        request.id,
        after={"run": run.name, "leader": me.name, "invited": [p.name for p in others], "title": request.title},
        department_id=department.id,
    )
    db.commit()
    return _out(db, request, me.id)


def change(
    db: Session, principal: Principal, request_id: uuid.UUID, rolls: list[str], title: str, size_exception_reason: str | None
) -> dict[str, Any]:
    """The leader changes the members or title of an open request. Members kept keep their answer; new ones are invited."""
    me = _student(db, principal)
    request = _get(db, request_id, lock=True)
    if request.leader_id != me.id:
        raise ApiError("Only the team's leader changes the request.", 403, code="forbidden")
    if request.status != "open":
        raise ApiError("This request is no longer open: withdraw it and ask again to change it.", 409)
    run, batch, department = _run(db, request.programme_run_id)
    if window_open(db, run.id, "team") is None:
        raise ApiError(f"Team registration for {run.name} is not open.", 409, code="registration_closed")
    others = _people_by_roll(db, [r for r in rolls if r.strip()])
    if any(p.id == me.id for p in others):
        raise ApiError("You lead the team: list only the other members.", 422)
    team_service.check_students(db, run, batch, [me.id, *(p.id for p in others)])
    if len(others) + 1 > run.team_max:
        raise ApiError(f"A {run.programme.title()} Project team has at most {run.team_max} students.", 422)
    current = {m.person_id: m for m, _ in _members(db, request.id)}
    wanted = {p.id for p in others}
    removed = [pid for pid in current if pid != me.id and pid not in wanted]
    added = [p for p in others if p.id not in current]
    for pid in removed:
        db.delete(current[pid])
    db.add_all(TeamRequestMember(request_id=request.id, person_id=p.id, status="invited") for p in added)
    before = {"title": request.title, "size_exception_reason": request.size_exception_reason}
    request.title = title.strip()
    request.size_exception_reason = (size_exception_reason or "").strip() or None
    db.flush()
    _tell(
        db,
        [p.id for p in added],
        "team_request.invited",
        f"team_request.invited:{request.id}",
        f"{me.name} invited you to their team",
        f"{run.name}. Open My team to accept or decline.",
    )
    audit.record(
        db,
        principal.audit_actor(),
        "team_request.change",
        "team_request",
        request.id,
        before=before | {"removed": [str(pid) for pid in removed]},
        after={"title": request.title, "size_exception_reason": request.size_exception_reason, "invited": [p.name for p in added]},
        department_id=department.id,
    )
    db.commit()
    return _out(db, request, me.id)


def respond(db: Session, principal: Principal, request_id: uuid.UUID, accept: bool) -> dict[str, Any]:
    me = _student(db, principal)
    request = _get(db, request_id, lock=True)
    member = db.get(TeamRequestMember, (request.id, me.id), with_for_update=True)
    if member is None or request.leader_id == me.id:
        raise ApiError("You are not invited to this team.", 403, code="forbidden")
    if request.status != "open":
        raise ApiError("This request is no longer open.", 409)
    run, batch, department = _run(db, request.programme_run_id)
    if accept:
        team_service.check_students(db, run, batch, [me.id])
        _check_free(db, run, [me], request.id)
        if db.scalar(
            select(TeamRequest.id).where(
                TeamRequest.programme_run_id == run.id, TeamRequest.leader_id == me.id, TeamRequest.status.in_(LIVE)
            )
        ):
            raise ApiError(
                "You lead your own team request in this run. Withdraw it first to join this team.", 409, code="in_another_request"
            )
    member.status, member.responded_at = ("accepted" if accept else "declined"), _now()
    db.flush()
    _tell(
        db,
        [request.leader_id],
        "team_request.answered",
        f"team_request.answered:{request.id}:{me.id}:{member.status}",
        f"{me.name} {'accepted' if accept else 'declined'} your team invitation",
        "Open My team: when everyone has accepted, send the request to your coordinator.",
    )
    audit.record(
        db,
        principal.audit_actor(),
        "team_request.accept" if accept else "team_request.decline",
        "team_request",
        request.id,
        after={"member": me.name},
        department_id=department.id,
    )
    db.commit()
    return _out(db, request, me.id)


def submit(db: Session, principal: Principal, request_id: uuid.UUID) -> dict[str, Any]:
    me = _student(db, principal)
    request = _get(db, request_id, lock=True)
    if request.leader_id != me.id:
        raise ApiError("Only the team's leader sends the request.", 403, code="forbidden")
    if request.status != "open":
        raise ApiError("This request is no longer open.", 409)
    run, batch, department = _run(db, request.programme_run_id)
    if window_open(db, run.id, "team") is None:
        raise ApiError(f"Team registration for {run.name} is not open.", 409, code="registration_closed")
    members = _members(db, request.id)
    waiting = [p.name for m, p in members if m.status == "invited"]
    declined = [p.name for m, p in members if m.status == "declined"]
    if declined:
        raise ApiError(f"Remove those who declined first: {', '.join(declined)}.", 409, code="declined")
    if waiting:
        raise ApiError(f"Waiting for {', '.join(waiting)} to accept.", 409, code="waiting")
    size = len(members)
    if size < run.team_min:
        raise ApiError(
            f"A {run.programme.title()} Project team needs at least {run.team_min} students; this one has {size}.", 409, code="too_small"
        )
    team_service.check_size(run, size, request.size_exception_reason)
    team_service.check_students(db, run, batch, [p.id for _, p in members])
    request.status, request.submitted_at = "submitted", _now()
    db.flush()
    _tell(
        db,
        _coordinators(db, department.id, run.programme),
        "team_request.submitted",
        f"team_request.submitted:{request.id}",
        f"Team request from {me.name}",
        f"{run.name}: {size} students. Approve or reject it under Registration.",
    )
    audit.record(
        db, principal.audit_actor(), "team_request.submit", "team_request", request.id, after={"size": size}, department_id=department.id
    )
    db.commit()
    return _out(db, request, me.id)


def withdraw(db: Session, principal: Principal, request_id: uuid.UUID) -> dict[str, Any]:
    me = _student(db, principal)
    request = _get(db, request_id, lock=True)
    if request.leader_id != me.id:
        raise ApiError("Only the team's leader withdraws the request; a member declines instead.", 403, code="forbidden")
    if request.status not in LIVE:
        raise ApiError("This request is already closed.", 409)
    _, _, department = _run(db, request.programme_run_id)
    request.status = "withdrawn"
    db.flush()
    _tell(
        db,
        [m.person_id for m, _ in _members(db, request.id)],
        "team_request.withdrawn",
        f"team_request.withdrawn:{request.id}",
        f"{me.name} withdrew their team request",
        "You are free to join or ask for another team.",
        skip=me.id,
    )
    audit.record(db, principal.audit_actor(), "team_request.withdraw", "team_request", request.id, department_id=department.id)
    db.commit()
    return _out(db, request, me.id)


# ---------- Staff ----------


def queue(db: Session, principal: Principal, run_id: uuid.UUID | None = None, status: str = "submitted") -> list[dict[str, Any]]:
    permissions.require_any(principal, "team_request.decide")
    scope = permissions.scope_filter(principal, "team_request.decide", department=Batch.department_id, programme=ProgrammeRun.programme)
    query = (
        select(TeamRequest)
        .join(ProgrammeRun, ProgrammeRun.id == TeamRequest.programme_run_id)
        .join(Batch, Batch.id == ProgrammeRun.batch_id)
        .where(scope)
        .order_by(TeamRequest.submitted_at.nulls_last(), TeamRequest.created_at)
    )
    if status != "all":
        query = query.where(TeamRequest.status == status)
    if run_id is not None:
        query = query.where(TeamRequest.programme_run_id == run_id)
    return [_out(db, request) for request in db.scalars(query.limit(500))]


def pending_count(db: Session, principal: Principal) -> int:
    if not permissions.has_any(principal, "team_request.decide"):
        return 0
    return len(queue(db, principal))


def _decide_target(db: Session, request: TeamRequest) -> tuple[ProgrammeRun, Batch, Department, Target]:
    run, batch, department = _run(db, request.programme_run_id)
    return run, batch, department, Target(department_id=department.id, programme=run.programme)


def approve(db: Session, principal: Principal, request_id: uuid.UUID, committee_id: uuid.UUID | None = None) -> dict[str, Any]:
    request = _get(db, request_id, lock=True)
    run, _, department, target = _decide_target(db, request)
    grant = permissions.require(principal, "team_request.decide", target, entity="team_request")
    if request.status != "submitted":
        raise ApiError("Only a request sent by its leader is approved.", 409)
    members = [p.id for m, p in _members(db, request.id) if m.status == "accepted"]
    team = team_service.create(
        db,
        principal,
        run_id=run.id,
        members=members,
        leader_id=request.leader_id,
        committee_id=committee_id,
        size_exception_reason=request.size_exception_reason,
        commit=False,
    )
    if request.title:
        team.title = request.title
    request.status, request.decided_by, request.decided_at, request.team_id = "approved", principal.person_id, _now(), team.id
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "team_request.approve",
        "team_request",
        request.id,
        after={"team": team.code, "title": team.title},
        team_id=team.id,
        department_id=department.id,
    )
    db.commit()
    return _out(db, request)


def reject(db: Session, principal: Principal, request_id: uuid.UUID, reason: str) -> dict[str, Any]:
    request = _get(db, request_id, lock=True)
    run, _, department, target = _decide_target(db, request)
    grant = permissions.require(principal, "team_request.decide", target, entity="team_request")
    if request.status != "submitted":
        raise ApiError("Only a request sent by its leader is rejected.", 409)
    if len(reason.strip()) < 10:
        raise ApiError("Say why, so the team can correct it (at least 10 characters).", 422, code="reason_required")
    request.status, request.decided_by, request.decided_at, request.decision_reason = (
        "rejected",
        principal.person_id,
        _now(),
        reason.strip(),
    )
    db.flush()
    _tell(
        db,
        [m.person_id for m, _ in _members(db, request.id)],
        "team_request.rejected",
        f"team_request.rejected:{request.id}",
        "Your team request was not approved",
        f"{run.name}: {reason.strip()}",
    )
    audit.record(
        db,
        principal.audit_actor(grant),
        "team_request.reject",
        "team_request",
        request.id,
        reason=reason.strip(),
        department_id=department.id,
    )
    db.commit()
    return _out(db, request)

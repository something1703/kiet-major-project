"""Change requests and penalties (Phase 2 step 7; Major Project Policy §7.3, §15.3; policy-rules §1.6).

Students cannot change their team; they ask. A request names what should change (project, title, members or mentor) and
why (step 1, at least 30 characters). Then, in order:
  Major: 2 supervisor recommends · 3 coordinator or HOD recommends · 4 the competent authority approves
         (setting change_request.final_approver_role, default the Dean, C8).
  Mini:  2 the steering committee recommends · 3 the final approver (setting change_request.mini_final_role).
Any step may reject, with a remark. At the final approval the penalty is fixed from the semester the batch is in that
day and the penalty rules, if the run's switch for that kind of change is on; the final approver may exempt it with a
reason (circumstances beyond the students' control). An admin then applies the change, which creates the penalty.
The penalty the students would get is shown before they send the request and to every approver.
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..db import violated_constraint
from ..errors import ApiError
from ..ids import uuid7
from ..models import (
    BankEntry,
    Batch,
    ChangeRequest,
    ChangeRequestStep,
    Penalty,
    Person,
    ProgrammeRun,
    RoleAssignment,
    Team,
    TeamMember,
    TeamMentor,
)
from ..permissions import Grant, Principal, Target
from . import audit, notifications, programmes, teams
from . import settings as app_settings

APPLIES_TO = {"project": "project", "title": "title", "members": "members", "mentor": None}
ROLE_WORDS = {
    "supervisor": "Supervisor",
    "committee": "Steering committee",
    "coordinator": "Project coordinator or HOD",
    "dean": "Dean",
    "super_admin": "Super admin",
}
# Which role grants may decide a step that names each role.
STEP_GRANTS = {
    "supervisor": ("mentor",),
    "committee": ("committee_member",),
    "coordinator": ("project_coordinator", "dept_admin"),
    "dean": ("dean",),
    "super_admin": ("super_admin",),
}


# ---------- The chain and the penalty ----------


def chain(db: Session, programme: str) -> list[str]:
    if programme == "major":
        return ["supervisor", "coordinator", app_settings.value(db, "change_request.final_approver_role") or "dean"]
    return ["committee", app_settings.value(db, "change_request.mini_final_role") or "coordinator"]


def penalty_for(db: Session, team: Team, kind: str, on: date | None = None) -> dict[str, Any]:
    """What the penalty would be if the change were approved on that day (today by default)."""
    run = db.get(ProgrammeRun, team.programme_run_id)
    batch = db.get(Batch, run.batch_id)
    semester = programmes.semester_of(batch.admission_year, on or date.today())
    applies_to = APPLIES_TO[kind]
    switch = applies_to is not None and (run.penalty_members_on if applies_to == "members" else run.penalty_project_on)
    percent = programmes.penalty_percent(db, team.programme, semester, applies_to) if switch and applies_to else None
    return {"semester": semester, "percent": percent, "switch_on": bool(switch)}


# ---------- Who decides ----------


def _team_target(db: Session, team: Team, *, own: bool = False) -> Target:
    return Target(
        department_id=team.department_id,
        programme=team.programme,
        team_ids=frozenset({str(team.id)}),
        committee_ids=frozenset({str(team.committee_id)}) if team.committee_id else frozenset(),
        own=own,
    )


def _deciding_grant(db: Session, principal: Principal, team: Team, role: str) -> Grant | None:
    """The principal's grant for a step naming `role`; a super admin may decide any step."""
    grants = permissions.covering_grants(principal, "change_request.decide", _team_target(db, team))
    for grant in grants:
        if grant.role == "super_admin":
            return grant
        if grant.role in STEP_GRANTS[role]:
            if role == "supervisor":
                # The supervisor, not a co-supervisor (§7.3 "supervisor recommendation").
                is_supervisor = db.scalar(
                    select(
                        exists().where(
                            TeamMentor.team_id == team.id,
                            TeamMentor.person_id == principal.person_id,
                            TeamMentor.kind == "supervisor",
                            TeamMentor.to_at.is_(None),
                        )
                    )
                )
                if not is_supervisor:
                    continue
            return grant
    return None


def step_holders(db: Session, team: Team, role: str) -> list[uuid.UUID]:
    """Who to tell that a step is theirs."""
    if role == "supervisor":
        return list(
            db.scalars(
                select(TeamMentor.person_id).where(
                    TeamMentor.team_id == team.id, TeamMentor.kind == "supervisor", TeamMentor.to_at.is_(None)
                )
            )
        )
    if role == "committee":
        return notifications.holders(db, "committee_member", "committee", team.committee_id) if team.committee_id else []
    if role == "super_admin":
        return list(
            db.scalars(select(RoleAssignment.person_id).where(RoleAssignment.role == "super_admin", RoleAssignment.revoked_at.is_(None)))
        )
    people: list[uuid.UUID] = []
    for grant_role in STEP_GRANTS[role]:
        people += list(
            db.scalars(
                select(RoleAssignment.person_id).where(
                    RoleAssignment.role == grant_role,
                    RoleAssignment.scope_type == "department",
                    RoleAssignment.scope_id == str(team.department_id),
                    RoleAssignment.revoked_at.is_(None),
                    (RoleAssignment.programme.is_(None)) | (RoleAssignment.programme == team.programme),
                )
            )
        )
    return people


def _appliers(db: Session, team: Team) -> list[uuid.UUID]:
    return step_holders(db, team, "coordinator")


def _members(db: Session, team_id: uuid.UUID) -> list[uuid.UUID]:
    return list(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team_id, TeamMember.left_at.is_(None))))


def _is_member(db: Session, principal: Principal, team: Team) -> bool:
    return bool(
        db.scalar(
            select(exists().where(TeamMember.team_id == team.id, TeamMember.person_id == principal.person_id, TeamMember.left_at.is_(None)))
        )
    )


# ---------- Raising ----------


def _check_payload(db: Session, team: Team, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    """The change, checked now (and again when it is applied), with names for the people reading it."""
    run = db.get(ProgrammeRun, team.programme_run_id)
    if kind == "project":
        # By id from the catalogue, or by the code the coordinator gave the students (they may not browse the bank).
        code = str(payload.get("bank_code") or "").strip().upper()
        if code:
            entry = db.scalar(select(BankEntry).where(BankEntry.code == code))
        else:
            try:
                entry = db.get(BankEntry, uuid.UUID(str(payload.get("bank_entry_id"))))
            except ValueError as exc:
                raise ApiError("Give the Project Bank code of the idea you want instead.", 422) from exc
        if entry is None or entry.status != "approved" or entry.programme != team.programme:
            raise ApiError("Choose an approved idea of your programme from the Project Bank.", 422)
        if entry.department_id != team.department_id and team.department_id not in (entry.participating_departments or []):
            raise ApiError("That idea belongs to another department.", 422)
        if entry.id == team.bank_entry_id:
            raise ApiError("That is already your project.", 422)
        if teams.capacity_used(db, entry.id, run.id) >= entry.max_teams:
            raise ApiError(f"{entry.code} is already taken.", 409, code="full")
        return {"bank_entry_id": str(entry.id), "code": entry.code, "title": entry.title, "from": team.title}
    if kind == "title":
        title = str(payload.get("title") or "").strip()
        if not 5 <= len(title) <= 300:
            raise ApiError("Give the new title (5 to 300 characters).", 422)
        if title == team.title:
            raise ApiError("That is already the title.", 422)
        return {"title": title, "from": team.title}
    if kind == "members":
        current = {
            m.person_id: m for m in db.scalars(select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None)))
        }
        remove = [uuid.UUID(str(person_id)) for person_id in payload.get("remove") or []]
        if any(person_id not in current for person_id in remove):
            raise ApiError("Only current members can leave the team.", 422)
        rolls = [str(roll).strip().upper() for roll in payload.get("add_rolls") or [] if str(roll).strip()]
        add = list(db.scalars(select(Person).where(func.upper(Person.roll_no).in_(rolls)))) if rolls else []
        if len(add) != len(set(rolls)):
            raise ApiError("One of the roll numbers is not a student in the portal.", 422)
        if not remove and not add:
            raise ApiError("Say who joins or who leaves.", 422)
        if add:
            teams.check_students(db, run, db.get(Batch, run.batch_id), [person.id for person in add], team.id)
        size = len(current) - len(remove) + len(add)
        if size < 1 or size > run.team_max:
            raise ApiError(f"The team would have {size} students; it may have 1 to {run.team_max}.", 422)
        names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_(remove))).all())
        return {
            "add": [str(person.id) for person in add],
            "add_names": [person.name for person in add],
            "remove": [str(person_id) for person_id in remove],
            "remove_names": [names[person_id] for person_id in remove],
        }
    if kind == "mentor":
        try:
            person = db.get(Person, uuid.UUID(str(payload.get("person_id"))))
        except ValueError:
            person = None
        if person is None or person.kind != "faculty" or not person.active:
            raise ApiError("Choose an active faculty member as the new supervisor.", 422)
        current = db.scalar(
            select(TeamMentor.person_id).where(TeamMentor.team_id == team.id, TeamMentor.kind == "supervisor", TeamMentor.to_at.is_(None))
        )
        if current == person.id:
            raise ApiError(f"{person.name} already supervises the team.", 422)
        return {"person_id": str(person.id), "name": person.name}
    raise ApiError("Unknown kind of change.", 422)


def raise_request(db: Session, principal: Principal, team_id: uuid.UUID, kind: str, payload: dict[str, Any], reason: str) -> ChangeRequest:
    team = teams.get_visible(db, principal, team_id, lock=True)
    grant = permissions.require(
        principal, "change_request.raise", _team_target(db, team, own=_is_member(db, principal, team)), entity=str(team.id)
    )
    if team.status not in ("forming", "active"):
        raise ApiError("This team is not running any more.", 409)
    if kind == "project" and team.bank_entry_id is None:
        raise ApiError("Your team has no project yet: your department allocates one.", 409)
    checked = _check_payload(db, team, kind, payload)
    request = ChangeRequest(
        id=uuid7(), team_id=team.id, kind=kind, payload=checked, reason=reason, requested_by=principal.person_id, status="pending"
    )
    db.add(request)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if violated_constraint(exc) == "uq_change_request_open":
            raise ApiError("Your team already has an open request of this kind. Wait for its decision or withdraw it.", 409) from exc
        raise
    roles = chain(db, team.programme)
    db.add_all(
        ChangeRequestStep(id=uuid7(), request_id=request.id, step_no=number, required_role=role)
        for number, role in enumerate(roles, start=2)
    )
    db.flush()
    _tell(
        db,
        principal,
        request,
        team,
        step_holders(db, team, roles[0]),
        "change_request.decide",
        f"{team.code} asks for a change: your decision",
        reason,
    )
    _log(db, principal, grant, request, team, "change_request.raise", {}, {"kind": kind, **checked}, reason)
    db.commit()
    return request


# ---------- Deciding ----------


def _current(db: Session, request: ChangeRequest) -> tuple[ChangeRequestStep | None, list[ChangeRequestStep]]:
    steps = list(
        db.scalars(select(ChangeRequestStep).where(ChangeRequestStep.request_id == request.id).order_by(ChangeRequestStep.step_no))
    )
    return next((step for step in steps if step.decision is None), None), steps


def _load(db: Session, principal: Principal, request_id: uuid.UUID) -> tuple[ChangeRequest, Team]:
    request = db.get(ChangeRequest, request_id, with_for_update=True)
    if request is None:
        raise ApiError("This change request was not found.", 404)
    team = teams.get_visible(db, principal, request.team_id, lock=True)
    return request, team


def decide(
    db: Session,
    principal: Principal,
    request_id: uuid.UUID,
    decision: str,
    remark: str | None,
    exempt: bool = False,
    exemption_reason: str | None = None,
) -> ChangeRequest:
    request, team = _load(db, principal, request_id)
    if request.status != "pending":
        raise ApiError(f"This request is {request.status}; there is nothing to decide.", 409)
    step, steps = _current(db, request)
    assert step is not None
    grant = _deciding_grant(db, principal, team, step.required_role)
    if grant is None:
        raise ApiError(f"This step is for the {ROLE_WORDS[step.required_role].lower()}.", 403, code="not_your_step")
    if request.requested_by == principal.person_id:
        raise ApiError("Someone else decides a request you raised.", 403)
    final = step is steps[-1]
    allowed = ("approve", "reject") if final else ("recommend", "reject")
    if decision not in allowed:
        raise ApiError(f"At this step you can {' or '.join(allowed)}.", 422)
    remark = (remark or "").strip() or None
    if decision == "reject" and (remark is None or len(remark) < 10):
        raise ApiError("Write a remark of at least 10 characters. Every member reads it.", 422)
    if exempt and not final:
        raise ApiError("Only the final approval can exempt the penalty.", 422)
    if exempt:
        permissions.require(principal, "penalties.waive", _team_target(db, team), entity=str(team.id))
        if not exemption_reason or len(exemption_reason.strip()) < 10:
            raise ApiError("Say why the students are exempted (circumstances beyond their control), in at least 10 characters.", 422)
    now = datetime.now(UTC)
    step.decided_by, step.decision, step.remark, step.decided_at = principal.person_id, decision, remark, now
    before = {"status": request.status}
    members = _members(db, team.id)
    if decision == "reject":
        request.status = "rejected"
        _tell(
            db,
            principal,
            request,
            team,
            members,
            "change_request.rejected",
            f"Your change request was rejected ({team.code})",
            remark or "",
        )
    elif final:
        penalty = penalty_for(db, team, request.kind)
        request.status = "approved"
        request.semester_at_decision = penalty["semester"]
        request.penalty_percent = None if exempt else penalty["percent"]
        request.exempted = bool(exempt)
        request.exemption_reason = exemption_reason.strip() if exempt and exemption_reason else None
        words = f" A penalty of {penalty['percent']}% applies." if request.penalty_percent else ""
        _tell(
            db,
            principal,
            request,
            team,
            members,
            "change_request.approved",
            f"Your change request was approved ({team.code})",
            (remark or "") + words,
        )
        _tell(
            db,
            principal,
            request,
            team,
            _appliers(db, team),
            "change_request.apply",
            f"Apply the approved change for {team.code}",
            request.reason,
        )
    else:
        upcoming = next(s for s in steps if s.step_no == step.step_no + 1)
        _tell(
            db,
            principal,
            request,
            team,
            step_holders(db, team, upcoming.required_role),
            "change_request.decide",
            f"{team.code} asks for a change: your decision",
            request.reason,
        )
    db.flush()
    _log(
        db,
        principal,
        grant,
        request,
        team,
        f"change_request.{decision}",
        before,
        {"status": request.status, "step": step.step_no, "penalty_percent": request.penalty_percent, "exempted": request.exempted},
        remark or exemption_reason,
    )
    db.commit()
    return request


def withdraw(db: Session, principal: Principal, request_id: uuid.UUID) -> ChangeRequest:
    request, team = _load(db, principal, request_id)
    grant = permissions.require(
        principal, "change_request.raise", _team_target(db, team, own=_is_member(db, principal, team)), entity=str(team.id)
    )
    if request.status != "pending":
        raise ApiError("Only a request still being decided can be withdrawn.", 409)
    request.status = "withdrawn"
    db.flush()
    _log(db, principal, grant, request, team, "change_request.withdraw", {"status": "pending"}, {"status": "withdrawn"}, None)
    db.commit()
    return request


# ---------- Applying ----------


def apply(db: Session, principal: Principal, request_id: uuid.UUID) -> ChangeRequest:
    """The change itself, its penalty and the notifications, in one transaction."""
    request, team = _load(db, principal, request_id)
    grant = permissions.require(principal, "change_request.apply", _team_target(db, team), entity=str(team.id))
    if request.status != "approved":
        raise ApiError("Only an approved request can be applied.", 409)
    payload = request.payload
    reason = f"Change request approved ({request.kind}): {request.reason}"[:2000]
    before_members = _members(db, team.id)
    match request.kind:
        case "project":
            teams.allocate(
                db, principal, team.id, uuid.UUID(payload["bank_entry_id"]), reason=reason, justification=request.reason, commit=False
            )
        case "title":
            teams.change(db, principal, team.id, {"title": payload["title"]}, reason, commit=False)
        case "members":
            run = db.get(ProgrammeRun, team.programme_run_id)
            final_size = len(before_members) + len(payload["add"]) - len(payload["remove"])
            # A Mini team above its preferred size: the approved request is the special case's reason.
            larger = team.programme == "mini" and run.team_preferred is not None and final_size > run.team_preferred
            for person_id in payload["remove"]:
                teams.remove_member(db, principal, team.id, uuid.UUID(person_id), reason, commit=False)
            for person_id in payload["add"]:
                teams.add_member(
                    db,
                    principal,
                    team.id,
                    uuid.UUID(person_id),
                    reason,
                    size_exception_reason=request.reason if larger else None,
                    commit=False,
                )
        case "mentor":
            teams.assign_mentor(db, principal, team.id, uuid.UUID(payload["person_id"]), "supervisor", None, reason, commit=False)
    if request.penalty_percent:
        db.add(Penalty(id=uuid7(), team_id=team.id, change_request_id=request.id, percent=request.penalty_percent, base="major_phase1"))
    request.status, request.applied_by, request.applied_at = "applied", principal.person_id, datetime.now(UTC)
    db.flush()
    everyone = (
        set(before_members)
        | set(_members(db, team.id))
        | set(db.scalars(select(TeamMentor.person_id).where(TeamMentor.team_id == team.id, TeamMentor.to_at.is_(None))))
    )
    penalty_words = f" A penalty of {request.penalty_percent}% of the Phase I marks applies." if request.penalty_percent else ""
    _tell(
        db,
        principal,
        request,
        team,
        list(everyone),
        "change_request.applied",
        f"The approved change for {team.code} is now in place",
        request.reason + penalty_words,
    )
    _log(
        db,
        principal,
        grant,
        request,
        team,
        "change_request.apply",
        {"status": "approved"},
        {"status": "applied", "penalty_percent": request.penalty_percent},
        None,
    )
    db.commit()
    return request


def waive(db: Session, principal: Principal, penalty_id: uuid.UUID, reason: str) -> Penalty:
    penalty = db.get(Penalty, penalty_id, with_for_update=True)
    if penalty is None:
        raise ApiError("This penalty was not found.", 404)
    team = teams.get_visible(db, principal, penalty.team_id)
    grant = permissions.require(principal, "penalties.waive", _team_target(db, team), entity=str(team.id))
    if not penalty.active:
        raise ApiError("This penalty is already waived.", 409)
    penalty.active, penalty.waived_by, penalty.waived_reason, penalty.waived_at = False, principal.person_id, reason, datetime.now(UTC)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "penalty.waive",
        "penalty",
        penalty.id,
        before={"active": True, "percent": penalty.percent},
        after={"active": False},
        reason=reason,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return penalty


# ---------- Reading ----------


def for_team(db: Session, principal: Principal, team_id: uuid.UUID) -> dict[str, Any]:
    team = teams.get_visible(db, principal, team_id)
    requests = list(db.scalars(select(ChangeRequest).where(ChangeRequest.team_id == team.id).order_by(ChangeRequest.created_at.desc())))
    penalties = list(db.scalars(select(Penalty).where(Penalty.team_id == team.id).order_by(Penalty.created_at)))
    can_raise = permissions.can(principal, "change_request.raise", _team_target(db, team, own=_is_member(db, principal, team)))
    return {
        "requests": [describe(db, principal, request, team) for request in requests],
        "penalties": [
            {
                "id": p.id,
                "percent": p.percent,
                "active": p.active,
                "change_request_id": p.change_request_id,
                "waived_reason": p.waived_reason,
                "created_at": p.created_at,
            }
            for p in penalties
        ],
        "can_raise": can_raise and team.status in ("forming", "active"),
        "penalty_preview": {kind: penalty_for(db, team, kind) for kind in APPLIES_TO},
        "can_waive": permissions.can(principal, "penalties.waive", _team_target(db, team)),
    }


def describe(db: Session, principal: Principal, request: ChangeRequest, team: Team) -> dict[str, Any]:
    current, steps = _current(db, request)
    people = {request.requested_by, request.applied_by, *(step.decided_by for step in steps)}
    names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_({p for p in people if p}))).all())
    may_decide = (
        request.status == "pending"
        and current is not None
        and request.requested_by != principal.person_id
        and principal.kind != "student"
        and _deciding_grant(db, principal, team, current.required_role) is not None
    )
    return {
        "id": request.id,
        "team_id": team.id,
        "team_code": team.code,
        "kind": request.kind,
        "payload": request.payload,
        "reason": request.reason,
        "requested_by": names.get(request.requested_by),
        "status": request.status,
        "created_at": request.created_at,
        "steps": [
            {
                "step_no": step.step_no,
                "role": ROLE_WORDS[step.required_role],
                "decided_by": names.get(step.decided_by) if step.decided_by else None,
                "decision": step.decision,
                "remark": step.remark,
                "decided_at": step.decided_at,
                "current": current is not None and step.id == current.id and request.status == "pending",
            }
            for step in steps
        ],
        "semester_at_decision": request.semester_at_decision,
        "penalty_percent": request.penalty_percent,
        "penalty_if_approved_today": penalty_for(db, team, request.kind)["percent"] if request.status == "pending" else None,
        "exempted": request.exempted,
        "exemption_reason": request.exemption_reason,
        "applied_by": names.get(request.applied_by) if request.applied_by else None,
        "applied_at": request.applied_at,
        "can_decide": may_decide,
        "decisions": (["approve", "reject"] if current is steps[-1] else ["recommend", "reject"]) if may_decide and current else [],
        "can_exempt": bool(may_decide and current is steps[-1] and permissions.can(principal, "penalties.waive", _team_target(db, team))),
        "can_apply": request.status == "approved" and permissions.can(principal, "change_request.apply", _team_target(db, team)),
        "can_withdraw": request.status == "pending" and request.requested_by == principal.person_id,
    }


def waiting_for(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """Requests whose current step is the reader's, and approved ones the reader may apply."""
    if principal.kind == "student":
        return []
    rows = db.execute(
        select(ChangeRequest, Team)
        .join(Team, Team.id == ChangeRequest.team_id)
        .where(ChangeRequest.status.in_(("pending", "approved")), teams.visible_to(principal))
        .order_by(ChangeRequest.created_at)
    ).all()
    out = []
    for request, team in rows:
        described = describe(db, principal, request, team)
        if described["can_decide"] or described["can_apply"]:
            out.append(described)
    return out


# ---------- Helpers ----------


def _tell(
    db: Session, principal: Principal, request: ChangeRequest, team: Team, people: list[uuid.UUID], kind: str, title: str, body: str
) -> None:
    notifications.notify(
        db,
        people,
        kind=kind,
        key=f"{kind}:{request.id}:{datetime.now(UTC).isoformat()}",
        title=title,
        body=body,
        student_link=f"/team/?id={team.id}#changes",
        staff_link=f"/staff/team/?id={team.id}#changes",
        skip=principal.person_id,
    )


def _log(
    db: Session,
    principal: Principal,
    grant: Grant,
    request: ChangeRequest,
    team: Team,
    action: str,
    before: dict,
    after: dict,
    reason: str | None,
) -> None:
    audit.record(
        db,
        principal.audit_actor(grant),
        action,
        "change_request",
        request.id,
        before=before,
        after=after,
        reason=reason,
        team_id=team.id,
        department_id=team.department_id,
    )


def penalty_total(db: Session, team_id: uuid.UUID) -> Decimal:
    """Sum of the team's active penalties (results subtract it from the Phase I total, Phase 4)."""
    return db.scalar(select(func.coalesce(func.sum(Penalty.percent), 0)).where(Penalty.team_id == team_id, Penalty.active)) or Decimal(0)

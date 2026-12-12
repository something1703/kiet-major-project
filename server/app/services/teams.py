"""Teams and formation (Phase 2 step 4; policy-rules §1.3, §1.5, Mini guidelines §1).

Admins and coordinators form teams; students never create or change them (only change requests, step 7). A team belongs
to the programme run of its owning department's batch; its members are students of that admission year, from any
department (§6.7 "inter-departmental": the team is then interdisciplinary of type inter_dept_students, claimed
automatically and confirmed by a coordinator like the other types). One active team per student per programme is also a
database rule (uq_team_member_active).

Every change after a team is created needs a reason (CLAUDE.md), kept in the activity log with the team's id, so the team
page can show its whole history.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import ColumnElement, Integer, and_, cast, delete, exists, func, or_, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..db import violated_constraint
from ..errors import ApiError
from ..ids import uuid7
from ..models import (
    AuditLog,
    BankEntry,
    BankPreference,
    Batch,
    Committee,
    Department,
    Person,
    ProgrammeRun,
    ProgressEntry,
    Proposal,
    Rejection,
    RoleAssignment,
    Section,
    SimilarityOverride,
    Team,
    TeamMember,
    TeamMentor,
)
from ..permissions import Grant, Principal, Target
from . import audit, notifications
from . import settings as app_settings
from .bank import similarity_threshold

LIVE = ("forming", "active")


def academic_year(on: date) -> int:
    """2026 for anything from July 2026 to June 2027."""
    return on.year if on.month >= 7 else on.year - 1


# ---------- Scope ----------


def member_sections(db: Session, team_id: uuid.UUID) -> list[str]:
    return [
        str(section_id)
        for section_id in db.scalars(
            select(Person.section_id)
            .join(TeamMember, TeamMember.person_id == Person.id)
            .where(TeamMember.team_id == team_id, TeamMember.left_at.is_(None), Person.section_id.is_not(None))
            .distinct()
        )
    ]


def targets(db: Session, team: Team, own: bool = False) -> list[Target]:
    """The team as permission targets: one per member section, so a class coordinator of any of them is covered. `own`:
    the principal is one of its students (the OWN reach)."""
    committees = frozenset({str(team.committee_id)}) if team.committee_id else frozenset()
    base = dict(
        department_id=team.department_id, programme=team.programme, team_ids=frozenset({str(team.id)}), committee_ids=committees, own=own
    )
    return [Target(**base, section_id=section) for section in member_sections(db, team.id)] or [Target(**base)]


def is_member(db: Session, principal: Principal, team: Team) -> bool:
    return bool(
        db.scalar(
            select(exists().where(TeamMember.team_id == team.id, TeamMember.person_id == principal.person_id, TeamMember.left_at.is_(None)))
        )
    )


def granting(db: Session, principal: Principal, action: str, team: Team) -> Grant | None:
    own = principal.kind == "student" and is_member(db, principal, team)
    for target in targets(db, team, own):
        grant = permissions.granting(principal, action, target)
        if grant is not None:
            return grant
    return None


def require(db: Session, principal: Principal, action: str, team: Team) -> Grant:
    grant = granting(db, principal, action, team)
    if grant is None:
        permissions.require(
            principal, action, targets(db, team, principal.kind == "student" and is_member(db, principal, team))[0], entity=str(team.id)
        )
    assert grant is not None
    return grant


def _is_member(principal: Principal) -> ColumnElement[bool]:
    return exists().where(TeamMember.team_id == Team.id, TeamMember.person_id == principal.person_id, TeamMember.left_at.is_(None))


def _section_condition(scope_id: str) -> ColumnElement[bool]:
    return exists().where(
        TeamMember.team_id == Team.id,
        TeamMember.left_at.is_(None),
        TeamMember.person_id == Person.id,
        Person.section_id == uuid.UUID(scope_id),
    )


def visible_to(principal: Principal) -> ColumnElement[bool]:
    if principal.kind == "student":
        # Their own teams, including ones they have left (the history is theirs too).
        return exists().where(TeamMember.team_id == Team.id, TeamMember.person_id == principal.person_id)
    return permissions.scope_filter(
        principal,
        "teams.view",
        department=Team.department_id,
        programme=Team.programme,
        extra={
            "team": lambda scope_id: Team.id == uuid.UUID(scope_id),
            "committee": lambda scope_id: Team.committee_id == uuid.UUID(scope_id),
            "section": _section_condition,
        },
    )


def get_visible(db: Session, principal: Principal, team_id: uuid.UUID, *, lock: bool = False) -> Team:
    query = select(Team).where(Team.id == team_id, visible_to(principal))
    team = db.scalar(query.with_for_update(of=Team) if lock else query)
    if team is None:
        raise ApiError("This team was not found.", 404)
    return team


# ---------- Checks ----------


def _run(db: Session, run_id: uuid.UUID) -> tuple[ProgrammeRun, Batch]:
    run = db.get(ProgrammeRun, run_id)
    if run is None:
        raise ApiError("This programme run was not found.", 422)
    if run.status == "closed":
        raise ApiError(f"{run.name} is closed: its teams can no longer change.", 409)
    return run, db.get(Batch, run.batch_id)


def check_students(
    db: Session, run: ProgrammeRun, batch: Batch, person_ids: list[uuid.UUID], team_id: uuid.UUID | None = None
) -> list[Person]:
    """Students of the run's admission year, active, not in another live team of this programme."""
    if len(set(person_ids)) != len(person_ids):
        raise ApiError("The same student is listed twice.", 422)
    people = {person.id: person for person in db.scalars(select(Person).where(Person.id.in_(person_ids)))}
    years = dict(
        db.execute(select(Batch.id, Batch.admission_year).where(Batch.id.in_({p.batch_id for p in people.values() if p.batch_id}))).all()
    )
    problems = []
    for person_id in person_ids:
        person = people.get(person_id)
        if person is None or person.kind != "student":
            problems.append("someone who is not a student in the portal")
        elif not person.active:
            problems.append(f"{person.name} (no longer active)")
        elif years.get(person.batch_id) != batch.admission_year:
            problems.append(f"{person.name} (not of the {batch.admission_year} batch)")
    if problems:
        raise ApiError("These can't be in this team: " + "; ".join(problems) + ".", 422)
    taken = db.execute(
        select(Person.name, Team.code)
        .join(TeamMember, TeamMember.person_id == Person.id)
        .join(Team, Team.id == TeamMember.team_id)
        .where(
            TeamMember.person_id.in_(person_ids),
            TeamMember.programme == run.programme,
            TeamMember.left_at.is_(None),
            Team.id != (team_id or uuid.UUID(int=0)),
        )
    ).all()
    if taken:
        raise ApiError("Already in a team: " + "; ".join(f"{name} ({code})" for name, code in taken) + ".", 409, code="in_another_team")
    return [people[person_id] for person_id in person_ids]


def check_size(run: ProgrammeRun, size: int, exception_reason: str | None) -> None:
    if size > run.team_max:
        raise ApiError(f"A {run.programme.title()} Project team has at most {run.team_max} students.", 422)
    if run.programme == "mini" and run.team_preferred and size > run.team_preferred and not exception_reason:
        raise ApiError(
            f"Mini Project teams are {run.team_preferred} students; {size} only in special cases. Give the reason.",
            422,
            code="size_reason",
        )


def _committee(db: Session, team_department: int, programme: str, committee_id: uuid.UUID | None) -> Committee | None:
    if committee_id is None:
        return None
    committee = db.get(Committee, committee_id)
    if committee is None or committee.department_id != team_department or committee.kind != "steering" or programme != "mini":
        raise ApiError("Choose one of the department's Mini steering committees.", 422)
    return committee


def _next_code(db: Session, department: Department, programme: str) -> str:
    db.execute(select(Department.id).where(Department.id == department.id).with_for_update())
    prefix = f"{'MJ' if programme == 'major' else 'MN'}{academic_year(date.today()) % 100:02d}-{department.code}-"
    last = db.scalar(
        select(func.max(cast(func.split_part(Team.code, "-", -1), Integer))).where(Team.code.startswith(prefix, autoescape=True))
    )
    return f"{prefix}{(last or 0) + 1:03d}"


def choose_leader(people: list[Person], leader_id: uuid.UUID | None, department: Department) -> Person:
    """A team belongs to its leader's department (open question C25, answered 2026-12-07): its run, phases, events, team
    code and KPI credit are that department's. So the leader is a student of the team's department; without a choice,
    the first such student listed."""
    if leader_id is not None:
        leader = next((person for person in people if person.id == leader_id), None)
        if leader is None:
            raise ApiError("The leader must be one of the members.", 422)
    else:
        leader = next((person for person in people if person.department_id == department.id), None)
        if leader is None:
            raise ApiError(
                f"Nobody in this team is a {department.code} student. A team belongs to its leader's department: "
                "form it in the leader's department.",
                422,
                code="leader_department",
            )
    if leader.department_id != department.id:
        raise ApiError(
            f"{leader.name} is not a {department.code} student. A team belongs to its leader's department, so choose a "
            f"{department.code} student as leader, or form the team in {leader.name}'s department.",
            422,
            code="leader_department",
        )
    return leader


def _derive_interdisciplinary(db: Session, team: Team) -> None:
    """Members from several departments make the team inter_dept_students (claimed automatically, not yet confirmed)."""
    departments = set(
        db.scalars(
            select(Person.department_id)
            .join(TeamMember, TeamMember.person_id == Person.id)
            .where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))
        )
    )
    if len(departments - {None}) > 1 and team.interdisciplinary_type is None:
        team.interdisciplinary_type = "inter_dept_students"
        team.interdisciplinary_claim = "Students from more than one department."
    elif len(departments - {None}) <= 1 and team.interdisciplinary_type == "inter_dept_students":
        team.interdisciplinary_type = team.interdisciplinary_claim = None
        team.interdisciplinary_confirmed_by = team.interdisciplinary_confirmed_at = team.interdisciplinary_remark = None


# ---------- Writing ----------


def create(
    db: Session,
    principal: Principal,
    *,
    run_id: uuid.UUID,
    members: list[uuid.UUID],
    leader_id: uuid.UUID | None = None,
    committee_id: uuid.UUID | None = None,
    size_exception_reason: str | None = None,
    commit: bool = True,
) -> Team:
    run, batch = _run(db, run_id)
    department = db.get(Department, batch.department_id)
    grant = permissions.require(principal, "teams.edit", Target(department_id=department.id, programme=run.programme), entity="team")
    if not members:
        raise ApiError("Add at least one student.", 422)
    people = check_students(db, run, batch, members)
    check_size(run, len(people), size_exception_reason)
    leader = choose_leader(people, leader_id, department).id
    committee = _committee(db, department.id, run.programme, committee_id)
    team = Team(
        id=uuid7(),
        code=_next_code(db, department, run.programme),
        programme_run_id=run.id,
        department_id=department.id,
        programme=run.programme,
        title="",
        committee_id=committee.id if committee else None,
        status="forming",
        size_exception_reason=size_exception_reason,
        created_by=principal.person_id,
    )
    db.add(team)
    db.flush()
    db.add_all(
        TeamMember(
            id=uuid7(), team_id=team.id, person_id=person.id, programme=run.programme, role="leader" if person.id == leader else "member"
        )
        for person in people
    )
    _flush_members(db)
    _derive_interdisciplinary(db, team)
    db.flush()
    _tell_team(db, principal, team, "team.formed", f"You are in team {team.code}", f"{run.name}. Your team page shows your teammates.")
    audit.record(
        db,
        principal.audit_actor(grant),
        "team.create",
        "team",
        team.id,
        after={
            "code": team.code,
            "run": run.name,
            "members": [person.name for person in people],
            "leader": next(person.name for person in people if person.id == leader),
            "committee": committee.name if committee else None,
            "size_exception_reason": size_exception_reason,
        },
        team_id=team.id,
        department_id=team.department_id,
    )
    if commit:
        db.commit()
    return team


def _tell(db: Session, principal: Principal, people: list[uuid.UUID], team: Team, kind: str, title: str, body: str | None) -> None:
    notifications.notify(
        db,
        people,
        kind=kind,
        key=f"{kind}:{team.id}:{datetime.now(UTC).isoformat()}",
        title=title,
        body=body or "",
        student_link=f"/team/?id={team.id}",
        staff_link=f"/staff/team/?id={team.id}",
        skip=principal.person_id,
    )


def _tell_team(db: Session, principal: Principal, team: Team, kind: str, title: str, body: str, *, mentors: bool = False) -> None:
    """The team's current students (and, with mentors=True, its mentors)."""
    people = list(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))))
    if mentors:
        people += list(db.scalars(select(TeamMentor.person_id).where(TeamMentor.team_id == team.id, TeamMentor.to_at.is_(None))))
    _tell(db, principal, people, team, kind, title, body)


def _flush_members(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if violated_constraint(exc) == "uq_team_member_active":
            raise ApiError("One of the students joined another team at the same moment. Check and try again.", 409) from exc
        raise


def _log(db: Session, grant: Grant, principal: Principal, team: Team, action: str, before: dict, after: dict, reason: str | None) -> None:
    audit.record(
        db,
        principal.audit_actor(grant),
        action,
        "team",
        team.id,
        before=before,
        after=after,
        reason=reason,
        team_id=team.id,
        department_id=team.department_id,
    )


def change(
    db: Session,
    principal: Principal,
    team_id: uuid.UUID,
    changes: dict[str, Any],
    reason: str,
    commit: bool = True,
    via_request: bool = False,
) -> Team:
    """Committee, status or the size reason, by an admin or coordinator, with a reason. The title only by the team's guide
    or a super admin (teams.title, 11 Dec 2026), or when an approved change request from before then sets it."""
    team = get_visible(db, principal, team_id, lock=True)
    others = set(changes) - {"title"}
    if "title" in changes and not via_request:
        grant = require(db, principal, "teams.title", team)
        if others:
            require(db, principal, "teams.edit", team)
    else:
        grant = require(db, principal, "teams.edit", team)
    run, _ = _run(db, team.programme_run_id)
    if "committee_id" in changes:
        _committee(db, team.department_id, team.programme, changes["committee_id"])
    if "title" in changes and not changes["title"]:
        raise ApiError("A title can't be empty once given.", 422)
    before = {field: getattr(team, field) for field in changes}
    after = {field: value for field, value in changes.items() if before[field] != value}
    if not after:
        raise ApiError("Nothing to change.", 422)
    if after.get("status") == "active" and team.bank_entry_id is None and not team.title:
        raise ApiError("A team becomes active once it has a project (allocate one first).", 409)
    for field, value in after.items():
        setattr(team, field, value)
    if "size_exception_reason" in after:
        check_size(run, _size(db, team.id), team.size_exception_reason)
    db.flush()
    _log(db, grant, principal, team, "team.change", {k: before[k] for k in after}, after, reason)
    if commit:
        db.commit()
    return team


def _size(db: Session, team_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(TeamMember).where(TeamMember.team_id == team_id, TeamMember.left_at.is_(None))) or 0


def add_member(
    db: Session,
    principal: Principal,
    team_id: uuid.UUID,
    person_id: uuid.UUID,
    reason: str,
    size_exception_reason: str | None = None,
    commit: bool = True,
    move: bool = False,
) -> Team:
    """Adds a student. `move` (12 Dec 2026): a student already in another team of the programme leaves it first, with the
    same reason, when the reader may change that team too and it keeps at least one student."""
    team = get_visible(db, principal, team_id, lock=True)
    grant = require(db, principal, "teams.edit", team)
    run, batch = _run(db, team.programme_run_id)
    if move:
        old = db.scalar(
            select(Team)
            .join(TeamMember, TeamMember.team_id == Team.id)
            .where(
                TeamMember.person_id == person_id,
                TeamMember.programme == team.programme,
                TeamMember.left_at.is_(None),
                Team.id != team.id,
            )
        )
        if old is not None:
            if _size(db, old.id) == 1:
                raise ApiError(
                    f"This student is the only one in {old.code}. Withdraw that team first, then add them here.", 409, code="last_member"
                )
            remove_member(db, principal, old.id, person_id, f"Moved to {team.code}: {reason}", commit=False)
            db.flush()
    (person,) = check_students(db, run, batch, [person_id], team.id)
    if size_exception_reason:
        team.size_exception_reason = size_exception_reason
    check_size(run, _size(db, team.id) + 1, team.size_exception_reason)
    # A team whose leader is outside its department (only after its last such student left) takes the first one added.
    leader = db.scalar(
        select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None), TeamMember.role == "leader").with_for_update()
    )
    leads = person.department_id == team.department_id and (
        leader is None or db.scalar(select(Person.department_id).where(Person.id == leader.person_id)) != team.department_id
    )
    if leads and leader is not None:
        leader.role = "member"
        db.flush()
    db.add(TeamMember(id=uuid7(), team_id=team.id, person_id=person.id, programme=team.programme, role="leader" if leads else "member"))
    _flush_members(db)
    _derive_interdisciplinary(db, team)
    db.flush()
    _tell(db, principal, [person.id], team, "team.member.add", f"You were added to team {team.code}", reason)
    added = {"member": person.name, "roll_no": person.roll_no} | ({"leader": person.name} if leads else {})
    _log(db, grant, principal, team, "team.member.add", {}, added, reason)
    if commit:
        db.commit()
    return team


def remove_member(db: Session, principal: Principal, team_id: uuid.UUID, person_id: uuid.UUID, reason: str, commit: bool = True) -> Team:
    team = get_visible(db, principal, team_id, lock=True)
    grant = require(db, principal, "teams.edit", team)
    _run(db, team.programme_run_id)
    member = db.scalar(
        select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.person_id == person_id, TeamMember.left_at.is_(None))
    )
    if member is None:
        raise ApiError("This student is not in the team.", 404)
    if _size(db, team.id) == 1:
        raise ApiError("A team keeps at least one student. Withdraw the team instead.", 409)
    member.left_at, member.left_reason = datetime.now(UTC), reason
    if member.role == "leader":
        member.role = "member"
        db.flush()
        # The next leader is from the team's department (C25); if none is left, the earliest member until one is added.
        successor = db.scalar(
            select(TeamMember)
            .join(Person, Person.id == TeamMember.person_id)
            .where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))
            .order_by((Person.department_id == team.department_id).desc(), TeamMember.joined_at, TeamMember.id)
        )
        successor.role = "leader"
    db.flush()
    _derive_interdisciplinary(db, team)
    name = db.scalar(select(Person.name).where(Person.id == person_id))
    db.flush()
    _tell(db, principal, [person_id], team, "team.member.remove", f"You were removed from team {team.code}", reason)
    _log(db, grant, principal, team, "team.member.remove", {"member": name}, {}, reason)
    if commit:
        db.commit()
    return team


def set_leader(db: Session, principal: Principal, team_id: uuid.UUID, person_id: uuid.UUID, reason: str) -> Team:
    team = get_visible(db, principal, team_id, lock=True)
    grant = require(db, principal, "teams.edit", team)
    members = list(db.scalars(select(TeamMember).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))))
    chosen = next((member for member in members if member.person_id == person_id), None)
    if chosen is None:
        raise ApiError("This student is not in the team.", 404)
    if chosen.role == "leader":
        raise ApiError("They already lead the team.", 422)
    people = list(db.scalars(select(Person).where(Person.id.in_([m.person_id for m in members]))))
    choose_leader(people, person_id, db.get(Department, team.department_id))
    previous = next((member for member in members if member.role == "leader"), None)
    names = {person.id: person.name for person in people}
    for member in members:
        member.role = "leader" if member is chosen else "member"
    db.flush()
    _log(
        db,
        grant,
        principal,
        team,
        "team.leader",
        {"leader": names.get(previous.person_id) if previous else None},
        {"leader": names[person_id]},
        reason,
    )
    db.commit()
    return team


def assign_mentor(
    db: Session,
    principal: Principal,
    team_id: uuid.UUID,
    person_id: uuid.UUID,
    kind: str,
    contribution: str | None,
    reason: str | None,
    commit: bool = True,
) -> Team:
    """A supervisor (one at a time) or co-supervisor. The mentor gets the mentor role on the team, which is what lets them
    see and work with it everywhere; replacing a supervisor needs a reason."""
    team = get_visible(db, principal, team_id, lock=True)
    grant = require(db, principal, "teams.assign_mentor", team)
    _run(db, team.programme_run_id)
    person = db.get(Person, person_id)
    if person is None or person.kind != "faculty" or not person.active:
        raise ApiError("Mentors are active faculty members of KIET.", 422)
    current = list(db.scalars(select(TeamMentor).where(TeamMentor.team_id == team.id, TeamMentor.to_at.is_(None))))
    if any(mentor.person_id == person.id for mentor in current):
        raise ApiError(f"{person.name} already mentors this team.", 409)
    replaced = next((mentor for mentor in current if mentor.kind == "supervisor"), None) if kind == "supervisor" else None
    if replaced and not reason:
        raise ApiError("Give a reason for changing the supervisor.", 422, code="reason_required")
    before: dict[str, Any] = {}
    if replaced:
        before["supervisor"] = db.scalar(select(Person.name).where(Person.id == replaced.person_id))
        _end(db, replaced, reason or "")
    role = RoleAssignment(
        id=uuid7(),
        person_id=person.id,
        role="mentor",
        scope_type="team",
        scope_id=str(team.id),
        programme=team.programme,
        granted_by=principal.person_id,
    )
    db.add(role)
    db.flush()
    db.add(TeamMentor(id=uuid7(), team_id=team.id, person_id=person.id, kind=kind, role_assignment_id=role.id, contribution=contribution))
    db.flush()
    _tell(
        db,
        principal,
        [person.id],
        team,
        "team.mentor.assign",
        f"You now mentor team {team.code}",
        team.title or "No project allocated yet.",
    )
    _tell_team(db, principal, team, "team.mentor", f"{person.name} is your team's {kind.replace('_', '-')}", team.title or "")
    _log(db, grant, principal, team, "team.mentor.assign", before, {kind: person.name, "contribution": contribution}, reason)
    if commit:
        db.commit()
    return team


def _end(db: Session, mentor: TeamMentor, reason: str) -> None:
    now = datetime.now(UTC)
    mentor.to_at = now
    if mentor.role_assignment_id:
        role = db.get(RoleAssignment, mentor.role_assignment_id, with_for_update=True)
        if role is not None and role.revoked_at is None:
            role.revoked_at, role.revoke_reason = now, reason or "No longer mentors the team."
    db.flush()


def end_mentor(db: Session, principal: Principal, team_id: uuid.UUID, mentor_id: uuid.UUID, reason: str) -> Team:
    team = get_visible(db, principal, team_id, lock=True)
    grant = require(db, principal, "teams.assign_mentor", team)
    mentor = db.get(TeamMentor, mentor_id, with_for_update=True)
    if mentor is None or mentor.team_id != team.id or mentor.to_at is not None:
        raise ApiError("This mentor is not on the team.", 404)
    name = db.scalar(select(Person.name).where(Person.id == mentor.person_id))
    _end(db, mentor, reason)
    _log(db, grant, principal, team, "team.mentor.end", {mentor.kind: name}, {}, reason)
    db.commit()
    return team


def claim_interdisciplinary(db: Session, principal: Principal, team_id: uuid.UUID, kind: str, claim: str) -> Team:
    """§6.7: the department claims how the project is interdisciplinary; a coordinator confirms it with a remark."""
    team = get_visible(db, principal, team_id, lock=True)
    grant = require(db, principal, "teams.edit", team)
    before = {"type": team.interdisciplinary_type, "claim": team.interdisciplinary_claim}
    team.interdisciplinary_type, team.interdisciplinary_claim = kind, claim
    team.interdisciplinary_confirmed_by = team.interdisciplinary_confirmed_at = team.interdisciplinary_remark = None
    db.flush()
    _log(db, grant, principal, team, "team.interdisciplinary.claim", before, {"type": kind, "claim": claim}, claim)
    db.commit()
    return team


def confirm_interdisciplinary(db: Session, principal: Principal, team_id: uuid.UUID, remark: str) -> Team:
    team = get_visible(db, principal, team_id, lock=True)
    grant = require(db, principal, "teams.confirm_interdisciplinary", team)
    if team.interdisciplinary_type is None:
        raise ApiError("Nothing is claimed yet: record how the project is interdisciplinary first.", 409)
    if team.interdisciplinary_confirmed_at is not None:
        raise ApiError("This is already confirmed.", 409)
    team.interdisciplinary_confirmed_by, team.interdisciplinary_confirmed_at, team.interdisciplinary_remark = (
        principal.person_id,
        datetime.now(UTC),
        remark,
    )
    db.flush()
    _log(db, grant, principal, team, "team.interdisciplinary.confirm", {}, {"type": team.interdisciplinary_type}, remark)
    db.commit()
    return team


# ---------- Reading ----------


def list_teams(
    db: Session,
    principal: Principal,
    *,
    programme: str | None = None,
    department_id: int | None = None,
    run_id: uuid.UUID | None = None,
    status: str | None = None,
    q: str | None = None,
    section_id: uuid.UUID | None = None,
    unallocated: bool = False,
    mine: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    if principal.kind != "student" and not permissions.has_any(principal, "teams.view"):
        permissions.require_any(principal, "teams.view")
    conditions: list[ColumnElement[bool]] = [visible_to(principal)]
    if programme:
        conditions.append(Team.programme == programme)
    if department_id is not None:
        conditions.append(Team.department_id == department_id)
    if run_id is not None:
        conditions.append(Team.programme_run_id == run_id)
    if status:
        conditions.append(Team.status == status)
    if unallocated:
        conditions.append(and_(Team.bank_entry_id.is_(None), Team.title == "", Team.status.in_(LIVE)))
    if section_id is not None:
        conditions.append(_section_condition(str(section_id)))
    if mine:
        conditions.append(
            or_(
                exists().where(TeamMentor.team_id == Team.id, TeamMentor.person_id == principal.person_id, TeamMentor.to_at.is_(None)),
                _is_member(principal),
            )
        )
    if q:
        pattern = f"%{q.strip().replace('%', '').replace('_', '')}%"
        conditions.append(
            or_(
                Team.code.ilike(pattern),
                Team.title.ilike(pattern),
                exists().where(
                    TeamMember.team_id == Team.id,
                    TeamMember.left_at.is_(None),
                    TeamMember.person_id == Person.id,
                    or_(Person.name.ilike(pattern), Person.roll_no.ilike(pattern)),
                ),
            )
        )
    total = db.scalar(select(func.count()).select_from(Team).where(*conditions)) or 0
    teams = list(db.scalars(select(Team).where(*conditions).order_by(Team.code).limit(limit).offset(offset)))
    return summaries(db, teams), total


def _members_of(db: Session, team_ids: list[uuid.UUID], *, current: bool = True) -> dict[uuid.UUID, list[dict[str, Any]]]:
    query = (
        select(TeamMember, Person, Department.code, Section.name, Batch.name)
        .join(Person, Person.id == TeamMember.person_id)
        .outerjoin(Department, Department.id == Person.department_id)
        .outerjoin(Section, Section.id == Person.section_id)
        .outerjoin(Batch, Batch.id == Person.batch_id)
        .where(TeamMember.team_id.in_(team_ids))
        .order_by(TeamMember.role != "leader", Person.name)
    )
    if current:
        query = query.where(TeamMember.left_at.is_(None))
    out: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for member, person, department, section, batch in db.execute(query):
        out.setdefault(member.team_id, []).append(
            {
                "person_id": person.id,
                "name": person.name,
                "roll_no": person.roll_no,
                "department": department,
                "section": f"{batch} · {section}" if section and batch else None,
                "role": member.role,
                "joined_at": member.joined_at,
                "left_at": member.left_at,
                "left_reason": member.left_reason,
                "email": str(person.email),
                "phone": person.phone,
            }
        )
    return out


def _mentors_of(db: Session, team_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict[str, Any]]]:
    out: dict[uuid.UUID, list[dict[str, Any]]] = {}
    rows = db.execute(
        select(TeamMentor, Person, Department.code)
        .join(Person, Person.id == TeamMentor.person_id)
        .outerjoin(Department, Department.id == Person.department_id)
        .where(TeamMentor.team_id.in_(team_ids), TeamMentor.to_at.is_(None))
        .order_by(TeamMentor.kind.desc(), Person.name)
    )
    for mentor, person, department in rows:
        out.setdefault(mentor.team_id, []).append(
            {
                "id": mentor.id,
                "person_id": person.id,
                "name": person.name,
                "kind": mentor.kind,
                "department": department,
                "from_at": mentor.from_at,
                "contribution": mentor.contribution,
                "email": str(person.email),
                "phone": person.phone,
            }
        )
    return out


def summaries(db: Session, teams: list[Team]) -> list[dict[str, Any]]:
    if not teams:
        return []
    ids = [team.id for team in teams]
    members = _members_of(db, ids)
    mentors = _mentors_of(db, ids)
    departments = dict(db.execute(select(Department.id, Department.code)).all())
    entries = dict(
        db.execute(select(BankEntry.id, BankEntry.code).where(BankEntry.id.in_({t.bank_entry_id for t in teams if t.bank_entry_id}))).all()
    )
    committees = dict(
        db.execute(select(Committee.id, Committee.name).where(Committee.id.in_({t.committee_id for t in teams if t.committee_id}))).all()
    )
    return [
        {
            "id": team.id,
            "code": team.code,
            "programme": team.programme,
            "department_id": team.department_id,
            "department": departments.get(team.department_id, ""),
            "title": team.title,
            "status": team.status,
            "bank_entry_id": team.bank_entry_id,
            "bank_code": entries.get(team.bank_entry_id),
            "committee_id": team.committee_id,
            "committee": committees.get(team.committee_id),
            "members": [
                {"name": m["name"], "roll_no": m["roll_no"], "role": m["role"], "department": m["department"]}
                for m in members.get(team.id, [])
            ],
            "mentors": [{"name": m["name"], "kind": m["kind"]} for m in mentors.get(team.id, [])],
            "interdisciplinary_type": team.interdisciplinary_type,
            "interdisciplinary_confirmed": team.interdisciplinary_confirmed_at is not None,
            "updated_at": team.updated_at,
        }
        for team in teams
    ]


def _contacts_allowed(db: Session, principal: Principal, team: Team) -> tuple[bool, Grant | None]:
    """Students see their own team's and mentor's details; staff need people.contacts on the team (CLAUDE.md)."""
    if principal.kind == "student":
        own = db.scalar(
            select(exists().where(TeamMember.team_id == team.id, TeamMember.person_id == principal.person_id, TeamMember.left_at.is_(None)))
        )
        return bool(own), None
    grant = granting(db, principal, "people.contacts", team)
    return grant is not None, grant


def _log_contact_view(db: Session, principal: Principal, team: Team, grant: Grant | None) -> None:
    """Once per viewer per team per day (roles-and-permissions §3)."""
    today = datetime.combine(datetime.now(UTC).date(), datetime.min.time(), UTC)
    seen = db.scalar(
        select(AuditLog.id).where(
            AuditLog.action == "contact_viewed",
            AuditLog.entity_type == "team",
            AuditLog.entity_id == str(team.id),
            AuditLog.actor_id == principal.person_id,
            AuditLog.at >= today,
        )
    )
    if seen is None:
        audit.record(db, principal.audit_actor(grant), "contact_viewed", "team", team.id, team_id=team.id, department_id=team.department_id)
        db.commit()


def detail(db: Session, principal: Principal, team: Team) -> dict[str, Any]:
    run = db.get(ProgrammeRun, team.programme_run_id)
    current = _members_of(db, [team.id]).get(team.id, [])
    past = [m for m in _members_of(db, [team.id], current=False).get(team.id, []) if m["left_at"] is not None]
    mentors = _mentors_of(db, [team.id]).get(team.id, [])
    contacts, contact_grant = _contacts_allowed(db, principal, team)
    if not contacts:
        for person in (*current, *past, *mentors):
            person["email"] = person["phone"] = None
    elif current or mentors:
        _log_contact_view(db, principal, team, contact_grant)
    for person in past:
        person["email"] = person["phone"] = None
    entry = db.get(BankEntry, team.bank_entry_id) if team.bank_entry_id else None
    confirmed_by = (
        db.scalar(select(Person.name).where(Person.id == team.interdisciplinary_confirmed_by))
        if team.interdisciplinary_confirmed_by
        else None
    )
    staff = principal.kind != "student"
    return {
        **summaries(db, [team])[0],
        "run_id": run.id,
        "run": run.name,
        "team_min": run.team_min,
        "team_max": run.team_max,
        "team_preferred": run.team_preferred,
        # The batch's year: whose students can join (a student added by hand picks a section of it).
        "admission_year": db.scalar(select(Batch.admission_year).where(Batch.id == run.batch_id)),
        "size_exception_reason": team.size_exception_reason,
        "bank_entry": {"id": entry.id, "code": entry.code, "title": entry.title, "domain": entry.domain, "sdgs": list(entry.sdgs)}
        if entry
        else None,
        "member_details": current,
        "past_members": past,
        "mentor_details": mentors,
        "interdisciplinary_claim": team.interdisciplinary_claim,
        "interdisciplinary_confirmed_by": confirmed_by,
        "interdisciplinary_confirmed_at": team.interdisciplinary_confirmed_at,
        "interdisciplinary_remark": team.interdisciplinary_remark,
        "created_at": team.created_at,
        "contacts_shown": contacts,
        "can_edit": staff and granting(db, principal, "teams.edit", team) is not None,
        # The project title: the team's guide or a super admin only (11 Dec 2026).
        "can_edit_title": staff and granting(db, principal, "teams.title", team) is not None,
        # The members' details (name, roll number, phone): the team's guide or a super admin (11 Dec 2026).
        "can_edit_students": staff and granting(db, principal, "people.edit", team) is not None,
        # Add a student missing from the imported sheets (12 Dec 2026).
        "can_add_student": staff and permissions.can(principal, "people.import", Target(department_id=team.department_id)),
        "can_allocate": staff and granting(db, principal, "teams.allocate", team) is not None,
        "can_assign_mentor": staff and granting(db, principal, "teams.assign_mentor", team) is not None,
        "can_confirm_interdisciplinary": staff and granting(db, principal, "teams.confirm_interdisciplinary", team) is not None,
    }


# ---------- Allocation (Phase 2 step 5) ----------


def capacity_used(db: Session, entry_id: uuid.UUID, run_id: uuid.UUID | None = None) -> int:
    """Live teams of a run holding the entry (max_teams counts per batch)."""
    query = select(func.count()).select_from(Team).where(Team.bank_entry_id == entry_id, Team.status.in_(LIVE))
    if run_id is not None:
        query = query.where(Team.programme_run_id == run_id)
    return db.scalar(query) or 0


def earlier_team_titles(db: Session, title: str, run_id: uuid.UUID) -> list[dict[str, Any]]:
    """Teams of other runs (earlier batches) with a title like this one: §15.2 "no repeats" covers team titles too."""
    db.execute(select(func.set_config("pg_trgm.similarity_threshold", str(similarity_threshold(db)), True)))
    score = func.similarity(Team.title, title)
    rows = db.execute(
        select(Team.code, Team.title, Department.code.label("department"), score.label("score"))
        .join(Department, Department.id == Team.department_id)
        .where(Team.title.op("%")(title), Team.programme_run_id != run_id, Team.status != "withdrawn")
        .order_by(score.desc())
        .limit(10)
    )
    return [
        {
            "ref": f"team:{r.code}",
            "code": r.code,
            "title": r.title,
            "department": r.department,
            "status": "team",
            "score": round(r.score, 3),
        }
        for r in rows
    ]


def allocate(
    db: Session,
    principal: Principal,
    team_id: uuid.UUID,
    entry_id: uuid.UUID,
    *,
    reason: str | None = None,
    justification: str | None = None,
    supervisor_id: uuid.UUID | None = None,
    commit: bool = True,
) -> Team:
    team = get_visible(db, principal, team_id, lock=True)
    grant = require(db, principal, "teams.allocate", team)
    run, _ = _run(db, team.programme_run_id)
    entry = db.scalar(select(BankEntry).where(BankEntry.id == entry_id).with_for_update())
    if entry is None or entry.status != "approved":
        raise ApiError("Only an approved Project Bank entry can be allocated.", 422)
    if entry.programme != team.programme:
        raise ApiError(f"This is a {entry.programme.title()} Project idea; the team is {team.programme.title()}.", 422)
    if entry.department_id != team.department_id and team.department_id not in (entry.participating_departments or []):
        raise ApiError("The idea belongs to another department that has not opened it to this one.", 422)
    if team.bank_entry_id == entry.id:
        raise ApiError("The team already has this project.", 409)
    if team.bank_entry_id is not None and not reason:
        raise ApiError("The team already has a project. Give the reason for changing it.", 422, code="reason_required")
    if capacity_used(db, entry.id, run.id) >= entry.max_teams:
        raise ApiError(f"{entry.code} is taken: {entry.max_teams} team(s) may take it.", 409, code="full")
    size = _size(db, team.id)
    if size < run.team_min:
        raise ApiError(
            f"The team has {size} student(s); a {team.programme.title()} Project team needs at least {run.team_min}.", 409, code="too_small"
        )
    matches = earlier_team_titles(db, entry.title, run.id)
    if matches:
        permissions.require(principal, "bank.override_similarity", targets(db, team)[0], entity=str(team.id))
        if not justification or len(justification.strip()) < 30:
            shown = ", ".join(match["code"] for match in matches[:3])
            raise ApiError(
                f"Earlier teams had a title like this ({shown}). Give an academic justification of at least 30 characters.",
                409,
                code="similar",
            )
    before = {
        "bank_entry": db.scalar(select(BankEntry.code).where(BankEntry.id == team.bank_entry_id)) if team.bank_entry_id else None,
        "title": team.title,
    }
    team.bank_entry_id, team.title, team.status = entry.id, entry.title, "active"
    if run.programme == "mini" and team.committee_id is None and entry.committee_id is not None:
        team.committee_id = entry.committee_id
    _derive_adoption(db, team, entry)
    for match in matches:
        db.add(
            SimilarityOverride(
                id=uuid7(),
                team_id=team.id,
                matched_title=match["title"],
                matched_ref=match["ref"],
                score=match["score"],
                reason=(justification or "").strip(),
                approved_by=principal.person_id,
            )
        )
    db.flush()
    _tell_team(db, principal, team, "team.allocated", f"Your project: {entry.title}", f"Team {team.code}, {entry.code}.", mentors=True)
    _log(
        db,
        grant,
        principal,
        team,
        "team.allocate",
        before,
        {"bank_entry": entry.code, "title": entry.title, "similar": [m["ref"] for m in matches]},
        reason or (justification.strip() if matches and justification else None),
    )
    if supervisor_id is not None:
        assign_mentor(db, principal, team.id, supervisor_id, "supervisor", None, reason, commit=False)
    if commit:
        db.commit()
    return team


def _derive_adoption(db: Session, team: Team, entry: BankEntry) -> None:
    """A project proposed by another department may be cross_dept_adoption; it is only a claim until confirmed (§6.7)."""
    if entry.department_id != team.department_id and team.interdisciplinary_type is None:
        team.interdisciplinary_type = "cross_dept_adoption"
        team.interdisciplinary_claim = (
            f"Adopted from {db.scalar(select(Department.code).where(Department.id == entry.department_id))}'s bank."
        )


def eligible_students(db: Session, principal: Principal, run_id: uuid.UUID, q: str, include_teamed: bool = False) -> list[dict[str, Any]]:
    """Students who can join a team of this run: its admission year, active, not in a live team of the programme. From any
    department (inter-departmental teams); names, roll numbers and sections only. `include_teamed` (adding to a team, 12
    Dec 2026): also those already in a team, with its code, to move them."""
    run = db.get(ProgrammeRun, run_id)
    if run is None:
        raise ApiError("This programme run was not found.", 404)
    batch = db.get(Batch, run.batch_id)
    permissions.require(principal, "teams.edit", Target(department_id=batch.department_id, programme=run.programme), entity="team")
    pattern = f"%{q.strip().replace('%', '').replace('_', '')}%"
    in_team = exists().where(TeamMember.person_id == Person.id, TeamMember.programme == run.programme, TeamMember.left_at.is_(None))
    current = (
        select(Team.code)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(TeamMember.person_id == Person.id, TeamMember.programme == run.programme, TeamMember.left_at.is_(None))
        .limit(1)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Person.id, Person.name, Person.roll_no, Department.code, Section.name, current)
        .join(Batch, Batch.id == Person.batch_id)
        .outerjoin(Department, Department.id == Person.department_id)
        .outerjoin(Section, Section.id == Person.section_id)
        .where(
            Person.kind == "student",
            Person.active,
            Batch.admission_year == batch.admission_year,
            true() if include_teamed else ~in_team,
            or_(Person.name.ilike(pattern), Person.roll_no.ilike(pattern)),
        )
        .order_by(Department.code != db.scalar(select(Department.code).where(Department.id == batch.department_id)), Person.name)
        .limit(25)
    )
    return [{"id": r[0], "name": r[1], "roll_no": r[2], "department": r[3], "section": r[4], "team_code": r[5]} for r in rows]


# ---------- Class coordinator grid (Phase 2 step 6) ----------


def section_grid(db: Session, principal: Principal, section_id: uuid.UUID) -> dict[str, Any]:
    """Every student of a section with their Mini and Major team, project, mentor and status: who is behind at a glance."""
    row = db.execute(
        select(Section.id, Section.name, Batch.name, Batch.department_id)
        .join(Batch, Batch.id == Section.batch_id)
        .where(Section.id == section_id)
    ).first()
    if row is None:
        raise ApiError("This section was not found.", 404)
    permissions.require(principal, "teams.view", Target(department_id=row.department_id, section_id=str(row.id)), entity=str(section_id))
    students = list(
        db.scalars(select(Person).where(Person.section_id == section_id, Person.kind == "student").order_by(Person.roll_no, Person.name))
    )
    memberships = db.execute(
        select(TeamMember.person_id, Team)
        .join(Team, Team.id == TeamMember.team_id)
        .where(TeamMember.person_id.in_([s.id for s in students]), TeamMember.left_at.is_(None))
    ).all()
    teams = {team.id: team for _, team in memberships}
    mentors = _mentors_of(db, list(teams))
    committees = dict(
        db.execute(
            select(Committee.id, Committee.name).where(Committee.id.in_({t.committee_id for t in teams.values() if t.committee_id}))
        ).all()
    )
    ids = list(teams)
    latest = (
        select(Proposal.team_id, func.max(Proposal.version).label("v"))
        .where(Proposal.team_id.in_(ids))
        .group_by(Proposal.team_id)
        .subquery()
    )
    proposal_status = dict(
        db.execute(
            select(Proposal.team_id, Proposal.status).join(
                latest, (latest.c.team_id == Proposal.team_id) & (latest.c.v == Proposal.version)
            )
        ).all()
    )
    last_reviews = dict(
        db.execute(
            select(ProgressEntry.team_id, func.max(ProgressEntry.review_date))
            .where(ProgressEntry.team_id.in_(ids))
            .group_by(ProgressEntry.team_id)
        ).all()
    )
    rejection_counts = dict(
        db.execute(select(Rejection.team_id, func.count()).where(Rejection.team_id.in_(ids)).group_by(Rejection.team_id)).all()
    )
    by_person: dict[uuid.UUID, dict[str, Any]] = {}
    for person_id, team in memberships:
        supervisor = next((m["name"] for m in mentors.get(team.id, []) if m["kind"] == "supervisor"), None)
        by_person.setdefault(person_id, {})[team.programme] = {
            "id": team.id,
            "code": team.code,
            "title": team.title,
            "status": team.status,
            "mentor": supervisor or committees.get(team.committee_id),
            "proposal": proposal_status.get(team.id),
            "last_review": last_reviews.get(team.id),
            "rejections": rejection_counts.get(team.id, 0),
        }
    return {
        "section": f"{row[2]} · {row[1]}",
        "students": [
            {
                "id": student.id,
                "name": student.name,
                "roll_no": student.roll_no,
                "active": student.active,
                "mini": by_person.get(student.id, {}).get("mini"),
                "major": by_person.get(student.id, {}).get("major"),
            }
            for student in students
        ],
    }


# ---------- Preferences and suggested allocation (Phase 2 step 5) ----------


def _preferences_open(db: Session) -> bool:
    return app_settings.flag_enabled(db, "bank.student_preferences")


def preferences(db: Session, principal: Principal, team_id: uuid.UUID) -> dict[str, Any]:
    team = get_visible(db, principal, team_id)
    own = db.scalar(
        select(exists().where(TeamMember.team_id == team.id, TeamMember.person_id == principal.person_id, TeamMember.left_at.is_(None)))
    )
    rows = db.execute(
        select(BankPreference.rank, BankEntry.id, BankEntry.code, BankEntry.title, BankEntry.max_teams, BankPreference.saved_at)
        .join(BankEntry, BankEntry.id == BankPreference.bank_entry_id)
        .where(BankPreference.team_id == team.id)
        .order_by(BankPreference.rank)
    ).all()
    target = Target(department_id=team.department_id, programme=team.programme, team_ids=frozenset({str(team.id)}), own=bool(own))
    return {
        "open": _preferences_open(db) and team.bank_entry_id is None and team.status in LIVE,
        "max": int(app_settings.value(db, "bank.max_preferences") or 5),
        "can_edit": permissions.can(principal, "teams.preferences", target),
        "entries": [{"rank": r[0], "id": r[1], "code": r[2], "title": r[3], "max_teams": r[4]} for r in rows],
        "saved_at": rows[0][5] if rows else None,
    }


def set_preferences(db: Session, principal: Principal, team_id: uuid.UUID, entry_ids: list[uuid.UUID]) -> dict[str, Any]:
    team = get_visible(db, principal, team_id, lock=True)
    own = db.scalar(
        select(exists().where(TeamMember.team_id == team.id, TeamMember.person_id == principal.person_id, TeamMember.left_at.is_(None)))
    )
    target = Target(department_id=team.department_id, programme=team.programme, team_ids=frozenset({str(team.id)}), own=bool(own))
    grant = permissions.require(principal, "teams.preferences", target, entity=str(team.id))
    if not _preferences_open(db):
        raise ApiError("Your department is not taking preferences now.", 409)
    if team.bank_entry_id is not None or team.status not in LIVE:
        raise ApiError("Your team already has a project.", 409)
    limit = int(app_settings.value(db, "bank.max_preferences") or 5)
    if len(entry_ids) > limit or len(set(entry_ids)) != len(entry_ids):
        raise ApiError(f"Rank up to {limit} different ideas.", 422)
    entries = {e.id: e for e in db.scalars(select(BankEntry).where(BankEntry.id.in_(entry_ids)))}
    for entry_id in entry_ids:
        entry = entries.get(entry_id)
        if entry is None or entry.status != "approved" or entry.programme != team.programme or entry.department_id != team.department_id:
            raise ApiError("Rank approved ideas of your department and programme only.", 422)
    before = [
        str(e)
        for e in db.scalars(select(BankPreference.bank_entry_id).where(BankPreference.team_id == team.id).order_by(BankPreference.rank))
    ]
    db.execute(delete(BankPreference).where(BankPreference.team_id == team.id))
    db.flush()
    db.add_all(
        BankPreference(team_id=team.id, bank_entry_id=entry_id, rank=rank, saved_by=principal.person_id)
        for rank, entry_id in enumerate(entry_ids, start=1)
    )
    db.flush()
    _log(db, grant, principal, team, "team.preferences", {"ranking": before}, {"ranking": [entries[e].code for e in entry_ids]}, None)
    db.commit()
    return preferences(db, principal, team.id)


def suggest(db: Session, principal: Principal, run_id: uuid.UUID) -> list[dict[str, Any]]:
    """A proposal, never applied by itself: teams without a project, in the order they saved their preferences
    (first come), each get their best-ranked idea that still has room. The coordinator allocates the ones they accept."""
    run = db.get(ProgrammeRun, run_id)
    if run is None:
        raise ApiError("This programme run was not found.", 404)
    batch = db.get(Batch, run.batch_id)
    permissions.require(principal, "teams.allocate", Target(department_id=batch.department_id, programme=run.programme), entity=str(run_id))
    waiting = list(
        db.execute(
            select(Team, func.min(BankPreference.saved_at).label("saved"))
            .join(BankPreference, BankPreference.team_id == Team.id)
            .where(Team.programme_run_id == run.id, Team.bank_entry_id.is_(None), Team.status.in_(LIVE))
            .group_by(Team.id)
            .order_by("saved", Team.code)
        ).all()
    )
    room: dict[uuid.UUID, int] = {}
    proposals = []
    for team, _ in waiting:
        ranked = db.execute(
            select(BankEntry, BankPreference.rank)
            .join(BankPreference, BankPreference.bank_entry_id == BankEntry.id)
            .where(BankPreference.team_id == team.id, BankEntry.status == "approved")
            .order_by(BankPreference.rank)
        ).all()
        for entry, rank in ranked:
            if entry.id not in room:
                room[entry.id] = entry.max_teams - capacity_used(db, entry.id, run.id)
            if room[entry.id] > 0:
                room[entry.id] -= 1
                proposals.append(
                    {
                        "team_id": team.id,
                        "team_code": team.code,
                        "bank_entry_id": entry.id,
                        "code": entry.code,
                        "title": entry.title,
                        "rank": rank,
                    }
                )
                break
        else:
            proposals.append({"team_id": team.id, "team_code": team.code, "bank_entry_id": None, "code": None, "title": None, "rank": None})
    return proposals

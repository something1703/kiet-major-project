"""Programme runs, penalty rules and committees (Phase 2 step 1).

A programme run is one programme (Mini or Major) for one batch: its team sizes and penalty switches are policy numbers
that a super admin enters. Penalty percentages per semester are rows a super admin edits with a reason. Committees belong
to a department; their members are committee_member roles on the committee (people.assign_role).
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..db import violated_constraint
from ..errors import ApiError
from ..ids import uuid7
from ..models import BankEntry, Batch, Committee, Department, PenaltyRule, Person, ProgrammeRun, RoleAssignment
from ..permissions import Principal, Target
from . import audit

RUN_FIELDS = ("name", "team_min", "team_max", "team_preferred", "penalty_project_on", "penalty_members_on", "status")
SWITCHES = ("penalty_project_on", "penalty_members_on")


def semester_of(admission_year: int, on: date) -> int:
    """The semester a batch is in on a date: the academic year starts in July, odd semesters run July to December."""
    years = on.year - admission_year
    return 2 * years + 1 if on.month >= 7 else 2 * years


def _staff(principal: Principal) -> None:
    if principal.kind == "student":
        raise ApiError("You don't have access to this.", 403, code="forbidden")


# ---------- Programme runs ----------


def _run_out(run: ProgrammeRun, batch: Batch, department: Department, teams: int = 0) -> dict[str, Any]:
    return {
        "id": run.id,
        "programme": run.programme,
        "batch_id": batch.id,
        "batch": batch.name,
        "admission_year": batch.admission_year,
        "department_id": department.id,
        "department": department.code,
        "name": run.name,
        "team_min": run.team_min,
        "team_max": run.team_max,
        "team_preferred": run.team_preferred,
        "penalty_project_on": run.penalty_project_on,
        "penalty_members_on": run.penalty_members_on,
        "status": run.status,
        "semester_now": semester_of(batch.admission_year, date.today()),
    }


def runs(db: Session, principal: Principal, department_id: int | None = None) -> list[dict[str, Any]]:
    _staff(principal)
    query = (
        select(ProgrammeRun, Batch, Department)
        .join(Batch, Batch.id == ProgrammeRun.batch_id)
        .join(Department, Department.id == Batch.department_id)
        .order_by(Batch.admission_year.desc(), Department.code, ProgrammeRun.programme)
    )
    if department_id is not None:
        query = query.where(Batch.department_id == department_id)
    return [_run_out(run, batch, department) for run, batch, department in db.execute(query)]


def _check_sizes(team_min: int, team_max: int, team_preferred: int | None) -> None:
    if not 1 <= team_min <= team_max <= 10:
        raise ApiError("Team sizes must be between 1 and 10, with the smallest no bigger than the largest.", 422)
    if team_preferred is not None and not team_min <= team_preferred <= team_max:
        raise ApiError("The preferred team size must be between the smallest and the largest.", 422)


def create_run(db: Session, principal: Principal, data: dict[str, Any]) -> dict[str, Any]:
    grant = permissions.require(principal, "settings.rubrics", entity="programme_run")
    batch = db.get(Batch, data["batch_id"])
    if batch is None:
        raise ApiError("This batch was not found.", 422)
    _check_sizes(data["team_min"], data["team_max"], data.get("team_preferred"))
    run = ProgrammeRun(id=uuid7(), **data)
    db.add(run)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if violated_constraint(exc) == "uq_programme_run_programme_batch":
            raise ApiError(f"{batch.name} already has a {data['programme'].title()} Project run.", 409) from exc
        raise
    department = db.get(Department, batch.department_id)
    audit.record(
        db,
        principal.audit_actor(grant),
        "programme_run.create",
        "programme_run",
        run.id,
        after={field: getattr(run, field) for field in ("programme", *RUN_FIELDS)} | {"batch": batch.name},
        department_id=batch.department_id,
    )
    db.commit()
    return _run_out(run, batch, department)


def change_run(db: Session, principal: Principal, run_id: uuid.UUID, changes: dict[str, Any], reason: str) -> dict[str, Any]:
    run = db.get(ProgrammeRun, run_id, with_for_update=True)
    if run is None:
        raise ApiError("This programme run was not found.", 404)
    if not changes:
        raise ApiError("Nothing to change.", 422)
    # The penalty switches are their own action; everything else is the run's policy numbers.
    needed = {"penalties.switch" if field in SWITCHES else "settings.rubrics" for field in changes}
    grants = [permissions.require(principal, action, entity=f"programme_run:{run.id}") for action in sorted(needed)]
    grant = grants[-1]
    before = {field: getattr(run, field) for field in changes}
    after = {field: value for field, value in changes.items() if before[field] != value}
    if not after:
        raise ApiError("Nothing to change.", 422)
    for field, value in after.items():
        setattr(run, field, value)
    _check_sizes(run.team_min, run.team_max, run.team_preferred)
    db.flush()
    batch = db.get(Batch, run.batch_id)
    audit.record(
        db,
        principal.audit_actor(grant),
        "programme_run.change",
        "programme_run",
        run.id,
        before={field: before[field] for field in after},
        after=after,
        reason=reason,
        department_id=batch.department_id,
    )
    db.commit()
    return _run_out(run, batch, db.get(Department, batch.department_id))


def run_for(db: Session, department_id: int, programme: str, admission_year: int) -> ProgrammeRun | None:
    return db.scalar(
        select(ProgrammeRun)
        .join(Batch, Batch.id == ProgrammeRun.batch_id)
        .where(Batch.department_id == department_id, Batch.admission_year == admission_year, ProgrammeRun.programme == programme)
    )


# ---------- Penalty rules ----------


def penalty_rules(db: Session, principal: Principal) -> list[PenaltyRule]:
    _staff(principal)
    return list(db.scalars(select(PenaltyRule).order_by(PenaltyRule.programme, PenaltyRule.applies_to, PenaltyRule.semester)))


def change_penalty_rule(db: Session, principal: Principal, rule_id: uuid.UUID, percent: Decimal, reason: str) -> PenaltyRule:
    grant = permissions.require(principal, "settings.rubrics", entity=f"penalty_rule:{rule_id}")
    rule = db.get(PenaltyRule, rule_id, with_for_update=True)
    if rule is None:
        raise ApiError("This penalty rule was not found.", 404)
    if rule.percent == percent:
        raise ApiError("Nothing to change.", 422)
    before = rule.percent
    rule.percent = percent
    rule.updated_by = principal.person_id
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "penalty_rule.change",
        "penalty_rule",
        rule.id,
        before={"percent": before},
        after={"percent": percent, "semester": rule.semester, "applies_to": rule.applies_to},
        reason=reason,
    )
    db.commit()
    return rule


def penalty_percent(db: Session, programme: str, semester: int, applies_to: str) -> Decimal | None:
    """The percentage for a change approved in this semester, or None when no rule applies (e.g. Semester 8, C21)."""
    return db.scalar(
        select(PenaltyRule.percent).where(
            PenaltyRule.programme == programme, PenaltyRule.semester == semester, PenaltyRule.applies_to == applies_to
        )
    )


# ---------- Committees ----------


def _members(db: Session, committee_ids: list[uuid.UUID]) -> dict[str, list[dict[str, Any]]]:
    members: dict[str, list[dict[str, Any]]] = {}
    if not committee_ids:
        return members
    rows = db.execute(
        select(RoleAssignment.id, RoleAssignment.scope_id, Person.id, Person.name, Department.code)
        .join(Person, Person.id == RoleAssignment.person_id)
        .outerjoin(Department, Department.id == Person.department_id)
        .where(
            RoleAssignment.role == "committee_member",
            RoleAssignment.scope_type == "committee",
            RoleAssignment.scope_id.in_([str(committee_id) for committee_id in committee_ids]),
            RoleAssignment.revoked_at.is_(None),
        )
        .order_by(Person.name)
    )
    for role_id, scope_id, person_id, name, department in rows:
        members.setdefault(scope_id, []).append({"role_id": role_id, "person_id": person_id, "name": name, "department": department})
    return members


def _committee_out(committee: Committee, department: Department, members: list[dict[str, Any]], pool: int) -> dict[str, Any]:
    return {
        "id": committee.id,
        "department_id": department.id,
        "department": department.code,
        "programme": committee.programme,
        "kind": committee.kind,
        "domain": committee.domain,
        "name": committee.name,
        "members": members,
        "pool": pool,
    }


def committees(db: Session, principal: Principal, department_id: int | None = None, programme: str | None = None) -> list[dict[str, Any]]:
    if principal.kind == "student":
        # Students choose the committee a Mini topic goes to: their own department's, names only.
        department_id = principal.department_id if principal.department_id is not None else -1
    query = (
        select(Committee, Department).join(Department, Department.id == Committee.department_id).order_by(Department.code, Committee.name)
    )
    if department_id is not None:
        query = query.where(Committee.department_id == department_id)
    if programme:
        query = query.where(Committee.programme == programme)
    rows = list(db.execute(query))
    members = _members(db, [committee.id for committee, _ in rows])
    pools = dict(
        db.execute(
            select(BankEntry.committee_id, func.count())
            .where(BankEntry.committee_id.in_([committee.id for committee, _ in rows]), BankEntry.status == "approved")
            .group_by(BankEntry.committee_id)
        ).all()
    )
    return [_committee_out(c, d, members.get(str(c.id), []), pools.get(c.id, 0)) for c, d in rows]


def committee(db: Session, principal: Principal, committee_id: uuid.UUID) -> dict[str, Any]:
    _staff(principal)
    found = db.get(Committee, committee_id)
    if found is None:
        raise ApiError("This committee was not found.", 404)
    return next(c for c in committees(db, principal, found.department_id) if c["id"] == found.id)


def create_committee(db: Session, principal: Principal, data: dict[str, Any]) -> dict[str, Any]:
    department = db.get(Department, data["department_id"])
    if department is None or not department.active:
        raise ApiError("Choose a department.", 422)
    grant = permissions.require(principal, "committees.edit", Target(department_id=department.id, programme=data["programme"]))
    if data["kind"] == "department_project" and data["programme"] != "major":
        raise ApiError("The Department Project Committee approves Major Project student proposals (§6.6): choose Major.", 422)
    if data["kind"] == "steering" and data["programme"] != "mini":
        raise ApiError("Steering committees run Mini Projects: choose Mini.", 422)
    row = Committee(id=uuid7(), **data)
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if violated_constraint(exc) == "uq_committee_department_programme_name":
            raise ApiError(f"{department.code} already has a committee called {data['name']!r}.", 409) from exc
        raise
    audit.record(
        db,
        principal.audit_actor(grant),
        "committee.create",
        "committee",
        row.id,
        after={key: data[key] for key in ("programme", "kind", "domain", "name")},
        department_id=department.id,
    )
    db.commit()
    return _committee_out(row, department, [], 0)


def change_committee(db: Session, principal: Principal, committee_id: uuid.UUID, changes: dict[str, Any], reason: str) -> dict[str, Any]:
    row = db.get(Committee, committee_id, with_for_update=True)
    if row is None:
        raise ApiError("This committee was not found.", 404)
    grant = permissions.require(
        principal,
        "committees.edit",
        Target(department_id=row.department_id, programme=row.programme, committee_ids=frozenset({str(row.id)})),
    )
    before = {field: getattr(row, field) for field in changes}
    after = {field: value for field, value in changes.items() if before[field] != value}
    if not after:
        raise ApiError("Nothing to change.", 422)
    for field, value in after.items():
        setattr(row, field, value)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(f"The department already has a committee called {changes.get('name')!r}.", 409) from exc
    audit.record(
        db,
        principal.audit_actor(grant),
        "committee.change",
        "committee",
        row.id,
        before={field: before[field] for field in after},
        after=after,
        reason=reason,
        department_id=row.department_id,
    )
    db.commit()
    return committee(db, principal, row.id)

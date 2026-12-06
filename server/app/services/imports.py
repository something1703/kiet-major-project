"""Imports: upload → preview → commit → (undo). Phase 1 step 7; the Project Bank kind from Phase 2.

- preview stores the file and reports what would happen, row by row. Nothing else is written.
- commit reads the stored file again and plans again, against the database as it is now, so a preview that went stale
  (someone else imported or edited meanwhile) is never applied blindly. All rows are applied in one transaction, then
  logged: one import.commit entry plus one entry per changed record, written last to keep the log lock short.
- undo reverses a committed import while nothing uses its rows yet: updated fields go back only if nobody has changed
  them since, and created people are removed only if they have never signed in, been given a role or done anything.
  It is all or nothing. This is the one place people are removed rather than deactivated: they were added by mistake
  minutes ago and never used.
"""

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..imports.kinds import Kind
from ..imports.plan import Plan
from ..imports.registry import KINDS
from ..imports.sheet import read_sheet
from ..models import (
    AuditLog,
    BankEntry,
    BankTag,
    Batch,
    Department,
    File,
    ImportBatch,
    Person,
    RoleAssignment,
    Section,
    SimilarityOverride,
    Team,
    TeamMember,
    TeamMentor,
)
from ..permissions import Principal, Target
from . import audit, files
from . import bank as bank_service
from . import teams as team_service

MAX_REPORTED_PROBLEMS = 1000
SAMPLE_ROWS = 200
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# Person fields holding ids, stored as text in the undo record.
UUID_FIELDS = frozenset({"batch_id", "section_id"})
# Kinds whose service writes the log entries itself.
SELF_LOGGED = frozenset({"team"})
# What forming a team by import logs; anything else on the team since means it is in use.
TEAM_IMPORT_ACTIONS = ("team.create", "team.allocate", "team.mentor.assign", "contact_viewed")


def kind_or_404(name: str) -> Kind:
    kind = KINDS.get(name)
    if kind is None:
        raise ApiError(f"There is no {name!r} import. Choose one of: {', '.join(KINDS)}.", 404)
    return kind


def require_import(principal: Principal, kind: Kind) -> None:
    permissions.require_any(principal, kind.action)
    if kind.name == "roles":
        permissions.require_any(principal, "roles.assign")


def build_plan(db: Session, principal: Principal, kind: Kind, data: bytes) -> Plan:
    sheet = read_sheet(data, kind.columns, kind.sheet)
    plan = Plan(kind=kind.name, rows_total=len(sheet.rows), file_problems=list(sheet.problems))
    if not plan.file_problems:
        kind.plan(db, principal, sheet.rows, plan)
    return plan


def report(plan: Plan, applied: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the preview screen shows; stored in import_batch.errors (with what was applied, for undo)."""
    order = {"update": 0, "create": 1, "unchanged": 2}
    sample = sorted(plan.changes, key=lambda change: (order[change.action], change.row))[:SAMPLE_ROWS]
    return {
        "file": plan.file_problems,
        "rows": [{"row": p.row, "column": p.column, "message": p.message} for p in plan.problems[:MAX_REPORTED_PROBLEMS]],
        "problem_count": len(plan.problems),
        "counts": plan.counts(),
        "sample": [{"row": c.row, "action": c.action, "entity": c.entity, "label": c.label, "shown": c.shown} for c in sample],
        "applied": applied,
    }


def _rows_with_problems(plan: Plan) -> int:
    return len({problem.row for problem in plan.problems})


def preview(db: Session, principal: Principal, kind_name: str, filename: str, data: bytes) -> ImportBatch:
    kind = kind_or_404(kind_name)
    require_import(principal, kind)
    stored = files.store(db, principal.person_id, filename, XLSX, data)
    plan = build_plan(db, principal, kind, data)
    batch = ImportBatch(
        id=uuid7(),
        kind=kind.name,
        file_id=stored.id,
        status="previewed" if not plan.file_problems else "failed",
        rows_total=plan.rows_total,
        rows_ok=len(plan.changes),
        rows_error=_rows_with_problems(plan),
        errors=report(plan),
        created_by=principal.person_id,
    )
    db.add(batch)
    db.flush()
    audit.record(db, principal.audit_actor(), "import.preview", "import_batch", batch.id, after={"kind": kind.name, **plan.counts()})
    db.commit()
    return batch


def get_batch(db: Session, principal: Principal, batch_id: uuid.UUID, *, lock: bool = False) -> ImportBatch:
    if not any(permissions.has_any(principal, kind.action) for kind in KINDS.values()):
        permissions.require_any(principal, "people.import")
    batch = db.get(ImportBatch, batch_id, with_for_update=lock)
    if batch is None:
        raise ApiError("This import was not found.", 404)
    kind = kind_or_404(batch.kind)
    require_import(principal, kind)
    if batch.created_by != principal.person_id and not permissions.can(principal, kind.action, Target()):
        raise ApiError("This import was made by someone else.", 403, code="forbidden")
    return batch


def list_batches(db: Session, principal: Principal, limit: int = 20) -> list[ImportBatch]:
    """The caller's own imports; a super admin sees everyone's."""
    if not any(permissions.has_any(principal, kind.action) for kind in KINDS.values()):
        permissions.require_any(principal, "people.import")
    query = select(ImportBatch).order_by(ImportBatch.created_at.desc()).limit(limit)
    if not permissions.can(principal, "people.import", Target()):
        query = query.where(ImportBatch.created_by == principal.person_id)
    return list(db.scalars(query))


# ---------- Commit ----------


def commit(db: Session, principal: Principal, batch_id: uuid.UUID) -> ImportBatch:
    batch = get_batch(db, principal, batch_id, lock=True)
    if batch.status != "previewed":
        raise ApiError(f"This import is {batch.status}; only a previewed import can be saved.", 409)
    if batch.rows_error:
        raise ApiError("Some rows have problems. Fix them in the file and upload it again; nothing was saved.", 422, code="has_problems")
    kind = kind_or_404(batch.kind)
    require_import(principal, kind)
    plan = build_plan(db, principal, kind, files.read(db.get(File, batch.file_id)))
    if not plan.ok:
        batch.errors = report(plan)
        batch.rows_ok, batch.rows_error = len(plan.changes), _rows_with_problems(plan)
        db.commit()
        raise ApiError(
            "Something changed since the preview, and some rows now have problems. Nothing was saved: check the new preview.",
            409,
            code="stale_preview",
        )
    applied = _apply(db, principal, batch, plan)
    batch.status = "committed"
    batch.committed_at = datetime.now(UTC)
    batch.rows_ok, batch.rows_error = len(plan.changes), 0
    batch.errors = report(plan, applied)
    db.flush()
    _log(db, principal, batch, plan)
    db.commit()
    return batch


def _apply(db: Session, principal: Principal, batch: ImportBatch, plan: Plan) -> dict[str, Any]:
    created: dict[str, list[str]] = defaultdict(list)
    updated: list[dict[str, Any]] = []
    batches: dict[tuple[int, int], uuid.UUID] = {}
    for change in plan.changes:
        if change.action == "unchanged":
            continue
        match change.entity, change.action:
            case "department", "create":
                row = Department(code=change.values["code"], name=change.values["name"])
                db.add(row)
                db.flush()
                change.target_id = change.department_id = row.id
                created["department"].append(str(row.id))
            case "section", "create":
                key = (change.values["department_id"], change.values["admission_year"])
                batch_id = batches.get(key) or db.scalar(
                    select(Batch.id).where(Batch.department_id == key[0], Batch.admission_year == key[1])
                )
                if batch_id is None:
                    code = db.scalar(select(Department.code).where(Department.id == key[0]))
                    new_batch = Batch(id=uuid7(), department_id=key[0], admission_year=key[1], name=f"{code} {key[1]}")
                    db.add(new_batch)
                    db.flush()
                    batch_id = new_batch.id
                    created["batch"].append(str(batch_id))
                batches[key] = batch_id
                section = Section(id=uuid7(), batch_id=batch_id, name=change.values["name"])
                db.add(section)
                change.target_id = section.id
                created["section"].append(str(section.id))
            case "person", "create":
                person = Person(id=uuid7(), import_batch_id=batch.id, **change.values)
                db.add(person)
                change.target_id = person.id
                created["person"].append(str(person.id))
            case "role", "create":
                role = RoleAssignment(id=uuid7(), granted_by=principal.person_id, **change.values)
                db.add(role)
                change.target_id = role.id
                created["role"].append(str(role.id))
            case "person", "update":
                person = db.get(Person, change.target_id, with_for_update=True)
                for field, value in change.values.items():
                    setattr(person, field, value)
                person.import_batch_id = batch.id
                updated.append(
                    {"entity": "person", "id": str(person.id), "before": _jsonable(change.before), "after": _jsonable(change.values)}
                )
            case "team", "create":
                team = _create_team(db, principal, change.values)
                change.target_id = team.id
                created["team"].append(str(team.id))
            case "bank_entry", "create":
                entry = _create_bank_entry(db, principal, change.values)
                change.target_id = entry.id
                created["bank_entry"].append(str(entry.id))
            case "department", "update":
                department = db.get(Department, change.target_id, with_for_update=True)
                for field, value in change.values.items():
                    setattr(department, field, value)
                updated.append({"entity": "department", "id": str(department.id), "before": change.before, "after": change.values})
    try:
        db.flush()
    except IntegrityError as exc:
        # Someone saved the same person or code between this plan and the flush: nothing is half-applied.
        db.rollback()
        raise ApiError("Someone else changed the same records at the same moment. Nothing was saved: preview again.", 409) from exc
    departments = sorted(
        {change.department_id for change in plan.changes if change.action != "unchanged" and change.department_id is not None}
    )
    return {"created": dict(created), "updated": updated, "departments": departments}


def _create_team(db: Session, principal: Principal, values: dict[str, Any]):
    """Forms the team, then allocates and assigns as the screens do; those steps write their own log entries."""

    def as_id(value: str | None) -> uuid.UUID | None:
        return uuid.UUID(value) if value else None

    team = team_service.create(
        db,
        principal,
        run_id=uuid.UUID(values["run_id"]),
        members=[uuid.UUID(person_id) for person_id in values["members"]],
        leader_id=as_id(values["leader_id"]),
        committee_id=as_id(values["committee_id"]),
        size_exception_reason=values["size_exception_reason"],
        commit=False,
    )
    if values["bank_entry_id"]:
        team_service.allocate(
            db, principal, team.id, uuid.UUID(values["bank_entry_id"]), supervisor_id=as_id(values["supervisor_id"]), commit=False
        )
    elif values["supervisor_id"]:
        team_service.assign_mentor(db, principal, team.id, uuid.UUID(values["supervisor_id"]), "supervisor", None, None, commit=False)
    return team


def _create_bank_entry(db: Session, principal: Principal, values: dict[str, Any]) -> BankEntry:
    """One imported idea: numbered like any other, tagged, and with its repeat-check exceptions if imported approved."""
    fields = {key: value for key, value in values.items() if key != "matches"}
    fields["expert_faculty"] = [uuid.UUID(person_id) for person_id in fields["expert_faculty"]]
    department = db.get(Department, fields["department_id"])
    approved = fields["status"] == "approved"
    entry = BankEntry(
        id=uuid7(),
        code=bank_service.next_code(db, department),
        proposed_by=principal.person_id,
        reviewed_by=principal.person_id if approved else None,
        reviewed_at=datetime.now(UTC) if approved else None,
        review_remark="Imported as already approved by the department." if approved else None,
        **fields,
    )
    db.add(entry)
    db.flush()
    db.add_all(BankTag(bank_entry_id=entry.id, tag=tag) for tag in bank_service.tags_for(entry))
    db.add_all(
        SimilarityOverride(
            id=uuid7(),
            bank_entry_id=entry.id,
            matched_title=match["title"],
            matched_ref=match["ref"],
            score=match["score"],
            reason=fields["similarity_reason"],
            approved_by=principal.person_id,
        )
        for match in values["matches"]
    )
    db.flush()
    return entry


def _jsonable(values: dict[str, Any]) -> dict[str, Any]:
    return {key: str(value) if isinstance(value, uuid.UUID) else value for key, value in values.items()}


def _log(db: Session, principal: Principal, batch: ImportBatch, plan: Plan) -> None:
    """Written after every data change of the import, so the log lock is taken last and held briefly."""
    departments = {change.department_id for change in plan.changes if change.action != "unchanged"}
    action = kind_or_404(batch.kind).action
    scope = Target(department_id=next(iter(departments))) if len(departments) == 1 else Target()
    actor = principal.audit_actor(permissions.granting(principal, action, scope) or None)
    audit.record(
        db,
        actor,
        "import.commit",
        "import_batch",
        batch.id,
        after={"kind": batch.kind, **plan.counts()},
        department_id=departments.pop() if len(departments) == 1 else None,
    )
    for change in plan.changes:
        # Teams are logged by the team service as they are formed (team.create, team.allocate, team.mentor.assign).
        if change.action == "unchanged" or change.entity in SELF_LOGGED:
            continue
        audit.record(
            db,
            actor,
            f"import.{change.entity}.{change.action}",
            change.entity,
            change.target_id,
            before=_jsonable(change.before) or None,
            after=_jsonable(change.values),
            department_id=change.department_id,
        )


# ---------- Undo ----------


def undo(db: Session, principal: Principal, batch_id: uuid.UUID) -> ImportBatch:
    batch = get_batch(db, principal, batch_id, lock=True)
    if batch.status != "committed":
        raise ApiError(f"This import is {batch.status}; only a saved import can be undone.", 409)
    applied = (batch.errors or {}).get("applied") or {}
    created: dict[str, list[str]] = applied.get("created", {})
    updated: list[dict[str, Any]] = applied.get("updated", [])

    _check_scope(principal, batch, applied.get("departments", []))
    blockers = (
        _people_in_use(db, [uuid.UUID(value) for value in created.get("person", [])])
        + _bank_entries_in_use(db, created.get("bank_entry", []))
        + _teams_in_use(db, created.get("team", []))
        + _changed_since(db, updated)
        + _scopes_in_use(db, created.get("section", []), created.get("department", []))
    )
    if blockers:
        raise ApiError(
            "This import can no longer be undone: " + "; ".join(blockers) + ". Fix the records one by one instead.", 409, code="in_use"
        )

    now = datetime.now(UTC)
    for role_id in created.get("role", []):
        role = db.get(RoleAssignment, uuid.UUID(role_id), with_for_update=True)
        if role is not None and role.revoked_at is None:
            role.revoked_at, role.revoke_reason = now, "The import that gave this role was undone."
    for change in updated:
        row = _row(db, change, lock=True)
        for field, value in change["before"].items():
            setattr(row, field, uuid.UUID(value) if field in UUID_FIELDS and value is not None else value)
    try:
        _delete_teams(db, [uuid.UUID(value) for value in created.get("team", [])])
        entry_ids = [uuid.UUID(value) for value in created.get("bank_entry", [])]
        if entry_ids:
            db.execute(delete(SimilarityOverride).where(SimilarityOverride.bank_entry_id.in_(entry_ids)))
            db.execute(delete(BankTag).where(BankTag.bank_entry_id.in_(entry_ids)))
            db.execute(delete(BankEntry).where(BankEntry.id.in_(entry_ids)))
        for model, key in ((Person, "person"), (Section, "section"), (Batch, "batch")):
            ids = [uuid.UUID(value) for value in created.get(key, [])]
            if ids:
                db.execute(delete(model).where(model.id.in_(ids)))
        department_ids = [int(value) for value in created.get("department", [])]
        if department_ids:
            db.execute(delete(Department).where(Department.id.in_(department_ids)))
        batch.status, batch.undone_at = "undone", now
        db.flush()
    except IntegrityError as exc:
        # A foreign key still points at a row this import created (e.g. students imported later into its sections).
        db.rollback()
        raise ApiError("Some records from this import are now in use, so it can no longer be undone.", 409, code="in_use") from exc
    audit.record(
        db,
        principal.audit_actor(),
        "import.undo",
        "import_batch",
        batch.id,
        before={"created": {key: len(value) for key, value in created.items()}, "updated": len(updated)},
        reason="Import undone.",
        department_id=applied["departments"][0] if len(applied.get("departments", [])) == 1 else None,
    )
    db.commit()
    return batch


def _row(db: Session, change: dict[str, Any], *, lock: bool = False) -> Person | Department | None:
    """The person or department an undo record refers to."""
    if change["entity"] == "person":
        return db.get(Person, uuid.UUID(change["id"]), with_for_update=lock)
    return db.get(Department, int(change["id"]), with_for_update=lock)


def _check_scope(principal: Principal, batch: ImportBatch, departments: list[int]) -> None:
    """Undoing needs the same reach as importing: every department the import touched."""
    action = kind_or_404(batch.kind).action
    if permissions.can(principal, action, Target()):
        return
    if batch.kind in ("departments", "roles"):
        raise ApiError("Only a super admin can undo this import.", 403, code="forbidden")
    for department_id in departments:
        permissions.require(principal, action, Target(department_id=department_id))


def _people_in_use(db: Session, person_ids: list[uuid.UUID]) -> list[str]:
    if not person_ids:
        return []
    signed_in = db.scalar(select(func.count()).select_from(Person).where(Person.id.in_(person_ids), Person.consent_at.is_not(None))) or 0
    acted = db.scalar(select(func.count(func.distinct(AuditLog.actor_id))).where(AuditLog.actor_id.in_(person_ids))) or 0
    with_roles = db.scalar(select(func.count(func.distinct(RoleAssignment.person_id))).where(RoleAssignment.person_id.in_(person_ids))) or 0
    reasons = []
    if signed_in or acted:
        reasons.append(f"{max(signed_in, acted)} of the people it added have already used the portal")
    if with_roles:
        reasons.append(f"{with_roles} of the people it added have been given roles")
    return reasons


def _teams_in_use(db: Session, team_ids: list[str]) -> list[str]:
    if not team_ids:
        return []
    touched = (
        db.scalar(
            select(func.count(func.distinct(AuditLog.team_id))).where(
                AuditLog.team_id.in_([uuid.UUID(value) for value in team_ids]), AuditLog.action.not_in(TEAM_IMPORT_ACTIONS)
            )
        )
        or 0
    )
    return [f"{touched} of the teams it formed have been changed since"] if touched else []


def _delete_teams(db: Session, team_ids: list[uuid.UUID]) -> None:
    """Teams formed minutes ago and untouched since: their mentor roles, mentors, members and repeat exceptions go too."""
    if not team_ids:
        return
    roles = [role for role in db.scalars(select(TeamMentor.role_assignment_id).where(TeamMentor.team_id.in_(team_ids))) if role]
    db.execute(delete(TeamMentor).where(TeamMentor.team_id.in_(team_ids)))
    if roles:
        db.execute(delete(RoleAssignment).where(RoleAssignment.id.in_(roles)))
    db.execute(delete(TeamMember).where(TeamMember.team_id.in_(team_ids)))
    db.execute(delete(SimilarityOverride).where(SimilarityOverride.team_id.in_(team_ids)))
    db.execute(delete(Team).where(Team.id.in_(team_ids)))


def _bank_entries_in_use(db: Session, entry_ids: list[str]) -> list[str]:
    """An imported idea that anyone has since reviewed, changed or retired stays."""
    if not entry_ids:
        return []
    touched = (
        db.scalar(
            select(func.count(func.distinct(AuditLog.entity_id))).where(
                AuditLog.entity_type == "bank_entry", AuditLog.entity_id.in_(entry_ids), AuditLog.action.not_like("import.%")
            )
        )
        or 0
    )
    return [f"{touched} of the ideas it added have been reviewed or changed since"] if touched else []


def _changed_since(db: Session, updated: list[dict[str, Any]]) -> list[str]:
    changed = 0
    for change in updated:
        current = _row(db, change)
        if current is None or _jsonable({field: getattr(current, field) for field in change["after"]}) != change["after"]:
            changed += 1
    return [f"{changed} of the records it updated have been changed again since"] if changed else []


def _scopes_in_use(db: Session, section_ids: list[str], department_ids: list[str]) -> list[str]:
    """Roles point at sections and departments by id (no foreign key), so they are checked here."""
    conditions = []
    if section_ids:
        conditions.append((RoleAssignment.scope_type == "section") & RoleAssignment.scope_id.in_(section_ids))
    if department_ids:
        conditions.append((RoleAssignment.scope_type == "department") & RoleAssignment.scope_id.in_(department_ids))
    if not conditions:
        return []
    roles = (
        db.scalar(
            select(func.count())
            .select_from(RoleAssignment)
            .where(RoleAssignment.revoked_at.is_(None), conditions[0] if len(conditions) == 1 else conditions[0] | conditions[1])
        )
        or 0
    )
    return [f"{roles} roles have been given on the sections or departments it added"] if roles else []

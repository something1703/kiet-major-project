"""People and roles: listing within scope, role assignment, contact-view logging, consent."""

import uuid
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import Select, String, cast, false, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..config import get_settings
from ..db import violated_constraint
from ..errors import ApiError
from ..ids import uuid7
from ..imports import sheet
from ..models import AppSetting, AuditLog, Batch, Committee, Department, Panel, Person, Phase, RoleAssignment, Section, Team, TeamMember
from ..permissions import Principal, Target
from ..schemas.people import ConsentOut, PersonDetailOut, PersonOut, RoleAssignInput, RoleOut
from . import audit

# Shown until KIET approves its own text (Phase 5, DPDP); a super admin replaces it in app_setting "consent".
DEFAULT_CONSENT = {
    "version": "draft-1",
    "text": (
        "KIET Projects shows your name, roll number, department, section, email and phone number to your team members, "
        "your mentor and the staff who run your projects, so they can work with you. Your marks and remarks are shown "
        "to you and to the staff who give or review them. Every view of contact details and every change is recorded. "
        "Ask your project coordinator if anything about you is wrong."
    ),
}

SCOPES_IN_PHASE_1 = ("university", "department", "section", "committee")


# ---------- Reading ----------


def _with_labels(query: Select) -> Select:
    return (
        query.add_columns(Department.code, Batch.name, Section.name)
        .outerjoin(Department, Department.id == Person.department_id)
        .outerjoin(Batch, Batch.id == Person.batch_id)
        .outerjoin(Section, Section.id == Person.section_id)
    )


def person_out(person: Person, department: str | None, batch: str | None, section: str | None) -> dict[str, Any]:
    return {
        "id": person.id,
        "kind": person.kind,
        "name": person.name,
        "roll_no": person.roll_no,
        "employee_no": person.employee_no,
        "department": department,
        "batch": batch,
        "section": section,
        "active": person.active,
    }


def target_for_person(person: Person) -> Target:
    # Teams and committees join the target in Phase 2 (a mentor sees the people of their teams).
    return Target(department_id=person.department_id, section_id=str(person.section_id) if person.section_id else None)


def list_people(
    db: Session,
    principal: Principal,
    *,
    q: str | None = None,
    kind: str | None = None,
    department_id: int | None = None,
    section_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[PersonOut], int]:
    visible = permissions.scope_filter(principal, "people.view", department=Person.department_id, section=Person.section_id)
    conditions = [visible]
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                Person.name.ilike(pattern),
                cast(Person.email, String).ilike(pattern),
                Person.roll_no.ilike(pattern),
                Person.employee_no.ilike(pattern),
            )
        )
    if kind:
        conditions.append(Person.kind == kind)
    if department_id is not None:
        conditions.append(Person.department_id == department_id)
    if section_id is not None:
        conditions.append(Person.section_id == section_id)
    total = db.scalar(select(func.count()).select_from(Person).where(*conditions)) or 0
    rows = db.execute(_with_labels(select(Person)).where(*conditions).order_by(Person.name, Person.id).limit(limit).offset(offset)).all()
    return [PersonOut(**person_out(*row)) for row in rows], total


def get_person_row(db: Session, person_id: uuid.UUID) -> tuple[Person, str | None, str | None, str | None]:
    row = db.execute(_with_labels(select(Person)).where(Person.id == person_id)).first()
    if row is None:
        raise ApiError("This person was not found.", 404)
    return row[0], row[1], row[2], row[3]


def scope_label(db: Session, scope_type: str, scope_id: str | None) -> str:
    match scope_type:
        case "university":
            return "University"
        case "department":
            return db.scalar(select(Department.code).where(Department.id == int(scope_id or 0))) or f"Department {scope_id}"
        case "section":
            row = db.execute(
                select(Batch.name, Section.name).join(Batch, Batch.id == Section.batch_id).where(Section.id == uuid.UUID(scope_id or ""))
            ).first()
            return f"{row[0]} · {row[1]}" if row else "Section"
        case "committee":
            return db.scalar(select(Committee.name).where(Committee.id == uuid.UUID(scope_id or ""))) or "Committee"
        case "team":
            code = db.scalar(select(Team.code).where(Team.id == uuid.UUID(scope_id or "")))
            return f"Team {code}" if code else "Team"
        case "panel":
            row = db.execute(
                select(Panel.name, Phase.name).join(Phase, Phase.id == Panel.phase_id).where(Panel.id == uuid.UUID(scope_id or ""))
            ).first()
            return f"{row[0]} · {row[1]}" if row else "Panel"
    return f"{scope_type.title()} {scope_id}"


def roles_of(db: Session, person_id: uuid.UUID) -> list[RoleOut]:
    rows = db.scalars(
        select(RoleAssignment)
        .where(RoleAssignment.person_id == person_id, RoleAssignment.revoked_at.is_(None))
        .order_by(RoleAssignment.granted_at)
    )
    return [
        RoleOut(
            id=row.id,
            role=row.role,
            scope_type=row.scope_type,
            scope_id=row.scope_id,
            scope_label=scope_label(db, row.scope_type, row.scope_id),
            programme=row.programme,
            granted_at=row.granted_at,
        )
        for row in rows
    ]


def person_detail(db: Session, principal: Principal, person_id: uuid.UUID) -> PersonDetailOut:
    person, department, batch, section = get_person_row(db, person_id)
    oneself = person.id == principal.person_id
    target = target_for_person(person)
    if not oneself:
        permissions.require(principal, "people.view", target)
    show_contacts = oneself or permissions.can(principal, "people.contacts", target)
    if show_contacts and not oneself:
        log_contact_view(db, principal, person)
    return PersonDetailOut(
        **person_out(person, department, batch, section),
        email=person.email if show_contacts else None,
        phone=person.phone if show_contacts else None,
        roles=roles_of(db, person.id),
    )


def log_contact_view(db: Session, principal: Principal, person: Person) -> None:
    """Once per viewer per person per day (roles-and-permissions §3: contact views are logged)."""
    today = datetime.combine(datetime.now(UTC).date(), time.min, UTC)
    seen = db.scalar(
        select(AuditLog.id).where(
            AuditLog.action == "contact_viewed",
            AuditLog.entity_type == "person",
            AuditLog.entity_id == str(person.id),
            AuditLog.actor_id == principal.person_id,
            AuditLog.at >= today,
        )
    )
    if seen is None:
        grant = permissions.granting(principal, "people.contacts", target_for_person(person))
        audit.record(db, principal.audit_actor(grant), "contact_viewed", "person", person.id, department_id=person.department_id)
        db.commit()


# ---------- Roles ----------


def target_for_scope(db: Session, scope_type: str, scope_id: str | None, programme: str | None, role: str) -> Target:
    """The target of assigning `role` within a scope; refuses scopes that do not exist."""
    missing = ApiError("That scope does not exist.", 422)
    if scope_type not in SCOPES_IN_PHASE_1:
        raise ApiError(f"Roles on a {scope_type} are given with the {scope_type} itself, from Phase 2 on.", 422)
    if (scope_type == "university") != (scope_id is None):
        raise ApiError("Give a scope id for every scope except the university.", 422)
    try:
        match scope_type:
            case "university":
                return Target(programme=programme, role=role)
            case "department":
                department = db.get(Department, int(scope_id or ""))
                if department is None:
                    raise missing
                return Target(department_id=department.id, programme=programme, role=role)
            case "section":
                row = db.execute(
                    select(Section.id, Batch.department_id)
                    .join(Batch, Batch.id == Section.batch_id)
                    .where(Section.id == uuid.UUID(scope_id or ""))
                ).first()
                if row is None:
                    raise missing
                return Target(department_id=row.department_id, section_id=str(row.id), programme=programme, role=role)
            case "committee":
                committee = db.get(Committee, uuid.UUID(scope_id or ""))
                if committee is None:
                    raise missing
                return Target(
                    department_id=committee.department_id, committee_ids=frozenset({str(committee.id)}), programme=programme, role=role
                )
    except ValueError as exc:
        raise missing from exc
    raise missing


def _role_snapshot(row: RoleAssignment) -> dict[str, Any]:
    return {
        "person_id": row.person_id,
        "role": row.role,
        "scope_type": row.scope_type,
        "scope_id": row.scope_id,
        "programme": row.programme,
    }


def assign_role(db: Session, principal: Principal, data: RoleAssignInput) -> RoleAssignment:
    person = db.get(Person, data.person_id)
    if person is None:
        raise ApiError("This person was not found.", 404)
    if not person.active:
        raise ApiError("This person is not active. Reactivate them before giving them a role.", 422)
    if person.kind == "student":
        # Every role in the list is a staff role; being a student comes from the person's kind.
        raise ApiError("Students cannot hold staff roles.", 422)
    target = target_for_scope(db, data.scope_type, data.scope_id, data.programme, data.role)
    grant = permissions.require(principal, "roles.assign", target, entity=str(person.id))
    row = RoleAssignment(
        person_id=person.id,
        role=data.role,
        scope_type=data.scope_type,
        scope_id=data.scope_id,
        programme=data.programme,
        granted_by=principal.person_id,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if violated_constraint(exc) == "uq_role_assignment_active":
            raise ApiError("This person already has that role there.", 409) from exc
        raise
    audit.record(
        db,
        principal.audit_actor(grant),
        "roles.assign",
        "role_assignment",
        row.id,
        after=_role_snapshot(row),
        department_id=target.department_id,
    )
    db.commit()
    return row


def revoke_role(db: Session, principal: Principal, assignment_id: uuid.UUID, reason: str) -> RoleAssignment:
    row = db.get(RoleAssignment, assignment_id, with_for_update=True)
    if row is None or row.revoked_at is not None:
        raise ApiError("This role is not active.", 404)
    target = target_for_scope(db, row.scope_type, row.scope_id, row.programme, row.role)
    grant = permissions.require(principal, "roles.assign", target, entity=str(row.person_id))
    if row.person_id == principal.person_id and row.role == "super_admin":
        raise ApiError("You cannot remove your own super admin role. Ask another super admin.", 422)
    row.revoked_at = datetime.now(UTC)
    row.revoke_reason = reason
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "roles.revoke",
        "role_assignment",
        row.id,
        before=_role_snapshot(row),
        reason=reason,
        department_id=target.department_id,
    )
    db.commit()
    return row


def grant_out(db: Session, row: RoleAssignment) -> RoleOut:
    return RoleOut(
        id=row.id,
        role=row.role,
        scope_type=row.scope_type,
        scope_id=row.scope_id,
        scope_label=scope_label(db, row.scope_type, row.scope_id),
        programme=row.programme,
        granted_at=row.granted_at,
    )


# ---------- Consent ----------


def current_consent(db: Session) -> dict[str, str]:
    setting = db.get(AppSetting, "consent")
    value = setting.value if setting and isinstance(setting.value, dict) else DEFAULT_CONSENT
    return {"version": str(value.get("version", "")), "text": str(value.get("text", ""))}


def consent_out(db: Session, person: Person) -> ConsentOut:
    consent = current_consent(db)
    return ConsentOut(
        required=person.consent_version != consent["version"],
        version=consent["version"],
        text=consent["text"],
        accepted_at=person.consent_at,
    )


def accept_consent(db: Session, principal: Principal, person: Person, version: str) -> None:
    consent = current_consent(db)
    if version != consent["version"]:
        raise ApiError("The notice has changed since you opened it. Please read it again.", 409, code="consent_changed")
    before = {"consent_version": person.consent_version}
    person.consent_at = datetime.now(UTC)
    person.consent_version = version
    db.flush()
    audit.record(
        db,
        principal.audit_actor(),
        "me.consent",
        "person",
        person.id,
        before=before,
        after={"consent_version": version},
        department_id=person.department_id,
    )
    db.commit()


# ---------- A student's details (11 Dec 2026) ----------

EDITABLE = ("name", "roll_no", "phone", "email")


def _edit_grant(db: Session, principal: Principal, person: Person) -> permissions.Grant | None:
    """The grant to edit this student: as the guide of one of their current teams, or a super admin's."""
    from . import teams  # teams imports this module

    for team in db.scalars(
        select(Team).join(TeamMember, TeamMember.team_id == Team.id).where(TeamMember.person_id == person.id, TeamMember.left_at.is_(None))
    ):
        grant = teams.granting(db, principal, "people.edit", team)
        if grant is not None:
            return grant
    return permissions.granting(principal, "people.edit", target_for_person(person))


def edit_student(db: Session, principal: Principal, person_id: uuid.UUID, changes: dict[str, Any], reason: str) -> dict[str, Any]:
    """Name, roll number, phone or (super admin) sign-in email of a student, by their guide or a super admin, with a reason."""
    person = db.get(Person, person_id, with_for_update=True)
    if person is None or person.kind != "student":
        raise ApiError("This student was not found.", 404)
    grant = _edit_grant(db, principal, person)
    if grant is None:
        permissions.require(principal, "people.edit", target_for_person(person), entity=str(person.id))
    assert grant is not None
    changes = {k: (v.strip() if isinstance(v, str) else v) for k, v in changes.items() if k in EDITABLE and v is not None}
    if "email" in changes:
        if grant.role != "super_admin":
            raise ApiError("Only a super admin changes the email a student signs in with.", 403, code="forbidden")
        changes["email"] = changes["email"].lower()
        if "@" not in changes["email"]:
            raise ApiError("Enter a full email address.", 422)
    if changes.get("phone") == "":
        changes["phone"] = None
    before = {field: getattr(person, field) for field in changes}
    after = {field: value for field, value in changes.items() if before[field] != value}
    if not after:
        raise ApiError("Nothing to change.", 422)
    for field, value in after.items():
        setattr(person, field, value)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        which = violated_constraint(exc) or ""
        if "roll" in which:
            raise ApiError("Another student already has this roll number.", 409, code="duplicate") from exc
        if "email" in which:
            raise ApiError("Another account already uses this email.", 409, code="duplicate") from exc
        raise
    audit.record(
        db,
        principal.audit_actor(grant),
        "people.edit",
        "person",
        person.id,
        before={k: before[k] for k in after},
        after=after,
        reason=reason,
        department_id=person.department_id,
    )
    db.commit()
    # What the editor just set: they may change these details, so they see them back (a guide may not browse People).
    return {"id": person.id, "name": person.name, "roll_no": person.roll_no, "phone": person.phone, "email": person.email}


def create_student(db: Session, principal: Principal, data: dict[str, Any], reason: str) -> dict[str, Any]:
    """One student added by hand (12 Dec 2026): what the student import does for one row, for a student missing from the
    sheets. The section names the batch and department. people.import, in the section's department; logged with a reason."""
    found = db.execute(select(Section, Batch).join(Batch, Batch.id == Section.batch_id).where(Section.id == data["section_id"])).first()
    if found is None:
        raise ApiError("This section was not found.", 422)
    section, batch = found
    grant = permissions.require(principal, "people.import", Target(department_id=batch.department_id), entity="person")
    try:
        values = {
            "name": sheet.person_name(data["name"]),
            "roll_no": sheet.identifier(data["roll_no"], "roll number") if (data.get("roll_no") or "").strip() else None,
            "email": sheet.email(data["email"], get_settings().kiet_google_domain),
            "phone": sheet.phone(data.get("phone")),
        }
    except sheet.CellError as error:
        raise ApiError(str(error), 422) from error
    same_roll = Person.roll_no == values["roll_no"] if values["roll_no"] else false()
    clash = db.scalar(select(Person).where(or_(Person.email == values["email"], same_roll)))
    if clash is not None:
        same = "email" if clash.email == values["email"] else "roll number"
        raise ApiError(f"{clash.name} already has this {same} in the portal. Find them instead of adding them again.", 409, code="exists")
    person = Person(
        id=uuid7(),
        kind="student",
        department_id=batch.department_id,
        batch_id=batch.id,
        section_id=section.id,
        **values,
    )
    db.add(person)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "people.create",
        "person",
        person.id,
        after={**values, "kind": "student", "batch": batch.name, "section": section.name},
        reason=reason,
        department_id=batch.department_id,
    )
    db.commit()
    return {"id": person.id, "name": person.name, "roll_no": person.roll_no, "section": section.name}

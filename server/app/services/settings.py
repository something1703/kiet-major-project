"""Super-admin settings (Phase 1 step 8): departments, academic terms, feature flags, the release freeze.

Every change goes through permissions (settings.edit) and is in the activity log; renames and deactivations need a
reason (data-model §1: "renames are logged").
"""

import uuid
from datetime import date
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..db import violated_constraint
from ..errors import ApiError
from ..ids import uuid7
from ..models import AcademicTerm, AppSetting, Department, FeatureFlag, Person
from ..permissions import Principal
from . import audit, freeze

# The switches the plan names; later phases add theirs. A flag that is not listed here cannot be set.
FLAGS: dict[str, str] = {
    "bank.student_preferences": "Students can browse their programme's Project Bank and rank entries for allocation (Phase 2).",
    "judging.outside_room": "Judges can search for and score teams outside their own room, as at InnoTech26 (C20; off by default).",
    "geocam.student_capture": "The team, not only the judge, can take the presentation photo (C15; off by default).",
}


def _require(principal: Principal) -> permissions.Grant:
    return permissions.require(principal, "settings.edit", entity="settings")


# ---------- Departments ----------


def departments_with_counts(db: Session) -> list[dict[str, Any]]:
    people = dict(db.execute(select(Person.department_id, func.count()).group_by(Person.department_id)).all())
    return [
        {"id": d.id, "code": d.code, "name": d.name, "active": d.active, "people": people.get(d.id, 0)}
        for d in db.scalars(select(Department).order_by(Department.code))
    ]


def create_department(db: Session, principal: Principal, code: str, name: str) -> Department:
    grant = _require(principal)
    department = Department(code=code.strip().upper(), name=name.strip())
    db.add(department)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if violated_constraint(exc) == "uq_department_code":
            raise ApiError(f"There is already a department {code.strip().upper()}.", 409) from exc
        raise
    audit.record(
        db,
        principal.audit_actor(grant),
        "settings.department.create",
        "department",
        department.id,
        after={"code": department.code, "name": department.name},
        department_id=department.id,
    )
    db.commit()
    return department


def change_department(
    db: Session, principal: Principal, department_id: int, *, name: str | None, active: bool | None, reason: str
) -> Department:
    grant = _require(principal)
    department = db.get(Department, department_id, with_for_update=True)
    if department is None:
        raise ApiError("This department was not found.", 404)
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    if name is not None and name.strip() != department.name:
        before["name"], after["name"] = department.name, name.strip()
        department.name = name.strip()
    if active is not None and active != department.active:
        before["active"], after["active"] = department.active, active
        department.active = active
    if not after:
        raise ApiError("Nothing to change.", 422)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "settings.department.change",
        "department",
        department.id,
        before=before,
        after=after,
        reason=reason,
        department_id=department.id,
    )
    db.commit()
    return department


# ---------- Academic terms ----------


def terms(db: Session) -> list[AcademicTerm]:
    return list(db.scalars(select(AcademicTerm).order_by(AcademicTerm.starts_on.desc())))


def create_term(db: Session, principal: Principal, name: str, starts_on: date, ends_on: date) -> AcademicTerm:
    grant = _require(principal)
    if ends_on <= starts_on:
        raise ApiError("The term must end after it starts.", 422)
    term = AcademicTerm(id=uuid7(), name=name.strip(), starts_on=starts_on, ends_on=ends_on, current=False)
    db.add(term)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(f"There is already a term called {name.strip()!r}.", 409) from exc
    audit.record(
        db,
        principal.audit_actor(grant),
        "settings.term.create",
        "academic_term",
        term.id,
        after={"name": term.name, "starts_on": starts_on, "ends_on": ends_on},
    )
    db.commit()
    return term


def make_current(db: Session, principal: Principal, term_id: uuid.UUID, reason: str) -> AcademicTerm:
    grant = _require(principal)
    term = db.get(AcademicTerm, term_id, with_for_update=True)
    if term is None:
        raise ApiError("This term was not found.", 404)
    previous = db.scalar(select(AcademicTerm).where(AcademicTerm.current))
    if previous is not None and previous.id == term.id:
        raise ApiError("This is already the current term.", 422)
    # One current term at a time (a partial unique index): clear the old one first, in the same transaction.
    db.execute(update(AcademicTerm).where(AcademicTerm.current).values(current=False))
    term.current = True
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "settings.term.current",
        "academic_term",
        term.id,
        before={"current": previous.name if previous else None},
        after={"current": term.name},
        reason=reason,
    )
    db.commit()
    return term


# ---------- Feature flags ----------


def flags(db: Session) -> list[dict[str, Any]]:
    stored = {flag.key: flag for flag in db.scalars(select(FeatureFlag))}
    return [
        {
            "key": key,
            "description": description,
            "enabled": stored[key].enabled if key in stored else False,
            "note": stored[key].note if key in stored else "",
            "updated_at": stored[key].updated_at if key in stored else None,
        }
        for key, description in FLAGS.items()
    ]


def set_flag(db: Session, principal: Principal, key: str, enabled: bool, note: str) -> None:
    grant = _require(principal)
    if key not in FLAGS:
        raise ApiError(f"There is no switch called {key!r}.", 404)
    flag = db.get(FeatureFlag, key, with_for_update=True)
    before = {"enabled": flag.enabled, "note": flag.note} if flag else {"enabled": False, "note": ""}
    if flag is None:
        flag = FeatureFlag(key=key, enabled=enabled, note=note.strip(), updated_by=principal.person_id)
        db.add(flag)
    else:
        flag.enabled, flag.note, flag.updated_by = enabled, note.strip(), principal.person_id
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "settings.flag",
        "feature_flag",
        key,
        before=before,
        after={"enabled": enabled, "note": note.strip()},
        reason=note.strip(),
    )
    db.commit()


def flags_for_console(db: Session) -> list[dict[str, Any]]:
    """The switches, read without the super-admin check: the console has its own (developers only)."""
    stored = {flag.key: flag for flag in db.scalars(select(FeatureFlag))}
    return [{"key": key, "description": text, "enabled": stored[key].enabled if key in stored else False} for key, text in FLAGS.items()]


def flag_enabled(db: Session, key: str) -> bool:
    """For the features behind a switch."""
    flag = db.get(FeatureFlag, key)
    return bool(flag and flag.enabled)


# ---------- Policy values ----------

# Policy numbers and dates that are not tables of their own (CLAUDE.md: settings in the database, not constants in code).
# key → (what it is, kind, (lowest, highest) for numbers). A value that is not listed here cannot be set.
VALUES: dict[str, tuple[str, str, tuple[Any, ...] | None]] = {
    "bank.similarity_threshold": (
        "How alike two project titles must be (0 to 1, pg_trgm) before the repeat check asks for a justification.",
        "number",
        (0.3, 0.95),
    ),
    "mini.topic_deadline": (
        "Last day students can send a Mini Project topic to a committee (before the Semester 5 end-semester exams).",
        "date",
        None,
    ),
    "bank.max_preferences": (
        "How many Project Bank ideas a team may rank when the department lets teams state preferences.",
        "number",
        (1, 20),
    ),
    # C8: the "competent authority" of Major §7.3.
    "change_request.final_approver_role": (
        "Who gives the final approval of a Major Project change request (the competent authority, §7.3).",
        "choice",
        ("dean", "coordinator", "super_admin"),
    ),
    "change_request.mini_final_role": (
        "Who gives the final approval of a Mini Project change request, after the committee.",
        "choice",
        ("coordinator", "dean", "super_admin"),
    ),
}


def values(db: Session, principal: Principal) -> list[dict[str, Any]]:
    _require(principal)
    stored = {row.key: row for row in db.scalars(select(AppSetting).where(AppSetting.key.in_(VALUES)))}
    return [
        {
            "key": key,
            "description": description,
            "kind": kind,
            "options": list(bounds) if kind == "choice" and bounds else None,
            "value": stored[key].value if key in stored else None,
            "updated_at": stored[key].updated_at if key in stored else None,
        }
        for key, (description, kind, bounds) in VALUES.items()
    ]


def value(db: Session, key: str) -> Any:
    """A policy value, or None when it is not set."""
    row = db.get(AppSetting, key)
    return row.value if row else None


def set_value(db: Session, principal: Principal, key: str, new: Any, reason: str) -> None:
    grant = _require(principal)
    if key not in VALUES:
        raise ApiError(f"There is no setting called {key!r}.", 404)
    _, kind, bounds = VALUES[key]
    if new is not None:
        if kind == "number":
            if isinstance(new, bool) or not isinstance(new, int | float):
                raise ApiError("Enter a number.", 422)
            if bounds and not bounds[0] <= new <= bounds[1]:
                raise ApiError(f"Enter a number from {bounds[0]} to {bounds[1]}.", 422)
        elif kind == "choice":
            if new not in (bounds or ()):
                raise ApiError(f"Choose one of: {', '.join(bounds or ())}.", 422)
        elif kind == "date":
            try:
                new = date.fromisoformat(str(new)).isoformat()
            except ValueError as exc:
                raise ApiError("Enter a date like 2026-11-30.", 422) from exc
    elif kind in ("number", "choice"):
        raise ApiError("This setting needs a value.", 422)
    row = db.get(AppSetting, key, with_for_update=True)
    before = row.value if row else None
    if before == new:
        raise ApiError("Nothing to change.", 422)
    if row is None:
        db.add(AppSetting(key=key, value=new, updated_by=principal.person_id))
    else:
        row.value, row.updated_by = new, principal.person_id
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "settings.value",
        "app_setting",
        key,
        before={"value": before},
        after={"value": new},
        reason=reason,
    )
    db.commit()


# ---------- Freeze ----------


def set_release_freeze(db: Session, principal: Principal, on: bool, reason: str) -> dict[str, Any]:
    grant = _require(principal)
    return freeze.set_freeze(db, principal.audit_actor(grant), on, reason)

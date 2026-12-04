"""Rules the foundation migration puts in the database itself (Phase 1 step 3)."""

import uuid

import psycopg.errors
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db import violated_constraint
from app.models import Person, RoleAssignment


def unique_email() -> str:
    return f"t{uuid.uuid4().hex[:12]}@kiet.edu"


def person(db, **overrides) -> Person:
    values = {"kind": "faculty", "email": unique_email(), "name": "Test Person"} | overrides
    row = Person(**values)
    db.add(row)
    db.flush()
    return row


def test_extensions_are_installed(db):
    names = set(db.execute(text("SELECT extname FROM pg_extension")).scalars())
    assert {"citext", "pg_trgm"} <= names


def test_email_is_unique_whatever_the_case(db):
    email = unique_email()
    person(db, email=email)
    with pytest.raises(IntegrityError) as error:
        person(db, email=email.upper().replace("@KIET.EDU", "@kiet.edu"))
    assert violated_constraint(error.value) in ("uq_person_email", "ck_person_email")


def test_email_must_be_stored_lower_case(db):
    with pytest.raises(IntegrityError) as error:
        person(db, email="Mixed.Case@kiet.edu")
    assert violated_constraint(error.value) == "ck_person_email"


@pytest.mark.parametrize("phone", ["9876543210", "+9198765", "+447700900000"])
def test_phone_must_be_normalised(db, phone):
    with pytest.raises(IntegrityError) as error:
        person(db, phone=phone)
    assert violated_constraint(error.value) == "ck_person_phone"


def test_normalised_phone_is_accepted(db):
    assert person(db, phone="+919876543210").phone == "+919876543210"


def test_a_role_is_held_once_per_scope_and_programme_while_active(db):
    someone = person(db)
    db.add(RoleAssignment(person_id=someone.id, role="project_coordinator", scope_type="department", scope_id="3", programme="major"))
    db.flush()
    # The same role for the other programme is a different assignment.
    db.add(RoleAssignment(person_id=someone.id, role="project_coordinator", scope_type="department", scope_id="3", programme="mini"))
    db.flush()
    db.add(RoleAssignment(person_id=someone.id, role="project_coordinator", scope_type="department", scope_id="3", programme="major"))
    with pytest.raises(IntegrityError) as error:
        db.flush()
    assert violated_constraint(error.value) == "uq_role_assignment_active"


def test_a_revoked_role_can_be_granted_again_and_needs_a_reason(db):
    someone = person(db)
    db.execute(
        text(
            "INSERT INTO role_assignment (id, person_id, role, scope_type, revoked_at, revoke_reason) "
            "VALUES (:id, :person, 'super_admin', 'university', now(), 'left the post')"
        ),
        {"id": uuid.uuid4(), "person": someone.id},
    )
    db.add(RoleAssignment(person_id=someone.id, role="super_admin", scope_type="university"))
    db.flush()
    with pytest.raises(IntegrityError) as error:
        db.execute(
            text(
                "INSERT INTO role_assignment (id, person_id, role, scope_type, scope_id, revoked_at) "
                "VALUES (:id, :person, 'dean', 'department', '1', now())"
            ),
            {"id": uuid.uuid4(), "person": someone.id},
        )
    assert violated_constraint(error.value) == "ck_role_assignment_revoke_reason"


@pytest.mark.parametrize(
    ("scope_type", "scope_id"),
    [("university", "1"), ("department", None)],
)
def test_scope_id_is_required_except_for_the_university(db, scope_type, scope_id):
    someone = person(db)
    db.add(RoleAssignment(person_id=someone.id, role="dept_admin", scope_type=scope_type, scope_id=scope_id))
    with pytest.raises(IntegrityError) as error:
        db.flush()
    assert violated_constraint(error.value) == "ck_role_assignment_scope_id"


def test_unknown_role_is_refused(db):
    someone = person(db)
    db.add(RoleAssignment(person_id=someone.id, role="student", scope_type="university"))
    with pytest.raises(IntegrityError) as error:
        db.flush()
    assert violated_constraint(error.value) == "ck_role_assignment_role"


def test_only_one_current_academic_term(db):
    db.execute(text("UPDATE academic_term SET current = false"))
    insert = text("INSERT INTO academic_term (id, name, starts_on, ends_on, current) VALUES (:id, :name, '2026-07-01', '2026-12-31', true)")
    db.execute(insert, {"id": uuid.uuid4(), "name": f"term {uuid.uuid4().hex[:6]}"})
    with pytest.raises(IntegrityError) as error:
        db.execute(insert, {"id": uuid.uuid4(), "name": f"term {uuid.uuid4().hex[:6]}"})
    assert violated_constraint(error.value) == "uq_academic_term_current"


def test_app_role_cannot_change_the_schema(db):
    with pytest.raises(DBAPIError) as error:
        db.execute(text("ALTER TABLE person ADD COLUMN sneaky text"))
    assert isinstance(error.value.orig, psycopg.errors.InsufficientPrivilege)

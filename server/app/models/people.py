"""People and their roles (data-model.md §1)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text, Uuid, func, text
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import PROGRAMMES, created_at, one_of, updated_at, uuid_pk

PERSON_KINDS = ("student", "faculty", "external")

# Students have no row here: being a student comes from person.kind. Developers come from configuration.
ROLES = (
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
SCOPE_TYPES = ("university", "department", "section", "committee", "panel", "team")


class Person(Base):
    """One row per human. Never deleted: deactivated, so history stays whole."""

    __tablename__ = "person"
    __table_args__ = (
        one_of("kind", PERSON_KINDS),
        # Compared as text: citext would make "A" = "a" true and let mixed case through.
        CheckConstraint("email::text = lower(email::text) AND email::text LIKE '%_@_%'", name="email"),
        CheckConstraint(r"phone IS NULL OR phone ~ '^\+91[0-9]{10}$'", name="phone"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(10))
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    name: Mapped[str] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(13))
    department_id: Mapped[int | None] = mapped_column(SmallInteger, ForeignKey("department.id"))
    roll_no: Mapped[str | None] = mapped_column(String(32), unique=True)
    employee_no: Mapped[str | None] = mapped_column(String(32), unique=True)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("batch.id"))
    section_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("section.id"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The version of the consent text (app_setting "consent") the person accepted; a new version asks again.
    consent_version: Mapped[str | None] = mapped_column(String(32))
    # Raised to sign a person out everywhere (their sessions stop refreshing).
    session_version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    # use_alter: import_batch.created_by points back at person.
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("import_batch.id", use_alter=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class RoleAssignment(Base):
    """A role held within a scope, optionally for one programme. Active while revoked_at is null; never deleted."""

    __tablename__ = "role_assignment"
    __table_args__ = (
        one_of("role", ROLES),
        one_of("scope_type", SCOPE_TYPES),
        one_of("programme", PROGRAMMES, nullable=True),
        CheckConstraint("(scope_type = 'university') = (scope_id IS NULL)", name="scope_id"),
        CheckConstraint("revoked_at IS NULL OR revoke_reason IS NOT NULL", name="revoke_reason"),
        Index(
            "uq_role_assignment_active",
            "person_id",
            "role",
            "scope_type",
            func.coalesce(text("scope_id"), ""),
            func.coalesce(text("programme"), ""),
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_role_assignment_scope", "scope_type", "scope_id", postgresql_where=text("revoked_at IS NULL")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), index=True)
    role: Mapped[str] = mapped_column(String(24))
    scope_type: Mapped[str] = mapped_column(String(12))
    # Text because department ids are smallint and the other scopes are UUIDs; no FK, the target depends on scope_type.
    scope_id: Mapped[str | None] = mapped_column(String(40))
    programme: Mapped[str | None] = mapped_column(String(8))
    # Null: granted by the system (the first super admin, `kpp admin add`).
    granted_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoke_reason: Mapped[str | None] = mapped_column(Text)

"""Registration (docs/plan/07-registration-and-messages.md): students who are not yet on the list register their account,
students register their teams, and staff send messages to groups of students."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import CITEXT, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import created_at, one_of, updated_at, uuid_pk

WINDOW_KINDS = ("account", "team")
REGISTRATION_STATUSES = ("pending", "approved", "rejected")
TEAM_REQUEST_STATUSES = ("open", "submitted", "approved", "rejected", "withdrawn")
TEAM_REQUEST_MEMBER_STATUSES = ("invited", "accepted", "declined")


class RegistrationWindow(Base):
    """When students of a programme run's batch may register their accounts ("account") or their teams ("team"). Without
    a window, self-registration is closed: the department opens it on purpose."""

    __tablename__ = "registration_window"
    __table_args__ = (
        one_of("kind", WINDOW_KINDS),
        UniqueConstraint("programme_run_id", "kind", name="uq_registration_window_run_kind"),
        CheckConstraint("closes_at > opens_at", name="closes_after_opens"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    programme_run_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("programme_run.id"))
    kind: Mapped[str] = mapped_column(String(8))
    opens_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    note: Mapped[str] = mapped_column(Text, server_default=text("''"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class StudentRegistration(Base):
    """A KIET student who signed in with Google but was not on the list, asking for an account. Approving it creates the
    person; until then nobody is created. One row per email: a rejected student may correct it and send it again."""

    __tablename__ = "student_registration"
    __table_args__ = (
        one_of("status", REGISTRATION_STATUSES),
        CheckConstraint("email::text = lower(email::text) AND email::text LIKE '%_@_%'", name="email"),
        CheckConstraint(r"phone IS NULL OR phone ~ '^\+91[0-9]{10}$'", name="phone"),
        Index("ix_student_registration_department_status", "department_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    # The name on the Google account, kept beside the name the student typed.
    google_name: Mapped[str] = mapped_column(Text, server_default=text("''"))
    name: Mapped[str] = mapped_column(Text)
    roll_no: Mapped[str] = mapped_column(String(32))
    phone: Mapped[str | None] = mapped_column(String(13))
    department_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("department.id"))
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batch.id"))
    section_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("section.id"))
    status: Mapped[str] = mapped_column(String(8), server_default=text("'pending'"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    person_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class TeamRequest(Base):
    """A team its leader asks for: members accept in the portal, then a coordinator approves and the team is formed
    through the same checks as a team formed by staff. Students still never create a team themselves."""

    __tablename__ = "team_request"
    __table_args__ = (
        one_of("status", TEAM_REQUEST_STATUSES),
        Index("ix_team_request_run_status", "programme_run_id", "status"),
        # One live request per leader per run.
        Index(
            "uq_team_request_live_leader",
            "programme_run_id",
            "leader_id",
            unique=True,
            postgresql_where=text("status IN ('open', 'submitted')"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    programme_run_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("programme_run.id"))
    leader_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    title: Mapped[str] = mapped_column(Text, server_default=text("''"))
    size_exception_reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), server_default=text("'open'"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    team_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("team.id"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class TeamRequestMember(Base):
    __tablename__ = "team_request_member"
    __table_args__ = (one_of("status", TEAM_REQUEST_MEMBER_STATUSES), Index("ix_team_request_member_person", "person_id"))

    request_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team_request.id"), primary_key=True)
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(8), server_default=text("'invited'"))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Broadcast(Base):
    """A message staff sent to a group of students (a department, batch, section, run's students without a team, or
    chosen teams). Each recipient gets a notification and an email; this row is the sender's history."""

    __tablename__ = "broadcast"
    __table_args__ = (Index("ix_broadcast_department_created", "department_id", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    sent_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    department_id: Mapped[int | None] = mapped_column(SmallInteger, ForeignKey("department.id"))
    audience: Mapped[dict[str, Any]] = mapped_column(JSONB)
    audience_label: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(Text)
    recipients: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at()

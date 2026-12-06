"""Teams, members and mentors (data-model §4; Phase 2 step 4)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, SmallInteger, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import PROGRAMMES, created_at, one_of, updated_at, uuid_pk

TEAM_STATUSES = ("forming", "active", "withdrawn", "completed")
# policy-rules §1.3: the three ways a project is interdisciplinary (§6.7).
INTERDISCIPLINARY_TYPES = ("inter_dept_students", "cross_dept_cosupervisor", "cross_dept_adoption")
MENTOR_KINDS = ("supervisor", "co_supervisor")


class Team(Base):
    __tablename__ = "team"
    __table_args__ = (
        one_of("programme", PROGRAMMES),
        one_of("status", TEAM_STATUSES),
        one_of("interdisciplinary_type", INTERDISCIPLINARY_TYPES, nullable=True),
        Index("ix_team_department_programme", "department_id", "programme"),
        Index("ix_team_title_trgm", "title", postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"}),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # MJ26-IT-014 / MN26-IT-003: programme, academic year it was formed, owning department, number.
    code: Mapped[str] = mapped_column(String(24), unique=True)
    programme_run_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("programme_run.id"))
    # The owning department: its run, phases, team code and KPI credit (a team may have students of several).
    department_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("department.id"))
    programme: Mapped[str] = mapped_column(String(8))
    # Empty until a project is allocated (or a Mini student topic approved).
    title: Mapped[str] = mapped_column(Text, server_default=text("''"))
    bank_entry_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("bank_entry.id"))
    # Mini: the steering committee that guides it instead of one supervisor.
    committee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("committee.id"))
    status: Mapped[str] = mapped_column(String(10), server_default=text("'forming'"))
    # Mini: more members than the preferred size only "in special cases" (guidelines §1).
    size_exception_reason: Mapped[str | None] = mapped_column(Text)
    interdisciplinary_type: Mapped[str | None] = mapped_column(String(32))
    interdisciplinary_claim: Mapped[str | None] = mapped_column(Text)
    interdisciplinary_confirmed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    interdisciplinary_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interdisciplinary_remark: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class TeamMember(Base):
    __tablename__ = "team_member"
    __table_args__ = (
        one_of("role", ("leader", "member")),
        one_of("programme", PROGRAMMES),
        # Each student is in one active team per programme (Phase 2 step 4).
        Index("uq_team_member_active", "person_id", "programme", unique=True, postgresql_where=text("left_at IS NULL")),
        Index("ix_team_member_team", "team_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    programme: Mapped[str] = mapped_column(String(8))
    role: Mapped[str] = mapped_column(String(8), server_default=text("'member'"))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    left_reason: Mapped[str | None] = mapped_column(Text)


class TeamMentor(Base):
    __tablename__ = "team_mentor"
    __table_args__ = (
        one_of("kind", MENTOR_KINDS),
        # One current supervisor per team; co-supervisors may be several.
        Index("uq_team_mentor_supervisor", "team_id", unique=True, postgresql_where=text("kind = 'supervisor' AND to_at IS NULL")),
        Index("ix_team_mentor_person", "person_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    kind: Mapped[str] = mapped_column(String(16))
    # The mentor role on the team this assignment gave (revoked when it ends).
    role_assignment_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("role_assignment.id"))
    from_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    to_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A co-supervisor's contribution, for the interdisciplinary rule (§6.7).
    contribution: Mapped[str | None] = mapped_column(Text)


class BankPreference(Base):
    """A team's ranking of approved ideas, if the department lets teams choose (Phase 2 step 5, switch
    bank.student_preferences). "Suggest allocation" reads it; nothing is allocated automatically."""

    __tablename__ = "bank_preference"
    __table_args__ = (UniqueConstraint("team_id", "rank", name="uq_bank_preference_team_rank"),)

    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"), primary_key=True)
    bank_entry_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("bank_entry.id"), primary_key=True)
    rank: Mapped[int] = mapped_column(SmallInteger)
    saved_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))

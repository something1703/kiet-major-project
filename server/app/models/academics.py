"""Academic structure: departments, terms, batches, sections, committees, programme runs (data-model.md §1, §2)."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import PROGRAMMES, created_at, one_of, updated_at, uuid_pk


class Department(Base):
    __tablename__ = "department"

    id: Mapped[int] = mapped_column(SmallInteger, Identity(), primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    name: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class AcademicTerm(Base):
    __tablename__ = "academic_term"
    __table_args__ = (
        CheckConstraint("ends_on > starts_on", name="dates"),
        # At most one current term.
        Index("uq_academic_term_current", "current", unique=True, postgresql_where=text("current")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(Text, unique=True)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    current: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Batch(Base):
    """Students admitted in one year, in one department."""

    __tablename__ = "batch"
    __table_args__ = (
        UniqueConstraint("department_id", "admission_year", name="uq_batch_department_year"),
        CheckConstraint("admission_year BETWEEN 2000 AND 2100", name="admission_year"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    department_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("department.id"))
    admission_year: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Section(Base):
    __tablename__ = "section"
    __table_args__ = (UniqueConstraint("batch_id", "name", name="uq_section_batch_name"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batch.id"))
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Committee(Base):
    """A Mini domain steering committee, or the Major Department Project Committee (§6.6). Members are role assignments."""

    __tablename__ = "committee"
    __table_args__ = (
        one_of("programme", PROGRAMMES),
        one_of("kind", ("steering", "department_project")),
        UniqueConstraint("department_id", "programme", "name", name="uq_committee_department_programme_name"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    department_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("department.id"))
    programme: Mapped[str] = mapped_column(String(8))
    kind: Mapped[str] = mapped_column(String(24))
    domain: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class ProgrammeRun(Base):
    """One programme (Mini or Major) for one batch. Team sizes and penalty switches are entered by a super admin: they are
    policy numbers, so the database holds no defaults for them."""

    __tablename__ = "programme_run"
    __table_args__ = (
        one_of("programme", PROGRAMMES),
        one_of("status", ("planned", "active", "closed")),
        UniqueConstraint("programme", "batch_id", name="uq_programme_run_programme_batch"),
        CheckConstraint("team_min >= 1 AND team_max >= team_min", name="team_size"),
        CheckConstraint("team_preferred IS NULL OR team_preferred BETWEEN team_min AND team_max", name="team_preferred"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    programme: Mapped[str] = mapped_column(String(8))
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batch.id"))
    name: Mapped[str] = mapped_column(Text)
    team_min: Mapped[int] = mapped_column(SmallInteger)
    team_max: Mapped[int] = mapped_column(SmallInteger)
    team_preferred: Mapped[int | None] = mapped_column(SmallInteger)
    penalty_project_on: Mapped[bool] = mapped_column(Boolean)
    penalty_members_on: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(8), server_default=text("'planned'"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

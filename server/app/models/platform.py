"""Platform tables: files, imports, jobs, rate limits, settings, flags, the activity log (data-model.md §7)."""

import uuid
from datetime import date, datetime
from typing import Any, ClassVar

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    FetchedValue,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import created_at, one_of, updated_at, uuid_pk


class File(Base):
    """An uploaded file. The content lives on disk under FILES_DIR, addressed by its SHA-256."""

    __tablename__ = "file"

    id: Mapped[uuid.UUID] = uuid_pk()
    sha256: Mapped[str] = mapped_column(CHAR(64), index=True)
    name: Mapped[str] = mapped_column(Text)
    mime: Mapped[str] = mapped_column(String(128))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()


class ImportBatch(Base):
    """One upload of an import sheet: previewed, then committed, maybe undone."""

    __tablename__ = "import_batch"
    __table_args__ = (one_of("status", ("previewed", "committed", "undone", "failed")),)

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(32))
    file_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("file.id"))
    status: Mapped[str] = mapped_column(String(10), server_default=text("'previewed'"))
    rows_total: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    rows_ok: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    rows_error: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    errors: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Job(Base):
    """Background work for the worker (architecture §7): picked with FOR UPDATE SKIP LOCKED."""

    __tablename__ = "job"
    __table_args__ = (
        one_of("status", ("queued", "running", "done", "failed")),
        Index("ix_job_due", "run_at", postgresql_where=text("status = 'queued'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    kind: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # A retried or repeated event never queues the same job twice.
    dedupe_key: Mapped[str | None] = mapped_column(Text, unique=True)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    status: Mapped[str] = mapped_column(String(8), server_default=text("'queued'"))
    last_error: Mapped[str | None] = mapped_column(Text)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class RateLimit(Base):
    __tablename__ = "rate_limit"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, server_default=text("0"))


class AppSetting(Base):
    __tablename__ = "app_setting"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    updated_at: Mapped[datetime] = updated_at()


class FeatureFlag(Base):
    __tablename__ = "feature_flag"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    note: Mapped[str] = mapped_column(Text, server_default=text("''"))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    updated_at: Mapped[datetime] = updated_at()


class AuditLog(Base):
    """The activity log (architecture §4). Append-only: kpp_app may only INSERT and SELECT, and a trigger refuses UPDATE,
    DELETE and TRUNCATE for every role. A BEFORE INSERT trigger sets id, at, prev_hash and hash under a lock, so the chain
    is built by the database. Written only by services.audit.record, inside the transaction of the change it describes."""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_entity", "entity_type", "entity_id"),
        Index("ix_audit_log_team_id", "team_id"),
        Index("ix_audit_log_actor_id", "actor_id"),
        Index("ix_audit_log_department_id", "department_id"),
        Index("ix_audit_log_at", "at"),
    )
    # Read id, at and the hashes back from the INSERT (RETURNING), since the trigger sets them.
    __mapper_args__: ClassVar[dict[str, Any]] = {"eager_defaults": True}

    # Nobody chooses ids: the trigger draws them from audit_log_id_seq inside the lock, so ids follow the chain.
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False, server_default=FetchedValue())
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=FetchedValue())
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    # "system", "developer:<email>" or the person's name at the time.
    actor_label: Mapped[str] = mapped_column(Text)
    actor_role: Mapped[str | None] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[str | None] = mapped_column(String(40))
    # No foreign key: team arrives in Phase 2, and the log never changes shape for it.
    team_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    department_id: Mapped[int | None] = mapped_column(SmallInteger)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(String(45))
    request_id: Mapped[str | None] = mapped_column(String(64))
    prev_hash: Mapped[str] = mapped_column(CHAR(64), server_default=FetchedValue())
    hash: Mapped[str] = mapped_column(CHAR(64), unique=True, server_default=FetchedValue())


class LogAnchor(Base):
    """The day's last activity-log hash, also sent off the server (email and off-site store)."""

    __tablename__ = "log_anchor"

    date: Mapped[date] = mapped_column(Date, primary_key=True)
    last_id: Mapped[int] = mapped_column(BigInteger)
    last_hash: Mapped[str] = mapped_column(CHAR(64))
    sent_to: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class KpiSnapshot(Base):
    """A KPI's value for a department on a day (Phase 5 step 1): written nightly so dashboards show trends."""

    __tablename__ = "kpi_snapshot"
    __table_args__ = (UniqueConstraint("taken_on", "department_id", "key", name="uq_kpi_snapshot_day_department_key"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    taken_on: Mapped[date] = mapped_column(Date)
    department_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("department.id"))
    key: Mapped[str] = mapped_column(String(32))
    numerator: Mapped[int] = mapped_column(Integer)
    denominator: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at()


class Feedback(Base):
    """Feedback on a phase or the portal (Phase 5 step 2; Major Policy §13): one per person per phase."""

    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        UniqueConstraint("person_id", "phase_id", name="uq_feedback_person_phase"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    # The role they answered as: student, mentor, judge, coordinator...
    role: Mapped[str] = mapped_column(String(24))
    phase_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("phase.id"))
    department_id: Mapped[int | None] = mapped_column(SmallInteger, ForeignKey("department.id"))
    rating: Mapped[int] = mapped_column(SmallInteger)
    worked: Mapped[str] = mapped_column(Text, server_default=text("''"))
    improve: Mapped[str] = mapped_column(Text, server_default=text("''"))
    created_at: Mapped[datetime] = created_at()

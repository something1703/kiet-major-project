"""Department events and the schedule (docs/plan/06-events-and-schedule.md): the event, and for a marked event its
criteria, assessors, attendance and marks."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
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

EVENT_KINDS = ("presentation", "review", "submission", "workshop", "orientation", "meeting", "other")
EVENT_STATUSES = ("draft", "published", "cancelled")


class Event(Base):
    """Something that happens at a time, for a department's students (or the University's). A presentation may name an
    assessment phase, so each team also sees its own slot."""

    __tablename__ = "event"
    __table_args__ = (
        one_of("kind", EVENT_KINDS),
        one_of("status", EVENT_STATUSES),
        one_of("programme", PROGRAMMES, nullable=True),
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="ends_after_start"),
        CheckConstraint("link IS NULL OR link LIKE 'https://%'", name="link_https"),
        Index("ix_event_department_starts", "department_id", "starts_at"),
        Index("ix_event_starts", "starts_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Empty: University-wide.
    department_id: Mapped[int | None] = mapped_column(SmallInteger, ForeignKey("department.id"))
    # Empty: both programmes.
    programme: Mapped[str | None] = mapped_column(String(8))
    # Empty: every batch of the department.
    batch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("batch.id"))
    phase_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("phase.id"))
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default=text("''"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    room_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("room.id"))
    venue: Mapped[str] = mapped_column(Text, server_default=text("''"))
    link: Mapped[str | None] = mapped_column(Text)
    notify_staff: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(10), server_default=text("'draft'"))
    # Raised by each change people are told about; notification keys carry it, so each version is told once.
    version: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    # A marked event (docs/plan/06 §7): its total, chosen by the admin who creates it; split into event_criterion rows.
    max_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    marks_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    marks_released_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class EventCriterion(Base):
    """One line of a marked event's rubric. Their maxima add up to the event's max_marks."""

    __tablename__ = "event_criterion"
    __table_args__ = (CheckConstraint("max_marks > 0", name="max_marks_positive"), Index("ix_event_criterion_event", "event_id"))

    id: Mapped[uuid.UUID] = uuid_pk()
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("event.id"))
    title: Mapped[str] = mapped_column(Text)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    sort: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))


class EventAssessor(Base):
    """Who takes the event: marks attendance and, for a marked event, gives marks. Any staff member, named per event."""

    __tablename__ = "event_assessor"

    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("event.id"), primary_key=True)
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), primary_key=True)
    added_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    added_at: Mapped[datetime] = created_at()


class EventAttendance(Base):
    """Present, absent or on leave; no row means not marked yet. Each change is in the activity log."""

    __tablename__ = "event_attendance"
    __table_args__ = (one_of("status", ("present", "absent", "leave")),)

    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("event.id"), primary_key=True)
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(8))
    marked_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    marked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


class EventMark(Base):
    """One assessor's mark for one student on one criterion of an event. Totals are computed, never stored. The
    database refuses a mark outside 0 to the criterion's maximum (trigger event_mark_guard)."""

    __tablename__ = "event_mark"
    __table_args__ = (
        UniqueConstraint("criterion_id", "student_id", "assessor_id", name="uq_event_mark_criterion_student_assessor"),
        Index("ix_event_mark_event", "event_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("event.id"))
    criterion_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("event_criterion.id"))
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    assessor_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    value: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class EventRemark(Base):
    """An assessor's remark on a student for the event; students read it with the marks once released."""

    __tablename__ = "event_remark"

    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("event.id"), primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), primary_key=True)
    assessor_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = updated_at()

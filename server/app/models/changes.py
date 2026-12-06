"""Change requests and penalties (data-model §4; Phase 2 step 7; Major Project Policy §7.3, §15.3)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, SmallInteger, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import created_at, one_of, updated_at, uuid_pk

CHANGE_KINDS = ("project", "title", "members", "mentor")
CHANGE_STATUSES = ("pending", "approved", "rejected", "applied", "withdrawn")


class ChangeRequest(Base):
    __tablename__ = "change_request"
    __table_args__ = (
        one_of("kind", CHANGE_KINDS),
        one_of("status", CHANGE_STATUSES),
        Index("ix_change_request_team", "team_id"),
        # One open request of a kind per team: a second waits until the first is decided.
        Index("uq_change_request_open", "team_id", "kind", unique=True, postgresql_where=text("status IN ('pending', 'approved')")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    kind: Mapped[str] = mapped_column(String(8))
    # What should change: {bank_entry_id} · {title} · {add: [person ids], remove: [person ids]} · {person_id}.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Step 1 of §7.3: the students' written justification.
    reason: Mapped[str] = mapped_column(Text)
    requested_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    status: Mapped[str] = mapped_column(String(10), server_default=text("'pending'"))
    # Fixed at the final approval: the semester then decides the penalty (§7.3).
    semester_at_decision: Mapped[int | None] = mapped_column(SmallInteger)
    penalty_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    exempted: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    exemption_reason: Mapped[str | None] = mapped_column(Text)
    applied_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class ChangeRequestStep(Base):
    __tablename__ = "change_request_step"
    __table_args__ = (
        one_of("decision", ("recommend", "approve", "reject"), nullable=True),
        UniqueConstraint("request_id", "step_no", name="uq_change_request_step_request_step"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    request_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("change_request.id"))
    step_no: Mapped[int] = mapped_column(SmallInteger)
    # supervisor · committee · coordinator (project coordinator or department admin) · dean · super_admin
    required_role: Mapped[str] = mapped_column(String(24))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    decision: Mapped[str | None] = mapped_column(String(10))
    remark: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Penalty(Base):
    """Shown as its own line in results (Phase 4): percent of the Phase I total (C7, C21)."""

    __tablename__ = "penalty"
    __table_args__ = (Index("ix_penalty_team", "team_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    # None: the whole team.
    person_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    change_request_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("change_request.id"))
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    base: Mapped[str] = mapped_column(String(16), server_default=text("'major_phase1'"))
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    waived_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    waived_reason: Mapped[str | None] = mapped_column(Text)
    waived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

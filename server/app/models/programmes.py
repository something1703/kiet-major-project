"""Programme policy that a super admin edits (data-model §2): penalty rules. Programme runs live in academics.py."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, SmallInteger, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import PROGRAMMES, created_at, one_of, updated_at, uuid_pk

PENALTY_KINDS = ("project", "title", "members")


class PenaltyRule(Base):
    """Major §7.3: a change approved in a semester costs this percentage (policy-rules §1.6, seeded 5/10/15)."""

    __tablename__ = "penalty_rule"
    __table_args__ = (
        one_of("programme", PROGRAMMES),
        one_of("applies_to", PENALTY_KINDS),
        UniqueConstraint("programme", "semester", "applies_to", name="uq_penalty_rule_programme_semester_kind"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    programme: Mapped[str] = mapped_column(String(8))
    semester: Mapped[int] = mapped_column(SmallInteger)
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    applies_to: Mapped[str] = mapped_column(String(8))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

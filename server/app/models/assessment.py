"""Rubrics (data-model §2; Phase 4 step 1): phase templates seeded from the policies, and each phase's own components,
criteria and bands, copied from its template when the phase is set up and editable until the first mark exists."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, Numeric, SmallInteger, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import PROGRAMMES, created_at, one_of, updated_at, uuid_pk

ASSESSOR_KINDS = ("panel", "supervisor", "external")
BAND_LEVELS = ("excellent", "good", "average", "poor")


class PhaseTemplate(Base):
    """The rubric a phase starts from: {"components": [{"name", "assessor_kind", "criteria": [{"title", "max_marks",
    "bands": [{"level", "min", "max"}]?}]}]}. Seeded from policy-rules §1.9, §1.10, §2.2; data, so C10 changes it."""

    __tablename__ = "phase_template"
    __table_args__ = (one_of("programme", PROGRAMMES), UniqueConstraint("code", "version", name="uq_phase_template_code_version"))

    id: Mapped[uuid.UUID] = uuid_pk()
    programme: Mapped[str] = mapped_column(String(8))
    code: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = created_at()


class Component(Base):
    """A part of a phase marked by one kind of assessor, e.g. Presentation (panel) 30, Supervisor 20."""

    __tablename__ = "component"
    __table_args__ = (one_of("assessor_kind", ASSESSOR_KINDS), Index("ix_component_phase", "phase_id"))

    id: Mapped[uuid.UUID] = uuid_pk()
    phase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("phase.id"))
    name: Mapped[str] = mapped_column(Text)
    assessor_kind: Mapped[str] = mapped_column(String(10))
    max_marks: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    sort: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Criterion(Base):
    __tablename__ = "criterion"
    __table_args__ = (Index("ix_criterion_component", "component_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    component_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("component.id"))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    sort: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    # Marks per student (C2: every criterion per student by default).
    per_student: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Band(Base):
    """Guidance beside the mark box (Mini §2.2): a hint, never a rule."""

    __tablename__ = "band"
    __table_args__ = (one_of("level", BAND_LEVELS), UniqueConstraint("criterion_id", "level", name="uq_band_criterion_level"))

    id: Mapped[uuid.UUID] = uuid_pk()
    criterion_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("criterion.id"))
    level: Mapped[str] = mapped_column(String(10))
    min: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    max: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    description: Mapped[str | None] = mapped_column(Text)


class OutcomeRule(Base):
    """Semester 8 outcome marks (policy-rules §1.10). `judged` outcomes get the assessor's 0 to max_marks instead."""

    __tablename__ = "outcome_rule"
    __table_args__ = (UniqueConstraint("kind", "status", name="uq_outcome_rule_kind_status"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(24))
    label: Mapped[str] = mapped_column(Text)
    marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    max_marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    judged: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    evidence: Mapped[str] = mapped_column(Text, server_default=text("''"))

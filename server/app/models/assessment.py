"""Rubrics (data-model §2; Phase 4 step 1): phase templates seeded from the policies, and each phase's own components,
criteria and bands, copied from its template when the phase is set up and editable until the first mark exists."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ARRAY,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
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
    # Advised range (0020): advice to the people marking, never enforced; a mark outside it is accepted with a warning.
    advised_min: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    advised_max: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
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


# ---------- Rooms, panels and slots (Phase 4 step 2) ----------


class Geofence(Base):
    """Where a presentation photo should be taken: a centre and a radius (C15)."""

    __tablename__ = "geofence"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(Text)
    lat: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    lng: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    radius_m: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = created_at()


class Room(Base):
    __tablename__ = "room"
    __table_args__ = (UniqueConstraint("building", "name", name="uq_room_building_name"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    building: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    capacity: Mapped[int | None] = mapped_column(Integer)
    geofence_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("geofence.id"))
    created_at: Mapped[datetime] = created_at()


class Panel(Base):
    __tablename__ = "panel"
    __table_args__ = (Index("ix_panel_phase", "phase_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    phase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("phase.id"))
    room_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("room.id"))
    name: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Instructions for this panel's judges only (0020), on top of the phase's instructions for everyone.
    marking_note: Mapped[str | None] = mapped_column(Text)
    # Judges mark until this time (migration 0019); None: while the phase is open.
    marks_close_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class PanelJudge(Base):
    """A judge on a panel; it also gives them a judge role on the panel, which is what lets them mark its teams."""

    __tablename__ = "panel_judge"

    panel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("panel.id"), primary_key=True)
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), primary_key=True)
    is_chair: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    role_assignment_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("role_assignment.id"))
    # More time for this judge than the panel's closing time (migration 0019).
    marks_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PanelSlot(Base):
    __tablename__ = "panel_slot"
    __table_args__ = (UniqueConstraint("panel_id", "team_id", name="uq_panel_slot_panel_team"), Index("ix_panel_slot_team", "team_id"))

    id: Mapped[uuid.UUID] = uuid_pk()
    panel_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("panel.id"))
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sort: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))


# ---------- Marking (Phase 4 step 4) ----------


class Attendance(Base):
    """Present, absent, on leave, or not yet marked. Absent and on leave both mean no marks."""

    __tablename__ = "attendance"
    __table_args__ = (one_of("status", ("present", "absent", "leave", "unmarked")),)

    phase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("phase.id"), primary_key=True)
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), primary_key=True)
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    status: Mapped[str] = mapped_column(String(8), server_default=text("'unmarked'"))
    marked_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    marked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Mark(Base):
    """One assessor's mark for one student on one criterion. Totals are computed (app/policy/marks.py), never stored."""

    __tablename__ = "mark"
    __table_args__ = (
        UniqueConstraint("criterion_id", "student_id", "assessor_id", name="uq_mark_criterion_student_assessor"),
        Index("ix_mark_team", "team_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    criterion_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("criterion.id"))
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    assessor_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    value: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    # Optimistic concurrency: a save names the version it read; a stale one is refused with both values.
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class MarkRevision(Base):
    """Every change after the assessor submitted the team's sheet (CLAUDE.md: such a change needs a reason)."""

    __tablename__ = "mark_revision"
    __table_args__ = (Index("ix_mark_revision_mark", "mark_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    mark_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("mark.id"))
    old_value: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    new_value: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    reason: Mapped[str] = mapped_column(Text)
    changed_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    # A paper sheet keyed in by a coordinator for this judge.
    entered_for: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    changed_at: Mapped[datetime] = created_at()


class AssessorRemark(Base):
    __tablename__ = "assessor_remark"
    __table_args__ = (
        UniqueConstraint("component_id", "team_id", "student_id", "assessor_id", name="uq_assessor_remark_component_team_student_assessor"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    phase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("phase.id"))
    component_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("component.id"))
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    # None: the remark is for the whole team.
    student_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    assessor_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    remark: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class AssessorSheet(Base):
    """An assessor's sheet for a team in a phase: "Submit team" locks it; later edits need a reason."""

    __tablename__ = "assessor_sheet"

    phase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("phase.id"), primary_key=True)
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"), primary_key=True)
    assessor_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), primary_key=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Mini §2.3: evaluation on a live demonstration; unticked needs a remark.
    demo_shown: Mapped[bool | None] = mapped_column(Boolean)


# ---------- Outcomes, geocam, published results (Phase 4 steps 5, 7, 8) ----------


class Outcome(Base):
    """A Semester 8 outcome the team claims (paper, patent, product, start-up); verified for marks by outcome_rule."""

    __tablename__ = "outcome"
    __table_args__ = (one_of("state", ("claimed", "verified", "returned")), Index("ix_outcome_team", "team_id"))

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    rule_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("outcome_rule.id"))
    title: Mapped[str] = mapped_column(Text)
    venue_or_number: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    evidence_file_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("file.id"))
    state: Mapped[str] = mapped_column(String(10), server_default=text("'claimed'"))
    claimed_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    verified_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Fixed marks from the rule, or the assessor's judgement for products and start-ups.
    marks: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    remark: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class GeoSnapshot(Base):
    """The presentation photo (Phase 4 step 5): where and when, with flags for review. Flags never block marks."""

    __tablename__ = "geo_snapshot"
    __table_args__ = (Index("ix_geo_snapshot_team_phase", "team_id", "phase_id"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    phase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("phase.id"))
    panel_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("panel.id"))
    taken_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    client_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    server_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    accuracy_m: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    distance_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 1))
    inside: Mapped[bool | None] = mapped_column(Boolean)
    original_file_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("file.id"))
    stamped_file_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("file.id"))
    flags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))


class PublishedResult(Base):
    """The frozen copy students see (Phase 4 step 7). A republish adds a new version; old versions stay."""

    __tablename__ = "published_result"
    __table_args__ = (UniqueConstraint("phase_id", "student_id", "version", name="uq_published_result_phase_student_version"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    phase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("phase.id"))
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB)
    total: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    complete: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[int] = mapped_column(Integer)
    published_at: Mapped[datetime] = created_at()
    published_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))

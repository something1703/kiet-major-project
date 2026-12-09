"""Mentoring and monitoring (data-model §2 `phase`, §5; Phase 3): phases, proposals, progress sheets, notes, submission
slots and submissions, rejections."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import ARRAY, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import PROGRAMMES, created_at, one_of, updated_at, uuid_pk

PHASE_CODES = ("major_s5", "major_s6", "major_s7", "major_s8", "mini_ca1", "mini_ca2")
PHASE_STATES = ("draft", "open", "closed", "published")
PROPOSAL_STATUSES = ("draft", "submitted", "returned", "supervisor_approved", "approved", "rejected")
SLOT_KINDS = ("report", "presentation", "code", "demo_video", "moodle_link", "outcome_evidence", "other", "synopsis")
SUBMISSION_STATUSES = ("submitted", "accepted", "returned", "rejected")
REJECTION_TARGETS = ("phase", "proposal", "submission", "change_request", "outcome")


class Phase(Base):
    """An assessment phase of a programme run (Major Semesters 5-8, Mini CA1 and CA2). Submission slots belong to one;
    its rubric arrives in Phase 4."""

    __tablename__ = "phase"
    __table_args__ = (
        one_of("code", PHASE_CODES),
        one_of("state", PHASE_STATES),
        one_of("aggregation", ("average", "median", "sum_scaled")),
        UniqueConstraint("programme_run_id", "code", name="uq_phase_run_code"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    programme_run_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("programme_run.id"))
    code: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(Text)
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(10), server_default=text("'draft'"))
    aggregation: Mapped[str] = mapped_column(String(12), server_default=text("'average'"))
    # The department's instructions to everyone marking this phase (0020); shown on the judge and marking screens.
    marking_note: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class ProposalTemplate(Base):
    """The proposal's sections (Major §8: 15; Mini: topic and tech stack). Data, so Annexure I replaces it without code (C4)."""

    __tablename__ = "proposal_template"
    __table_args__ = (
        one_of("programme", PROGRAMMES),
        UniqueConstraint("programme", "version", name="uq_proposal_template_programme_version"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    programme: Mapped[str] = mapped_column(String(8))
    version: Mapped[int] = mapped_column(Integer)
    # {"sections": [{"key", "title", "guidance", "kind": "text"|"sdg"|"co"|"outcome"|"milestones"|"roles"|"cosupervisor",
    #   "min_words"?, "max_words"?, "required"}]}
    schema: Mapped[dict[str, Any]] = mapped_column(JSONB)
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = created_at()


class Proposal(Base):
    """One version of a team's proposal. A returned proposal is edited as a new version; old versions stay."""

    __tablename__ = "proposal"
    __table_args__ = (
        one_of("status", PROPOSAL_STATUSES),
        UniqueConstraint("team_id", "version", name="uq_proposal_team_version"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    template_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("proposal_template.id"))
    version: Mapped[int] = mapped_column(Integer)
    sections: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    status: Mapped[str] = mapped_column(String(20), server_default=text("'draft'"))
    last_edited_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class ProposalReview(Base):
    __tablename__ = "proposal_review"
    __table_args__ = (
        one_of("step", ("supervisor", "committee", "department")),
        one_of("decision", ("approve", "return", "reject")),
        Index("ix_proposal_review_proposal", "proposal_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    proposal_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("proposal.id"))
    step: Mapped[str] = mapped_column(String(12))
    decided_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    decision: Mapped[str] = mapped_column(String(8))
    remark: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))


class ProgressEntry(Base):
    """One review meeting on the team's progress sheet (§9; Annexure V layout later, C4)."""

    __tablename__ = "progress_entry"
    __table_args__ = (Index("ix_progress_entry_team_date", "team_id", "review_date"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    review_date: Mapped[date] = mapped_column(Date)
    # Person ids of the members present.
    present: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid), server_default=text("'{}'"))
    work_reviewed: Mapped[str] = mapped_column(Text, server_default=text("''"))
    progress: Mapped[str] = mapped_column(Text, server_default=text("''"))
    guidance: Mapped[str] = mapped_column(Text, server_default=text("''"))
    targets: Mapped[str] = mapped_column(Text, server_default=text("''"))
    action_on_previous: Mapped[str] = mapped_column(Text, server_default=text("''"))
    remarks: Mapped[str] = mapped_column(Text, server_default=text("''"))
    next_review_date: Mapped[date | None] = mapped_column(Date)
    author: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Note(Base):
    __tablename__ = "note"
    __table_args__ = (one_of("visibility", ("staff", "team")), Index("ix_note_team", "team_id"))

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    author: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    body: Mapped[str] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(String(8), server_default=text("'staff'"))
    pinned: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # Soft delete only (data-model §5): the text stays for the record.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class SubmissionSlot(Base):
    __tablename__ = "submission_slot"
    __table_args__ = (
        one_of("kind", SLOT_KINDS),
        one_of("accepts", ("file", "url", "both")),
        Index("ix_submission_slot_phase", "phase_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    phase_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("phase.id"))
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(Text)
    instructions: Mapped[str] = mapped_column(Text, server_default=text("''"))
    required: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    accepts: Mapped[str] = mapped_column(String(4), server_default=text("'file'"))
    # Lower-case extensions without the dot, e.g. {"pdf", "pptx"}; empty means the default safe list.
    allowed_types: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    late_allowed: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()


class Submission(Base):
    """One upload into a slot; a new upload is a new version, earlier ones stay."""

    __tablename__ = "submission"
    __table_args__ = (
        one_of("status", SUBMISSION_STATUSES),
        UniqueConstraint("slot_id", "team_id", "version", name="uq_submission_slot_team_version"),
        Index("ix_submission_team", "team_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    slot_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("submission_slot.id"))
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    version: Mapped[int] = mapped_column(Integer)
    file_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("file.id"))
    url: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    submitted_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    late: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(10), server_default=text("'submitted'"))
    review_remark: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("person.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A returned submission may be uploaded again until then.
    resubmit_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Rejection(Base):
    """Any rejection (proposal, submission, phase, change request, outcome): a remark every member sees, permanently
    (Phase 3 step 6). A red banner shows until each member has opened it."""

    __tablename__ = "rejection"
    __table_args__ = (one_of("target_kind", REJECTION_TARGETS), Index("ix_rejection_team", "team_id"))

    id: Mapped[uuid.UUID] = uuid_pk()
    team_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("team.id"))
    target_kind: Mapped[str] = mapped_column(String(16))
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    # What was rejected, in words: "Proposal (version 2)", "Report".
    target_label: Mapped[str] = mapped_column(Text)
    remark: Mapped[str] = mapped_column(Text)
    rejected_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"))
    rejected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
    resubmit_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Members who have opened it: the banner stays for the others.
    seen_by: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid), server_default=text("'{}'"))

"""Mentoring and monitoring (Phase 3): proposals, progress, notes, phases, slots, submissions, rejections, timeline."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field

from ..models.mentoring import PHASE_CODES, SLOT_KINDS
from . import Input, Output

PhaseCode = Literal[PHASE_CODES]  # type: ignore[valid-type]
SlotKind = Literal[SLOT_KINDS]  # type: ignore[valid-type]


class ProposalInput(Input):
    # Section key → its value: text, or the structured parts (SDG chain, milestones, roles...) as JSON.
    sections: dict[str, Any] = Field(max_length=40)


class ProposalReviewInput(Input):
    decision: Literal["approve", "return", "reject"]
    remark: str | None = Field(default=None, max_length=4000)


class ProposalOut(Output):
    id: uuid.UUID
    version: int
    status: str
    sections: dict[str, Any]
    last_edited_by: str | None
    submitted_by: str | None
    submitted_at: datetime | None
    updated_at: datetime


class ProposalReviewOut(Output):
    version: int
    step: str
    decision: str
    remark: str | None
    decided_by: str | None
    decided_at: datetime


class ProposalView(Output):
    team_id: uuid.UUID
    template: dict[str, Any]
    template_version: int
    proposal: ProposalOut | None
    versions: list[ProposalOut]
    reviews: list[ProposalReviewOut]
    waiting_for: str | None
    can_edit: bool
    can_submit: bool
    can_review: bool
    missing: list[str]


class ProposalQueueItem(Output):
    proposal_id: uuid.UUID
    team_id: uuid.UUID
    team_code: str
    title: str
    version: int
    step: str
    submitted_at: datetime | None


class ProgressInput(Input):
    review_date: date
    present: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    work_reviewed: str = Field(default="", max_length=8000)
    progress: str = Field(default="", max_length=8000)
    guidance: str = Field(default="", max_length=8000)
    targets: str = Field(default="", max_length=8000)
    action_on_previous: str = Field(default="", max_length=8000)
    remarks: str = Field(default="", max_length=8000)
    next_review_date: date | None = None


class ProgressChangeInput(Input):
    review_date: date | None = None
    present: list[uuid.UUID] | None = Field(default=None, max_length=10)
    work_reviewed: str | None = Field(default=None, max_length=8000)
    progress: str | None = Field(default=None, max_length=8000)
    guidance: str | None = Field(default=None, max_length=8000)
    targets: str | None = Field(default=None, max_length=8000)
    action_on_previous: str | None = Field(default=None, max_length=8000)
    remarks: str | None = Field(default=None, max_length=8000)
    next_review_date: date | None = None
    reason: str | None = Field(default=None, min_length=10, max_length=2000)


class PersonName(Output):
    id: uuid.UUID
    name: str


class ProgressEntryOut(Output):
    id: uuid.UUID
    review_date: date
    present: list[PersonName]
    work_reviewed: str
    progress: str
    guidance: str
    targets: str
    action_on_previous: str
    remarks: str
    next_review_date: date | None
    author: str | None
    created_at: datetime
    updated_at: datetime


class ProgressSheetOut(Output):
    entries: list[ProgressEntryOut]
    last_review: date | None
    overdue: bool
    overdue_weeks: int
    can_write: bool
    previous_targets: str


class NoteInput(Input):
    body: str = Field(min_length=1, max_length=8000)
    visibility: Literal["staff", "team"] = "staff"
    pinned: bool = False


class NoteChangeInput(Input):
    body: str | None = Field(default=None, min_length=1, max_length=8000)
    pinned: bool | None = None
    # Deleting is soft and needs a reason.
    delete_reason: str | None = Field(default=None, min_length=10, max_length=2000)


class NoteOut(Output):
    id: uuid.UUID
    body: str
    visibility: str
    pinned: bool
    author: str | None
    mine: bool
    created_at: datetime
    updated_at: datetime


class NotesOut(Output):
    notes: list[NoteOut]
    can_write_staff: bool
    can_write_team: bool


class PhaseInput(Input):
    code: PhaseCode
    name: str | None = Field(default=None, max_length=120)


class PhaseOut(Output):
    id: uuid.UUID
    code: str
    name: str
    state: str
    opens_at: datetime | None
    closes_at: datetime | None


class SlotInput(Input):
    kind: SlotKind
    title: str = Field(min_length=2, max_length=200)
    instructions: str = Field(default="", max_length=4000)
    required: bool = True
    accepts: Literal["file", "url", "both"] = "file"
    allowed_types: list[str] = Field(default_factory=list, max_length=10)
    due_at: datetime | None = None
    late_allowed: bool = True
    reason: str | None = Field(default=None, min_length=10, max_length=2000)


class SlotOut(Output):
    id: uuid.UUID
    phase_id: uuid.UUID
    kind: str
    title: str
    instructions: str
    required: bool
    accepts: str
    allowed_types: list[str]
    due_at: datetime | None
    late_allowed: bool


class SubmissionReviewInput(Input):
    decision: Literal["accept", "return", "reject"]
    remark: str | None = Field(default=None, max_length=4000)
    resubmit_until: datetime | None = None


class SubmissionVersion(Output):
    id: uuid.UUID
    version: int
    file_id: uuid.UUID | None
    file_name: str | None
    file_size: int | None
    url: str | None
    note: str | None
    submitted_by: str | None
    submitted_at: datetime
    late: bool
    status: str
    review_remark: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    resubmit_until: datetime | None


class TeamSlot(Output):
    id: uuid.UUID
    kind: str
    title: str
    instructions: str
    required: bool
    accepts: str
    allowed_types: list[str]
    due_at: datetime | None
    late_allowed: bool
    overdue: bool
    versions: list[SubmissionVersion]


class TeamPhase(Output):
    id: uuid.UUID
    code: str
    name: str
    state: str
    slots: list[TeamSlot]


class TeamSubmissionsOut(Output):
    phases: list[TeamPhase]
    can_upload: bool
    can_review: bool


class RejectionBanner(Output):
    id: uuid.UUID
    team_id: uuid.UUID
    team_code: str
    label: str
    remark: str
    rejected_by: str
    rejected_at: datetime


class TimelineRejection(Output):
    id: uuid.UUID
    label: str
    remark: str
    rejected_at: datetime
    seen: bool


class TimelineEvent(Output):
    at: datetime
    action: str
    actor: str
    role: str | None
    after: dict[str, Any]
    reason: str | None


class TimelineOut(Output):
    rejections: list[TimelineRejection]
    events: list[TimelineEvent]

"""Assessment (Phase 4): inputs. Outputs are the services' dictionaries (nested rubrics and breakdowns)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, Field

from . import Input

Reason = Field(default=None, min_length=10, max_length=2000)


class PhaseStateInput(Input):
    action: Literal["open", "close", "reopen"]
    reason: str | None = Reason


class CriterionChangeInput(Input):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    max_marks: Decimal | None = Field(default=None, gt=0, le=200, decimal_places=2)
    reason: str = Field(min_length=10, max_length=2000)


class RoomInput(Input):
    building: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=80)
    capacity: int | None = Field(default=None, ge=1, le=2000)
    geofence_id: uuid.UUID | None = None


class PanelInput(Input):
    name: str = Field(min_length=1, max_length=120)
    room_id: uuid.UUID | None = None
    starts_at: datetime | None = None


class JudgeInput(Input):
    person_id: uuid.UUID
    is_chair: bool = False


class PanelTimeInput(Input):
    # None: judges mark while the phase is open. A time without a time zone is refused (it would be read as UTC).
    closes_at: AwareDatetime | None
    reason: str = Field(min_length=10, max_length=2000)


class JudgeTimeInput(Input):
    # None takes the judge's extra time away.
    until: AwareDatetime | None
    reason: str = Field(min_length=10, max_length=2000)


class MarkCorrectionInput(Input):
    """A super admin corrects another assessor's mark: always with a reason, kept as a revision."""

    phase_id: uuid.UUID
    team_id: uuid.UUID
    criterion_id: uuid.UUID
    student_id: uuid.UUID
    assessor_id: uuid.UUID
    value: Decimal = Field(ge=0, le=200, decimal_places=2)
    reason: str = Field(min_length=10, max_length=2000)


class GuidanceRange(Input):
    """An advised lowest and highest mark for each criterion of one part (None: no advice for that end)."""

    component_id: uuid.UUID
    min: Decimal | None = Field(default=None, ge=0, le=200, decimal_places=2)
    max: Decimal | None = Field(default=None, ge=0, le=200, decimal_places=2)


class MarkingGuidanceInput(Input):
    """Instructions to everyone marking a phase, and advised ranges per part. Advice only, never a limit."""

    note: str | None = Field(default=None, max_length=4000)
    ranges: list[GuidanceRange] = Field(default_factory=list, max_length=20)


class PanelNoteInput(Input):
    """Instructions for one panel's judges only; empty removes them."""

    note: str | None = Field(default=None, max_length=4000)


class ReasonInput(Input):
    reason: str = Field(min_length=10, max_length=2000)


class MarkingReminderInput(Input):
    """Remind the judges and guides who still have marks to give; people: whom (all of them when left out)."""

    people: list[uuid.UUID] | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=1000)


class AbsenceEmailInput(Input):
    """Email the students marked absent at a review, their guides and the dean."""

    include_leave: bool = False
    note: str | None = Field(default=None, max_length=1000)


class SlotEntry(Input):
    team_id: uuid.UUID
    starts_at: datetime | None = None


class SlotsInput(Input):
    slots: list[SlotEntry] = Field(max_length=200)


class MarkInput(Input):
    phase_id: uuid.UUID
    team_id: uuid.UUID
    criterion_id: uuid.UUID
    student_id: uuid.UUID
    # None removes the mark.
    value: Decimal | None = Field(ge=0, le=200, decimal_places=2)
    version: int | None = None
    reason: str | None = Reason


class AttendanceInput(Input):
    phase_id: uuid.UUID
    team_id: uuid.UUID
    student_id: uuid.UUID
    status: Literal["present", "absent", "leave", "unmarked"]


class RemarkInput(Input):
    phase_id: uuid.UUID
    team_id: uuid.UUID
    component_id: uuid.UUID
    student_id: uuid.UUID | None = None
    remark: str = Field(min_length=1, max_length=4000)


class SubmitSheetInput(Input):
    demo_shown: bool | None = None


class PublishInput(Input):
    confirm: str = Field(min_length=1, max_length=200)
    reason: str | None = Reason


class OutcomeClaimInput(Input):
    rule_id: uuid.UUID
    title: str = Field(min_length=3, max_length=300)
    venue_or_number: str | None = Field(default=None, max_length=300)
    url: str | None = Field(default=None, max_length=2000)


class OutcomeVerifyInput(Input):
    decision: Literal["verify", "return"]
    marks: Decimal | None = Field(default=None, ge=0, le=60, decimal_places=2)
    remark: str | None = Field(default=None, max_length=2000)

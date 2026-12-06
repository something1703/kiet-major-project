"""Assessment (Phase 4): inputs. Outputs are the services' dictionaries (nested rubrics and breakdowns)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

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


class ReasonInput(Input):
    reason: str = Field(min_length=10, max_length=2000)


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
    status: Literal["present", "absent", "unmarked"]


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

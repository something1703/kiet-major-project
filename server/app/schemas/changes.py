"""Change requests and penalties (Phase 2 step 7)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from . import Input, Output


class ChangeRequestInput(Input):
    kind: Literal["project", "title", "members", "mentor"]
    # project: {bank_entry_id} · title: {title} · members: {add_rolls: [...], remove: [person ids]} · mentor: {person_id}
    payload: dict[str, Any]
    # Step 1 of §7.3: the written justification.
    reason: str = Field(min_length=30, max_length=4000)


class DecisionInput(Input):
    decision: Literal["recommend", "approve", "reject"]
    remark: str | None = Field(default=None, max_length=4000)
    exempt: bool = False
    exemption_reason: str | None = Field(default=None, max_length=2000)


class StepOut(Output):
    step_no: int
    role: str
    decided_by: str | None
    decision: str | None
    remark: str | None
    decided_at: datetime | None
    current: bool


class ChangeRequestOut(Output):
    id: uuid.UUID
    team_id: uuid.UUID
    team_code: str
    kind: str
    payload: dict[str, Any]
    reason: str
    requested_by: str | None
    status: str
    created_at: datetime
    steps: list[StepOut]
    semester_at_decision: int | None
    penalty_percent: Decimal | None
    penalty_if_approved_today: Decimal | None
    exempted: bool
    exemption_reason: str | None
    applied_by: str | None
    applied_at: datetime | None
    can_decide: bool
    decisions: list[str]
    can_exempt: bool
    can_apply: bool
    can_withdraw: bool


class PenaltyOut(Output):
    id: uuid.UUID
    percent: Decimal
    active: bool
    change_request_id: uuid.UUID | None
    waived_reason: str | None
    created_at: datetime


class PenaltyPreview(Output):
    semester: int
    percent: Decimal | None
    switch_on: bool


class TeamChangesOut(Output):
    requests: list[ChangeRequestOut]
    penalties: list[PenaltyOut]
    can_raise: bool
    # What each kind of change would cost if approved today: shown before the students send it.
    penalty_preview: dict[str, PenaltyPreview]
    can_waive: bool


class WaiveInput(Input):
    reason: str = Field(min_length=10, max_length=2000)

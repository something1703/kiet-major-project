"""Programme runs, penalty rules and committees (Phase 2 step 1)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field

from . import Input, Output

Programme = Literal["major", "mini"]
RunStatus = Literal["planned", "active", "closed"]


class RunCreateInput(Input):
    programme: Programme
    batch_id: uuid.UUID
    name: str = Field(min_length=3, max_length=120)
    team_min: int = Field(ge=1, le=10)
    team_max: int = Field(ge=1, le=10)
    team_preferred: int | None = Field(default=None, ge=1, le=10)
    penalty_project_on: bool
    penalty_members_on: bool
    status: RunStatus = "planned"


class RunChangeInput(Input):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    team_min: int | None = Field(default=None, ge=1, le=10)
    team_max: int | None = Field(default=None, ge=1, le=10)
    team_preferred: int | None = Field(default=None, ge=1, le=10)
    penalty_project_on: bool | None = None
    penalty_members_on: bool | None = None
    status: RunStatus | None = None
    reason: str = Field(min_length=10, max_length=2000)


class RunOut(Output):
    id: uuid.UUID
    programme: str
    batch_id: uuid.UUID
    batch: str
    admission_year: int
    department_id: int
    department: str
    name: str
    team_min: int
    team_max: int
    team_preferred: int | None
    penalty_project_on: bool
    penalty_members_on: bool
    status: str
    # The semester the batch is in today, for the penalty table.
    semester_now: int


class PenaltyRuleOut(Output):
    id: uuid.UUID
    programme: str
    semester: int
    percent: Decimal
    applies_to: str
    updated_at: datetime


class PenaltyRuleInput(Input):
    percent: Decimal = Field(ge=0, le=100, decimal_places=2)
    reason: str = Field(min_length=10, max_length=2000)


class CommitteeMember(Output):
    role_id: uuid.UUID
    person_id: uuid.UUID
    name: str
    department: str | None


class CommitteeOut(Output):
    id: uuid.UUID
    department_id: int
    department: str
    programme: str
    kind: str
    domain: str | None
    name: str
    members: list[CommitteeMember]
    # Approved bank entries in its pool.
    pool: int


class CommitteeCreateInput(Input):
    department_id: int
    programme: Programme
    kind: Literal["steering", "department_project"]
    domain: str | None = Field(default=None, max_length=200)
    name: str = Field(min_length=3, max_length=160)


class CommitteeChangeInput(Input):
    domain: str | None = Field(default=None, max_length=200)
    name: str | None = Field(default=None, min_length=3, max_length=160)
    reason: str = Field(min_length=10, max_length=2000)

"""Super-admin settings."""

import uuid
from datetime import date, datetime

from pydantic import Field

from . import Input, Output


class DepartmentSettingOut(Output):
    id: int
    code: str
    name: str
    active: bool
    people: int


class DepartmentCreateInput(Input):
    code: str = Field(min_length=1, max_length=16, pattern=r"^[A-Za-z0-9][A-Za-z0-9()&/-]{0,15}$")
    name: str = Field(min_length=2, max_length=200)


class DepartmentChangeInput(Input):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    active: bool | None = None
    reason: str = Field(min_length=10, max_length=2000)


class TermOut(Output):
    id: uuid.UUID
    name: str
    starts_on: date
    ends_on: date
    current: bool


class TermCreateInput(Input):
    name: str = Field(min_length=3, max_length=60)
    starts_on: date
    ends_on: date


class FlagOut(Output):
    key: str
    description: str
    enabled: bool
    note: str
    updated_at: datetime | None


class FlagInput(Input):
    enabled: bool
    # Why it was switched: kept with the flag and in the log.
    note: str = Field(min_length=10, max_length=500)


class FreezeOut(Output):
    on: bool
    reason: str | None
    by: str | None
    at: str | None


class FreezeInput(Input):
    on: bool
    reason: str = Field(min_length=10, max_length=2000)


class ValueOut(Output):
    key: str
    description: str
    kind: str
    # For kind "choice".
    options: list[str] | None = None
    value: float | str | None
    updated_at: datetime | None


class ValueInput(Input):
    value: float | str | None
    reason: str = Field(min_length=10, max_length=2000)

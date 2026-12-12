"""People, their roles, sign-in and consent."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from . import Input, Output


class GoogleSignInInput(Input):
    # A Google ID token is a few kilobytes at most.
    credential: str = Field(min_length=20, max_length=8192)


class SessionOut(Output):
    token: str
    expires_at: datetime


class RoleOut(Output):
    id: uuid.UUID
    role: str
    scope_type: str
    scope_id: str | None
    # "IT", "IT 2024 · B", "University": what the role switcher shows.
    scope_label: str
    programme: str | None
    granted_at: datetime | None = None


class PersonOut(Output):
    """What everyone with people.view sees."""

    id: uuid.UUID
    kind: str
    name: str
    roll_no: str | None
    employee_no: str | None
    department: str | None
    batch: str | None
    section: str | None
    active: bool


class PersonDetailOut(PersonOut):
    # Only with people.contacts (or for oneself); otherwise null.
    email: str | None
    phone: str | None
    roles: list[RoleOut]


class ConsentOut(Output):
    required: bool
    version: str
    text: str
    accepted_at: datetime | None


class MeOut(Output):
    person: PersonDetailOut
    consent: ConsentOut


class ConsentInput(Input):
    version: str = Field(min_length=1, max_length=32)


class PeoplePage(Output):
    items: list[PersonOut]
    total: int


class RoleAssignInput(Input):
    person_id: uuid.UUID
    role: Literal[
        "super_admin",
        "dean",
        "dept_admin",
        "project_coordinator",
        "class_coordinator",
        "mentor",
        "committee_member",
        "judge",
        "external_examiner",
    ]
    scope_type: Literal["university", "department", "section", "committee", "panel", "team"]
    scope_id: str | None = Field(default=None, max_length=40)
    programme: Literal["mini", "major"] | None = None


class StudentDetailsInput(Input):
    """A student's details, changed by their guide or a super admin (11 Dec 2026). Only the fields sent change."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    roll_no: str | None = Field(default=None, min_length=3, max_length=32)
    phone: str | None = Field(default=None, max_length=13)
    # Their sign-in address: a super admin only.
    email: str | None = Field(default=None, max_length=254)
    reason: str = Field(min_length=10, max_length=2000)


class NewStudentInput(Input):
    """One student added by hand (12 Dec 2026), checked as the student import checks a row."""

    name: str = Field(min_length=2, max_length=200)
    roll_no: str | None = Field(default=None, max_length=32)  # left blank when not known yet; added later with "Edit details"
    email: str = Field(max_length=254)
    phone: str | None = Field(default=None, max_length=20)
    section_id: uuid.UUID
    reason: str = Field(min_length=10, max_length=2000)


class ReasonInput(Input):
    """Every change that needs a reason (CLAUDE.md, ui-ux ReasonDialog: at least 10 characters)."""

    reason: str = Field(min_length=10, max_length=2000)

"""Teams (Phase 2 steps 4-6)."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from ..models.teams import INTERDISCIPLINARY_TYPES
from . import Input, Output

Reason = Field(min_length=10, max_length=2000)
InterdisciplinaryType = Literal[INTERDISCIPLINARY_TYPES]  # type: ignore[valid-type]


class TeamCreateInput(Input):
    programme_run_id: uuid.UUID
    members: list[uuid.UUID] = Field(min_length=1, max_length=10)
    leader_id: uuid.UUID | None = None
    committee_id: uuid.UUID | None = None
    size_exception_reason: str | None = Field(default=None, min_length=10, max_length=2000)


class TeamChangeInput(Input):
    title: str | None = Field(default=None, max_length=300)
    committee_id: uuid.UUID | None = None
    status: Literal["forming", "active", "withdrawn", "completed"] | None = None
    size_exception_reason: str | None = Field(default=None, min_length=10, max_length=2000)
    reason: str = Reason


class MemberInput(Input):
    person_id: uuid.UUID
    reason: str = Reason
    size_exception_reason: str | None = Field(default=None, min_length=10, max_length=2000)
    # Move a student who is in another team of the programme (12 Dec 2026).
    move: bool = False


class ReasonOnly(Input):
    reason: str = Reason


class MentorInput(Input):
    person_id: uuid.UUID
    kind: Literal["supervisor", "co_supervisor"]
    contribution: str | None = Field(default=None, max_length=2000)
    reason: str | None = Field(default=None, min_length=10, max_length=2000)


class InterdisciplinaryClaimInput(Input):
    type: InterdisciplinaryType
    claim: str = Field(min_length=10, max_length=2000)


class AllocateInput(Input):
    bank_entry_id: uuid.UUID
    supervisor_id: uuid.UUID | None = None
    # Changing a project already allocated.
    reason: str | None = Field(default=None, min_length=10, max_length=2000)
    # A title like an earlier team's (§15.2).
    justification: str | None = Field(default=None, min_length=30, max_length=4000)


class MemberBrief(Output):
    name: str
    roll_no: str | None
    role: str
    department: str | None


class MentorBrief(Output):
    name: str
    kind: str


class TeamOut(Output):
    id: uuid.UUID
    code: str
    programme: str
    department_id: int
    department: str
    title: str
    status: str
    bank_entry_id: uuid.UUID | None
    bank_code: str | None
    committee_id: uuid.UUID | None
    committee: str | None
    members: list[MemberBrief]
    mentors: list[MentorBrief]
    interdisciplinary_type: str | None
    interdisciplinary_confirmed: bool
    updated_at: datetime


class TeamPage(Output):
    items: list[TeamOut]
    total: int


class MemberDetail(Output):
    person_id: uuid.UUID
    name: str
    roll_no: str | None
    department: str | None
    section: str | None
    role: str
    joined_at: datetime
    left_at: datetime | None
    left_reason: str | None
    # Only for the team itself and staff allowed to see contacts (people.contacts); otherwise null.
    email: str | None
    phone: str | None


class MentorDetail(Output):
    id: uuid.UUID
    person_id: uuid.UUID
    name: str
    kind: str
    department: str | None
    from_at: datetime
    contribution: str | None
    email: str | None
    phone: str | None


class BankBrief(Output):
    id: uuid.UUID
    code: str
    title: str
    domain: str
    sdgs: list[int]


class TeamDetailOut(TeamOut):
    run_id: uuid.UUID
    run: str
    team_min: int
    team_max: int
    team_preferred: int | None
    size_exception_reason: str | None
    bank_entry: BankBrief | None
    member_details: list[MemberDetail]
    past_members: list[MemberDetail]
    mentor_details: list[MentorDetail]
    interdisciplinary_claim: str | None
    interdisciplinary_confirmed_by: str | None
    interdisciplinary_confirmed_at: datetime | None
    interdisciplinary_remark: str | None
    created_at: datetime
    contacts_shown: bool
    can_edit: bool
    can_edit_title: bool = False
    can_edit_students: bool = False
    can_add_student: bool = False
    admission_year: int | None = None
    can_allocate: bool
    can_assign_mentor: bool
    can_confirm_interdisciplinary: bool


class EligibleStudent(Output):
    id: uuid.UUID
    name: str
    roll_no: str | None
    department: str | None
    section: str | None
    # The team they are in already (searching with include_teamed): adding them moves them.
    team_code: str | None = None


class GridTeam(Output):
    id: uuid.UUID
    code: str
    title: str
    status: str
    mentor: str | None
    proposal: str | None
    last_review: date | None
    rejections: int


class GridStudent(Output):
    id: uuid.UUID
    name: str
    roll_no: str | None
    active: bool
    mini: GridTeam | None
    major: GridTeam | None


class SectionGridOut(Output):
    section: str
    students: list[GridStudent]


class PreferenceEntry(Output):
    rank: int
    id: uuid.UUID
    code: str
    title: str
    max_teams: int


class PreferencesOut(Output):
    open: bool
    max: int
    can_edit: bool
    entries: list[PreferenceEntry]
    saved_at: datetime | None


class PreferencesInput(Input):
    entries: list[uuid.UUID] = Field(max_length=20)


class Suggestion(Output):
    team_id: uuid.UUID
    team_code: str
    bank_entry_id: uuid.UUID | None
    code: str | None
    title: str | None
    rank: int | None

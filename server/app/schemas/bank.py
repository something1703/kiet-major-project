"""The Project Bank (Phase 2 step 2). Drafts may be incomplete; submitting checks the required fields (services/bank)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from ..models.bank import CATEGORIES, OUTCOMES, SOURCES, STATUSES, TAGS
from . import Input, Output

Programme = Literal["major", "mini"]
Source = Literal[SOURCES]  # type: ignore[valid-type]
Category = Literal[CATEGORIES]  # type: ignore[valid-type]
Outcome = Literal[OUTCOMES]  # type: ignore[valid-type]
Status = Literal[STATUSES]  # type: ignore[valid-type]
Tag = Literal[TAGS]  # type: ignore[valid-type]


class IndustryMentor(Input):
    """Recorded only: industry mentors do not sign in (C12)."""

    name: str = Field(min_length=2, max_length=120)
    organisation: str = Field(default="", max_length=160)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=20)


class BankFields(Input):
    """Every field of §6.10 that a proposer fills in. None leaves a field unchanged on an edit."""

    title: str | None = Field(default=None, min_length=5, max_length=300)
    programme: Programme | None = None
    source: Source | None = None
    category: Category | None = None
    problem_statement: str | None = Field(default=None, max_length=20000)
    domain: str | None = Field(default=None, max_length=200)
    required_skills: list[str] | None = Field(default=None, max_length=30)
    expert_faculty: list[uuid.UUID] | None = Field(default=None, max_length=10)
    industry_mentor: IndustryMentor | None = None
    interdisciplinary: bool | None = None
    participating_departments: list[int] | None = Field(default=None, max_length=20)
    sdgs: list[int] | None = Field(default=None, max_length=17)
    sdg_not_applicable: bool | None = None
    expected_outcomes: list[Outcome] | None = Field(default=None, max_length=len(OUTCOMES))
    committee_id: uuid.UUID | None = None
    external_source: str | None = Field(default=None, max_length=300)
    max_teams: int | None = Field(default=None, ge=1, le=50)

    @field_validator("required_skills")
    @classmethod
    def _skills(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        skills: list[str] = []
        for skill in (item.strip() for item in value):
            if len(skill) > 80:
                raise ValueError("Keep each skill under 80 characters.")
            if skill and skill.lower() not in {s.lower() for s in skills}:
                skills.append(skill)
        return skills

    @field_validator("sdgs")
    @classmethod
    def _sdgs(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if any(goal < 1 or goal > 17 for goal in value):
            raise ValueError("SDGs are numbered 1 to 17.")
        return sorted(set(value))


class BankCreateInput(BankFields):
    title: str = Field(min_length=5, max_length=300)
    programme: Programme
    source: Source
    category: Category
    # Defaults to the proposer's own department.
    department_id: int | None = None


class BankEditInput(BankFields):
    # Needed once the entry has left its proposer's hands (services/bank: _edit_needs_reason).
    reason: str | None = Field(default=None, min_length=10, max_length=2000)


class SubmitInput(Input):
    # §15.2: going ahead despite similar titles needs a substantial academic justification.
    similarity_reason: str | None = Field(default=None, min_length=30, max_length=4000)


class ReviewInput(Input):
    decision: Literal["approve", "return", "reject"]
    # Required to return or reject: the proposer reads it.
    remark: str | None = Field(default=None, max_length=4000)


class SimilarOut(Output):
    ref: str
    code: str
    title: str
    department: str
    status: str
    score: float


class SimilarityOverrideOut(Output):
    matched_ref: str
    matched_title: str
    score: float
    reason: str
    approved_by: str
    created_at: datetime


class BankEntryOut(Output):
    id: uuid.UUID
    code: str
    programme: str
    title: str
    department_id: int
    department: str
    source: str
    category: str
    domain: str
    status: str
    interdisciplinary: bool
    sdgs: list[int]
    tags: list[str]
    max_teams: int
    # Live teams holding it now (capacity is max_teams per batch).
    taken: int
    proposed_by: str | None
    updated_at: datetime


class PersonRef(Output):
    id: uuid.UUID
    name: str


class BankEntryDetailOut(BankEntryOut):
    problem_statement: str
    required_skills: list[str]
    expert_faculty: list[PersonRef]
    industry_mentor: dict | None
    participating_departments: list[int]
    sdg_not_applicable: bool
    expected_outcomes: list[str]
    committee_id: uuid.UUID | None
    committee: str | None
    external_source: str | None
    proposed_by_id: uuid.UUID | None
    recommended_by: str | None
    recommended_at: datetime | None
    review_remark: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    similarity_reason: str | None
    created_at: datetime
    overrides: list[SimilarityOverrideOut]
    # What the caller may do with this entry now, so the page shows only buttons that work.
    can_edit: bool
    can_submit: bool
    can_review: bool
    can_retire: bool
    can_override_similarity: bool
    # Mini student topics: the next approval is the Dean's (the committee has recommended it).
    awaiting_dean: bool


class FacultyChoice(Output):
    id: uuid.UUID
    name: str
    department: str | None


class BankPage(Output):
    items: list[BankEntryOut]
    total: int

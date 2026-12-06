"""The Project Bank (Phase 2 step 2). Lists show only what the caller may see (services/bank.visible_to)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import permissions
from ..auth import CurrentPrincipal
from ..db import get_db
from ..schemas.bank import (
    BankCreateInput,
    BankEditInput,
    BankEntryDetailOut,
    BankPage,
    Category,
    FacultyChoice,
    Programme,
    ReviewInput,
    SimilarOut,
    Source,
    Status,
    SubmitInput,
    Tag,
)
from ..schemas.people import ReasonInput
from ..services import bank

router = APIRouter(prefix="/api/bank", tags=["bank"])
DB = Annotated[Session, Depends(get_db)]


def _detail(db: Session, principal, entry) -> BankEntryDetailOut:
    return BankEntryDetailOut(**bank.detail(db, principal, entry))


@router.get("")
def list_entries(
    principal: CurrentPrincipal,
    db: DB,
    programme: Programme | None = None,
    department: int | None = None,
    status: Status | None = None,
    source: Source | None = None,
    category: Category | None = None,
    domain: Annotated[str | None, Query(max_length=200)] = None,
    sdg: Annotated[int | None, Query(ge=1, le=17)] = None,
    tag: Tag | None = None,
    interdisciplinary: bool | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    mine: bool = False,
    to_review: bool = False,
    committee: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> BankPage:
    items, total = bank.list_entries(
        db,
        principal,
        programme=programme,
        department_id=department,
        status=status,
        source=source,
        category=category,
        domain=domain,
        sdg=sdg,
        tag=tag,
        interdisciplinary=interdisciplinary,
        q=q,
        mine=mine,
        to_review=to_review,
        committee_id=committee,
        limit=limit,
        offset=offset,
    )
    return BankPage(items=items, total=total)


@router.get("/similar")
def similar(
    principal: CurrentPrincipal, db: DB, title: Annotated[str, Query(min_length=5, max_length=300)], exclude: uuid.UUID | None = None
) -> list[SimilarOut]:
    """For the form's similarity panel: earlier titles at or above the threshold (§15.2 "no repeats")."""
    if not permissions.has_any(principal, "bank.create"):
        permissions.require_any(principal, "bank.review")
    return [SimilarOut(**match) for match in bank.similar(db, title.strip(), exclude=exclude)]


@router.get("/faculty")
def faculty(principal: CurrentPrincipal, db: DB, q: Annotated[str, Query(min_length=2, max_length=100)]) -> list[FacultyChoice]:
    return [FacultyChoice(**row) for row in bank.faculty_choices(db, principal, q)]


@router.post("", status_code=201)
def create(data: BankCreateInput, principal: CurrentPrincipal, db: DB) -> BankEntryDetailOut:
    return _detail(db, principal, bank.create(db, principal, data))


@router.get("/{entry_id}")
def get_entry(entry_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> BankEntryDetailOut:
    return _detail(db, principal, bank.get_visible(db, principal, entry_id))


@router.patch("/{entry_id}")
def edit(entry_id: uuid.UUID, data: BankEditInput, principal: CurrentPrincipal, db: DB) -> BankEntryDetailOut:
    return _detail(db, principal, bank.edit(db, principal, entry_id, data, data.reason))


@router.post("/{entry_id}/submit")
def submit(entry_id: uuid.UUID, data: SubmitInput, principal: CurrentPrincipal, db: DB) -> BankEntryDetailOut:
    return _detail(db, principal, bank.submit(db, principal, entry_id, data.similarity_reason))


@router.post("/{entry_id}/review")
def review(entry_id: uuid.UUID, data: ReviewInput, principal: CurrentPrincipal, db: DB) -> BankEntryDetailOut:
    return _detail(db, principal, bank.review(db, principal, entry_id, data.decision, data.remark))


@router.post("/{entry_id}/retire")
def retire(entry_id: uuid.UUID, data: ReasonInput, principal: CurrentPrincipal, db: DB) -> BankEntryDetailOut:
    return _detail(db, principal, bank.retire(db, principal, entry_id, data.reason))

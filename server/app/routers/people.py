"""People and roles for staff (Phase 1 step 8 API). Lists are limited to the caller's scope in the database query."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .. import permissions
from ..auth import CurrentPrincipal
from ..db import get_db
from ..schemas.people import NewStudentInput, PeoplePage, PersonDetailOut, ReasonInput, RoleAssignInput, RoleOut, StudentDetailsInput
from ..services import people

router = APIRouter(prefix="/api", tags=["people"])


@router.get("/people")
def list_people(
    principal: CurrentPrincipal,
    db: Annotated[Session, Depends(get_db)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    kind: Literal["student", "faculty", "external"] | None = None,
    department: int | None = None,
    section: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PeoplePage:
    permissions.require_any(principal, "people.view")
    items, total = people.list_people(
        db, principal, q=q, kind=kind, department_id=department, section_id=section, limit=limit, offset=offset
    )
    return PeoplePage(items=items, total=total)


@router.get("/people/{person_id}")
def get_person(person_id: uuid.UUID, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> PersonDetailOut:
    """One person; email and phone only for those who may see contacts (each such view is logged once a day)."""
    return people.person_detail(db, principal, person_id)


@router.patch("/people/{person_id}")
def edit_student(
    person_id: uuid.UUID, data: StudentDetailsInput, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]
) -> dict:
    """A student's details, by their guide or a super admin (people.edit), with a reason."""
    return people.edit_student(db, principal, person_id, data.model_dump(exclude_unset=True, exclude={"reason"}), data.reason)


@router.post("/people/students", status_code=201)
def add_student(data: NewStudentInput, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> dict:
    """One student added by hand, missing from the imported sheets (people.import), with a reason."""
    return people.create_student(db, principal, data.model_dump(exclude={"reason"}), data.reason)


@router.post("/roles", status_code=201)
def assign_role(data: RoleAssignInput, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> RoleOut:
    return people.grant_out(db, people.assign_role(db, principal, data))


@router.post("/roles/{assignment_id}/revoke")
def revoke_role(
    assignment_id: uuid.UUID, data: ReasonInput, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]
) -> RoleOut:
    """Ends a role, with a reason. The row stays (revoked_at), so the history is whole."""
    return people.grant_out(db, people.revoke_role(db, principal, assignment_id, data.reason))

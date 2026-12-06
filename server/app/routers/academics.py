"""Departments and sections, read by staff screens (filters, choosing where a role applies). Phase 1 step 8.

Names and codes are not personal data, so any staff member may read them; students have no use for the lists.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..errors import ApiError
from ..models import Batch, Department, Section
from ..permissions import Principal
from ..schemas.academics import BatchOut, DepartmentOut, SectionOut

router = APIRouter(prefix="/api", tags=["academics"])


def _staff_only(principal: Principal) -> None:
    if principal.kind == "student":
        raise ApiError("You don't have access to this.", 403, code="forbidden")


@router.get("/departments")
def departments(principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> list[DepartmentOut]:
    _staff_only(principal)
    return [DepartmentOut.model_validate(row) for row in db.scalars(select(Department).order_by(Department.code))]


@router.get("/sections")
def sections(principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)], department: int | None = None) -> list[SectionOut]:
    """Newest batches first, then section name."""
    _staff_only(principal)
    query = (
        select(Section.id, Section.name, Batch.name, Batch.admission_year, Batch.department_id)
        .join(Batch, Batch.id == Section.batch_id)
        .order_by(Batch.admission_year.desc(), Batch.name, Section.name)
    )
    if department is not None:
        query = query.where(Batch.department_id == department)
    return [
        SectionOut(id=section_id, name=name, batch=batch, admission_year=year, department_id=department_id, label=f"{batch} · {name}")
        for section_id, name, batch, year, department_id in db.execute(query)
    ]


@router.get("/batches")
def batches(principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)], department: int | None = None) -> list[BatchOut]:
    """Newest first: choosing the batch a programme run is for."""
    _staff_only(principal)
    query = select(Batch).order_by(Batch.admission_year.desc(), Batch.name)
    if department is not None:
        query = query.where(Batch.department_id == department)
    return [BatchOut.model_validate(batch) for batch in db.scalars(query)]

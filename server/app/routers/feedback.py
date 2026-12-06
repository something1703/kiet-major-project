"""Feedback (Phase 5 step 2)."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import Field
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..schemas import Input
from ..services import feedback

router = APIRouter(prefix="/api/feedback", tags=["feedback"])
DB = Annotated[Session, Depends(get_db)]


class FeedbackInput(Input):
    phase_id: uuid.UUID | None = None
    role: Literal["student", "mentor", "judge", "coordinator", "admin", "external", "other"]
    rating: int = Field(ge=1, le=5)
    worked: str = Field(default="", max_length=2000)
    improve: str = Field(default="", max_length=2000)


@router.post("", status_code=201)
def give(data: FeedbackInput, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    row = feedback.give(db, principal, phase_id=data.phase_id, role=data.role, rating=data.rating, worked=data.worked, improve=data.improve)
    return {"id": row.id}


@router.get("")
def listing(
    principal: CurrentPrincipal, db: DB, phase: uuid.UUID | None = None, role: str | None = None, department: int | None = None
) -> dict[str, Any]:
    return feedback.listing(db, principal, phase_id=phase, role=role, department_id=department)


@router.get("/export.xlsx")
def export(principal: CurrentPrincipal, db: DB) -> Response:
    return Response(
        content=feedback.export(db, principal),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="feedback.xlsx"'},
    )

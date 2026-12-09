"""Insights: the charts on /staff/insights (docs/plan/05 §"Insights")."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..services import insights

router = APIRouter(prefix="/api/insights", tags=["insights"])
DB = Annotated[Session, Depends(get_db)]


@router.get("")
def dashboard(principal: CurrentPrincipal, db: DB, department: int | None = None) -> dict[str, Any]:
    """Counts for the charts: the University (no department; super admins) or one department."""
    return insights.dashboard(db, principal, department)


@router.get("/overview")
def overview(principal: CurrentPrincipal, db: DB, department: int | None = None) -> dict[str, Any]:
    """The staff home page's dashboard: people, programmes, assessment progress, registration, what is next, recent changes."""
    return insights.overview(db, principal, department)

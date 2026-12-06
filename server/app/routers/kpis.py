"""KPI dashboards (Phase 5 step 1)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..services import kpis

router = APIRouter(prefix="/api/kpis", tags=["kpis"])
DB = Annotated[Session, Depends(get_db)]


@router.get("")
def dashboard(principal: CurrentPrincipal, db: DB, department: int | None = None) -> dict[str, Any]:
    """KPI tiles for the University (no department; super admins) or one department."""
    return kpis.dashboard(db, principal, department)


@router.get("/{key}/teams")
def drill(key: str, principal: CurrentPrincipal, db: DB, department: int | None = None) -> list[dict[str, Any]]:
    """The teams behind a tile."""
    return kpis.drill(db, principal, key, department)

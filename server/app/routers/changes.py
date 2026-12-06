"""Change requests and penalties (Phase 2 step 7)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..schemas.changes import ChangeRequestInput, ChangeRequestOut, DecisionInput, PenaltyOut, TeamChangesOut, WaiveInput
from ..services import change_requests, teams

router = APIRouter(prefix="/api", tags=["change requests"])
DB = Annotated[Session, Depends(get_db)]


def _out(db: Session, principal, request) -> ChangeRequestOut:
    return ChangeRequestOut(**change_requests.describe(db, principal, request, teams.get_visible(db, principal, request.team_id)))


@router.get("/teams/{team_id}/changes")
def team_changes(team_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> TeamChangesOut:
    """A team's change requests with their steps, its penalties, and what a change would cost today."""
    return TeamChangesOut(**change_requests.for_team(db, principal, team_id))


@router.post("/teams/{team_id}/change-requests", status_code=201)
def raise_request(team_id: uuid.UUID, data: ChangeRequestInput, principal: CurrentPrincipal, db: DB) -> ChangeRequestOut:
    return _out(db, principal, change_requests.raise_request(db, principal, team_id, data.kind, data.payload, data.reason))


@router.get("/change-requests/waiting")
def waiting(principal: CurrentPrincipal, db: DB) -> list[ChangeRequestOut]:
    """Requests waiting for the reader's decision, or approved and waiting to be applied by them."""
    return [ChangeRequestOut(**row) for row in change_requests.waiting_for(db, principal)]


@router.post("/change-requests/{request_id}/decide")
def decide(request_id: uuid.UUID, data: DecisionInput, principal: CurrentPrincipal, db: DB) -> ChangeRequestOut:
    request = change_requests.decide(db, principal, request_id, data.decision, data.remark, data.exempt, data.exemption_reason)
    return _out(db, principal, request)


@router.post("/change-requests/{request_id}/withdraw")
def withdraw(request_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> ChangeRequestOut:
    return _out(db, principal, change_requests.withdraw(db, principal, request_id))


@router.post("/change-requests/{request_id}/apply")
def apply(request_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> ChangeRequestOut:
    return _out(db, principal, change_requests.apply(db, principal, request_id))


@router.post("/penalties/{penalty_id}/waive")
def waive(penalty_id: uuid.UUID, data: WaiveInput, principal: CurrentPrincipal, db: DB) -> PenaltyOut:
    return PenaltyOut.model_validate(change_requests.waive(db, principal, penalty_id, data.reason))

"""Programme runs, penalty rules and committees (Phase 2 step 1). Any staff member reads them; changes are permissioned."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..schemas.programmes import (
    CommitteeChangeInput,
    CommitteeCreateInput,
    CommitteeOut,
    PenaltyRuleInput,
    PenaltyRuleOut,
    Programme,
    RunChangeInput,
    RunCreateInput,
    RunOut,
)
from ..services import programmes

router = APIRouter(prefix="/api", tags=["programmes"])
DB = Annotated[Session, Depends(get_db)]


@router.get("/programme-runs")
def runs(principal: CurrentPrincipal, db: DB, department: int | None = None) -> list[RunOut]:
    return [RunOut(**row) for row in programmes.runs(db, principal, department)]


@router.post("/programme-runs", status_code=201)
def create_run(data: RunCreateInput, principal: CurrentPrincipal, db: DB) -> RunOut:
    return RunOut(**programmes.create_run(db, principal, data.model_dump()))


@router.patch("/programme-runs/{run_id}")
def change_run(run_id: uuid.UUID, data: RunChangeInput, principal: CurrentPrincipal, db: DB) -> RunOut:
    changes = data.model_dump(exclude_unset=True, exclude={"reason"})
    return RunOut(**programmes.change_run(db, principal, run_id, changes, data.reason))


@router.get("/penalty-rules")
def penalty_rules(principal: CurrentPrincipal, db: DB) -> list[PenaltyRuleOut]:
    return [PenaltyRuleOut.model_validate(rule) for rule in programmes.penalty_rules(db, principal)]


@router.patch("/penalty-rules/{rule_id}")
def change_penalty_rule(rule_id: uuid.UUID, data: PenaltyRuleInput, principal: CurrentPrincipal, db: DB) -> PenaltyRuleOut:
    return PenaltyRuleOut.model_validate(programmes.change_penalty_rule(db, principal, rule_id, data.percent, data.reason))


@router.get("/committees")
def committees(
    principal: CurrentPrincipal, db: DB, department: int | None = None, programme: Programme | None = None
) -> list[CommitteeOut]:
    return [CommitteeOut(**row) for row in programmes.committees(db, principal, department, programme)]


@router.post("/committees", status_code=201)
def create_committee(data: CommitteeCreateInput, principal: CurrentPrincipal, db: DB) -> CommitteeOut:
    return CommitteeOut(**programmes.create_committee(db, principal, data.model_dump()))


@router.get("/committees/{committee_id}")
def get_committee(committee_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> CommitteeOut:
    return CommitteeOut(**programmes.committee(db, principal, committee_id))


@router.patch("/committees/{committee_id}")
def change_committee(committee_id: uuid.UUID, data: CommitteeChangeInput, principal: CurrentPrincipal, db: DB) -> CommitteeOut:
    changes = data.model_dump(exclude_unset=True, exclude={"reason"})
    return CommitteeOut(**programmes.change_committee(db, principal, committee_id, changes, data.reason))

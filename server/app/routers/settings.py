"""Settings for super admins (Phase 1 step 8): departments, academic terms, feature flags, the release freeze."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from .. import permissions
from ..auth import CurrentPrincipal
from ..db import get_db
from ..schemas.academics import DepartmentOut
from ..schemas.people import ReasonInput
from ..schemas.settings import (
    DepartmentChangeInput,
    DepartmentCreateInput,
    DepartmentSettingOut,
    FlagInput,
    FlagOut,
    FreezeInput,
    FreezeOut,
    TermCreateInput,
    TermOut,
    ValueInput,
    ValueOut,
)
from ..services import freeze, settings

router = APIRouter(prefix="/api/settings", tags=["settings"])
DB = Annotated[Session, Depends(get_db)]


def _gate(principal) -> None:
    # Reading the settings is part of editing them: only super admins see this area.
    permissions.require(principal, "settings.edit", entity="settings")


@router.get("/departments")
def departments(principal: CurrentPrincipal, db: DB) -> list[DepartmentSettingOut]:
    _gate(principal)
    return [DepartmentSettingOut(**row) for row in settings.departments_with_counts(db)]


@router.post("/departments", status_code=201)
def create_department(data: DepartmentCreateInput, principal: CurrentPrincipal, db: DB) -> DepartmentOut:
    return DepartmentOut.model_validate(settings.create_department(db, principal, data.code, data.name))


@router.patch("/departments/{department_id}")
def change_department(department_id: int, data: DepartmentChangeInput, principal: CurrentPrincipal, db: DB) -> DepartmentOut:
    """Rename or deactivate, with a reason. Departments are never deleted (history stays whole)."""
    department = settings.change_department(db, principal, department_id, name=data.name, active=data.active, reason=data.reason)
    return DepartmentOut.model_validate(department)


@router.get("/terms")
def terms(principal: CurrentPrincipal, db: DB) -> list[TermOut]:
    _gate(principal)
    return [TermOut.model_validate(term) for term in settings.terms(db)]


@router.post("/terms", status_code=201)
def create_term(data: TermCreateInput, principal: CurrentPrincipal, db: DB) -> TermOut:
    return TermOut.model_validate(settings.create_term(db, principal, data.name, data.starts_on, data.ends_on))


@router.post("/terms/{term_id}/current")
def make_current(term_id: uuid.UUID, data: ReasonInput, principal: CurrentPrincipal, db: DB) -> TermOut:
    return TermOut.model_validate(settings.make_current(db, principal, term_id, data.reason))


@router.get("/flags")
def flags(principal: CurrentPrincipal, db: DB) -> list[FlagOut]:
    _gate(principal)
    return [FlagOut(**row) for row in settings.flags(db)]


@router.put("/flags/{key}", status_code=204)
def set_flag(key: str, data: FlagInput, principal: CurrentPrincipal, db: DB) -> Response:
    settings.set_flag(db, principal, key, data.enabled, data.note)
    return Response(status_code=204)


@router.get("/freeze")
def get_freeze(principal: CurrentPrincipal, db: DB) -> FreezeOut:
    _gate(principal)
    value = freeze.current(db)
    return FreezeOut(on=value is not None, reason=value and value["reason"], by=value and value["by"], at=value and value["at"])


@router.put("/freeze")
def set_freeze(data: FreezeInput, principal: CurrentPrincipal, db: DB) -> FreezeOut:
    """The same switch as `kpp freeze` on the server: production releases wait while it is on."""
    value = settings.set_release_freeze(db, principal, data.on, data.reason)
    return FreezeOut(on=value["on"], reason=value["reason"], by=value["by"], at=value["at"])


@router.get("/values")
def values(principal: CurrentPrincipal, db: DB) -> list[ValueOut]:
    """Policy numbers and dates (the repeat-check threshold, the Mini topic deadline, and more as phases arrive)."""
    return [ValueOut(**row) for row in settings.values(db, principal)]


@router.put("/values/{key}", status_code=204)
def set_value(key: str, data: ValueInput, principal: CurrentPrincipal, db: DB) -> Response:
    settings.set_value(db, principal, key, data.value, data.reason)
    return Response(status_code=204)

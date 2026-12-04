"""Reading the activity log (Phase 1 step 6). Scoped: super admins see everything, department staff their department.
Mentors' team timelines and the students' filtered team timeline arrive with teams in Phase 2."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import permissions
from ..auth import CurrentPrincipal
from ..db import get_db
from ..models import AuditLog
from ..schemas.log import LogEntryOut, LogPage

router = APIRouter(prefix="/api", tags=["log"])


@router.get("/log")
def read_log(
    principal: CurrentPrincipal,
    db: Annotated[Session, Depends(get_db)],
    actor: uuid.UUID | None = None,
    action: Annotated[str | None, Query(max_length=64)] = None,
    entity_type: Annotated[str | None, Query(max_length=32)] = None,
    entity_id: Annotated[str | None, Query(max_length=40)] = None,
    person: uuid.UUID | None = None,
    department: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> LogPage:
    """Newest first. `action` matches a prefix, so "roles" finds roles.assign and roles.revoke. `person` finds every entry
    about one person, including roles given to or taken from them."""
    permissions.require_any(principal, "log.view")
    conditions = [permissions.scope_filter(principal, "log.view", department=AuditLog.department_id)]
    if actor is not None:
        conditions.append(AuditLog.actor_id == actor)
    if action:
        conditions.append(AuditLog.action.startswith(action, autoescape=True))
    if entity_type:
        conditions.append(AuditLog.entity_type == entity_type)
    if entity_id:
        conditions.append(AuditLog.entity_id == entity_id)
    if person is not None:
        # Everything about one person: entries on their record, and entries whose change names them (e.g. a role given).
        text_id = str(person)
        conditions.append(
            or_(
                (AuditLog.entity_type == "person") & (AuditLog.entity_id == text_id),
                AuditLog.after["person_id"].astext == text_id,
                AuditLog.before["person_id"].astext == text_id,
            )
        )
    if department is not None:
        conditions.append(AuditLog.department_id == department)
    if since is not None:
        conditions.append(AuditLog.at >= since)
    if until is not None:
        conditions.append(AuditLog.at < until)
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions)) or 0
    rows = db.scalars(select(AuditLog).where(*conditions).order_by(AuditLog.id.desc()).limit(limit).offset(offset))
    show_ip = "super_admin" in principal.roles()
    items = []
    for row in rows:
        entry = LogEntryOut.model_validate(row)
        if not show_ip:
            entry.ip = None
        items.append(entry)
    return LogPage(items=items, total=total)

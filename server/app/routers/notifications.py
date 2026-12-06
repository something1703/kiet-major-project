"""The bell (Phase 2 step 8): each person's own notifications."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..schemas.notifications import NotificationOut, NotificationPage, UnreadOut
from ..services import notifications

router = APIRouter(prefix="/api/notifications", tags=["notifications"])
DB = Annotated[Session, Depends(get_db)]


@router.get("")
def mine(
    principal: CurrentPrincipal,
    db: DB,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotificationPage:
    rows, total, unread = notifications.mine(db, principal, unread_only=unread_only, limit=limit, offset=offset)
    return NotificationPage(items=[NotificationOut.model_validate(row) for row in rows], total=total, unread=unread)


@router.get("/unread")
def unread(principal: CurrentPrincipal, db: DB) -> UnreadOut:
    """For the bell's badge; cheap enough to ask on every page."""
    return UnreadOut(unread=notifications.unread_count(db, principal))


@router.post("/{notification_id}/read")
def read_one(notification_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> UnreadOut:
    notifications.mark_read(db, principal, notification_id)
    return UnreadOut(unread=notifications.unread_count(db, principal))


@router.post("/read-all")
def read_all(principal: CurrentPrincipal, db: DB) -> UnreadOut:
    notifications.mark_read(db, principal)
    return UnreadOut(unread=0)

"""Department events and the schedule (docs/plan/06-events-and-schedule.md)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy.orm import Session

from ..auth import CurrentPrincipal
from ..db import get_db
from ..models import EVENT_KINDS
from ..schemas import Input
from ..services import event_marks, events

router = APIRouter(prefix="/api/events", tags=["events"])
DB = Annotated[Session, Depends(get_db)]
Kind = Literal[EVENT_KINDS]  # type: ignore[valid-type]


class CriterionInput(Input):
    title: str = Field(min_length=1, max_length=200)
    max_marks: Decimal = Field(gt=0, le=1000, decimal_places=2)


class EventFields(Input):
    kind: Kind = "other"
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=4000)
    department_id: int | None = None
    programme: Literal["major", "mini"] | None = None
    batch_id: uuid.UUID | None = None
    phase_id: uuid.UUID | None = None
    starts_at: datetime
    ends_at: datetime | None = None
    room_id: uuid.UUID | None = None
    venue: str = Field(default="", max_length=300)
    link: str | None = Field(default=None, max_length=500)
    notify_staff: bool = False
    # A marked event: the total the admin chooses (50, 80, 100...), optionally split into criteria that add up to it.
    max_marks: Decimal | None = Field(default=None, gt=0, le=1000, decimal_places=2)
    criteria: list[CriterionInput] | None = Field(default=None, max_length=20)


class EventChange(Input):
    kind: Kind | None = None
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    department_id: int | None = None
    programme: Literal["major", "mini"] | None = None
    batch_id: uuid.UUID | None = None
    phase_id: uuid.UUID | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    room_id: uuid.UUID | None = None
    venue: str | None = Field(default=None, max_length=300)
    link: str | None = Field(default=None, max_length=500)
    notify_staff: bool | None = None
    # Needed once the event is published: everyone told about it sees why it changed.
    reason: str | None = Field(default=None, min_length=10, max_length=2000)


class CancelInput(Input):
    reason: str = Field(min_length=10, max_length=2000)


@router.get("")
def listing(
    principal: CurrentPrincipal, db: DB, when: Literal["upcoming", "past"] = "upcoming", department: int | None = None
) -> list[dict[str, Any]]:
    return events.listing(db, principal, when=when, department_id=department)


@router.get("/overview")
def overview(principal: CurrentPrincipal, db: DB) -> list[dict[str, Any]]:
    """Every event in the reader's scope (a super admin's: all) with attendance and marking progress."""
    return event_marks.overview(db, principal)


@router.get("/options")
def options(principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    return events.options(db, principal)


@router.post("", status_code=201)
def create(data: EventFields, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    event = events.create(db, principal, data.model_dump())
    return events.detail(db, principal, event.id)


@router.get("/{event_id}")
def detail(event_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    return events.detail(db, principal, event_id)


@router.patch("/{event_id}")
def update(event_id: uuid.UUID, data: EventChange, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    # Only the fields sent change; an empty value sent on purpose (no end, no room) clears it.
    changes = data.model_dump(exclude_unset=True)
    reason = changes.pop("reason", None)
    for required in ("kind", "title", "description", "starts_at", "venue", "notify_staff"):
        if changes.get(required, ...) is None:
            del changes[required]
    events.update(db, principal, event_id, changes, reason)
    return events.detail(db, principal, event_id)


@router.post("/{event_id}/publish")
def publish(event_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    events.publish(db, principal, event_id)
    return events.detail(db, principal, event_id)


@router.post("/{event_id}/cancel")
def cancel(event_id: uuid.UUID, data: CancelInput, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    events.cancel(db, principal, event_id, data.reason)
    return events.detail(db, principal, event_id)


# ---------- Taking an event: attendance and marks (docs/plan/06 §7) ----------


class RubricInput(Input):
    max_marks: Decimal | None = Field(default=None, gt=0, le=1000, decimal_places=2)
    criteria: list[CriterionInput] | None = Field(default=None, max_length=20)


class AssessorInput(Input):
    person_id: uuid.UUID


class AttendanceEntry(Input):
    person_id: uuid.UUID
    status: Literal["present", "absent", "leave"]


class AttendanceInput(Input):
    entries: list[AttendanceEntry] = Field(min_length=1, max_length=2000)
    reason: str | None = Field(default=None, min_length=10, max_length=2000)


class MarksInput(Input):
    values: dict[uuid.UUID, Decimal] = Field(default_factory=dict)
    remark: str | None = Field(default=None, max_length=2000)
    reason: str | None = Field(default=None, min_length=10, max_length=2000)


@router.put("/{event_id}/rubric")
def rubric(event_id: uuid.UUID, data: RubricInput, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    criteria = [c.model_dump() for c in data.criteria] if data.criteria else None
    event_marks.change_rubric(db, principal, event_id, data.max_marks, criteria)
    return events.detail(db, principal, event_id)


@router.post("/{event_id}/assessors")
def add_assessor(event_id: uuid.UUID, data: AssessorInput, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    event_marks.add_assessor(db, principal, event_id, data.person_id)
    return events.detail(db, principal, event_id)


@router.post("/{event_id}/assessors/{person_id}/remove")
def remove_assessor(event_id: uuid.UUID, person_id: uuid.UUID, data: CancelInput, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    event_marks.remove_assessor(db, principal, event_id, person_id, data.reason)
    return events.detail(db, principal, event_id)


@router.get("/{event_id}/roster")
def roster(event_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    return event_marks.roster(db, principal, event_id)


@router.post("/{event_id}/attendance")
def attendance(event_id: uuid.UUID, data: AttendanceInput, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    entries = [entry.model_dump() for entry in data.entries]
    event_marks.set_attendance(db, principal, event_id, entries, data.reason)
    return event_marks.roster(db, principal, event_id)


@router.put("/{event_id}/marks/{student_id}")
def marks(event_id: uuid.UUID, student_id: uuid.UUID, data: MarksInput, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    return event_marks.save_marks(db, principal, event_id, student_id, data.values, data.remark, data.reason)


@router.post("/{event_id}/release")
def release(event_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> dict[str, Any]:
    event_marks.release(db, principal, event_id)
    return events.detail(db, principal, event_id)

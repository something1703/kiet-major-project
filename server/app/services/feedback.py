"""Feedback (Phase 5 step 2; Major Project Policy §13): a rating and two short answers from anyone, once per phase;
super admins read it with filters and export it."""

import io
import uuid
from typing import Any

from openpyxl import Workbook
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..models import Department, Feedback, Person, Phase
from ..permissions import Principal
from . import audit


def give(db: Session, principal: Principal, *, phase_id: uuid.UUID | None, role: str, rating: int, worked: str, improve: str) -> Feedback:
    grant = permissions.require(principal, "feedback.submit", entity="feedback")
    if phase_id is not None and db.get(Phase, phase_id) is None:
        raise ApiError("This phase was not found.", 404)
    row = Feedback(
        id=uuid7(),
        person_id=principal.person_id,
        role=role,
        phase_id=phase_id,
        department_id=principal.department_id,
        rating=rating,
        worked=worked,
        improve=improve,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError("You have already given feedback on this phase. Thank you.", 409) from exc
    audit.record(db, principal.audit_actor(grant), "feedback.give", "feedback", row.id, after={"rating": rating, "phase_id": phase_id})
    db.commit()
    return row


def listing(
    db: Session, principal: Principal, *, phase_id: uuid.UUID | None, role: str | None, department_id: int | None
) -> dict[str, Any]:
    permissions.require(principal, "feedback.view", entity="feedback")
    query = (
        select(Feedback, Person.name, Department.code, Phase.name)
        .join(Person, Person.id == Feedback.person_id)
        .outerjoin(Department, Department.id == Feedback.department_id)
        .outerjoin(Phase, Phase.id == Feedback.phase_id)
    )
    if phase_id:
        query = query.where(Feedback.phase_id == phase_id)
    if role:
        query = query.where(Feedback.role == role)
    if department_id:
        query = query.where(Feedback.department_id == department_id)
    rows = db.execute(query.order_by(Feedback.created_at.desc()).limit(1000)).all()
    average = db.scalar(select(func.avg(Feedback.rating)).where(Feedback.id.in_([r[0].id for r in rows]))) if rows else None
    return {
        "count": len(rows),
        "average": round(float(average), 2) if average is not None else None,
        "items": [
            {
                "id": f.id,
                "name": name,
                "department": dept,
                "phase": phase,
                "role": f.role,
                "rating": f.rating,
                "worked": f.worked,
                "improve": f.improve,
                "created_at": f.created_at,
            }
            for f, name, dept, phase in rows
        ],
    }


def export(db: Session, principal: Principal) -> bytes:
    data = listing(db, principal, phase_id=None, role=None, department_id=None)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Feedback"
    sheet.append(["Date", "Name", "Department", "Phase", "Role", "Rating", "What worked", "What to improve"])
    for item in data["items"]:
        sheet.append(
            [
                item["created_at"].date(),
                item["name"],
                item["department"],
                item["phase"],
                item["role"],
                item["rating"],
                item["worked"],
                item["improve"],
            ]
        )
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()

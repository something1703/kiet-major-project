"""Rejections (Phase 3 step 6): any rejection, of a proposal, a submission, later a phase or an outcome, is a row with a
remark that every member sees. Each member gets a notification and a red banner until they open it; it stays on the team
timeline for good."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..ids import uuid7
from ..models import Person, Rejection, Team, TeamMember
from ..permissions import Principal
from . import audit, notifications


def record(
    db: Session,
    principal: Principal,
    team: Team,
    *,
    target_kind: str,
    target_id: uuid.UUID,
    label: str,
    remark: str,
    resubmit_until: datetime | None = None,
) -> Rejection:
    """Adds the rejection and tells every current member (in the caller's transaction, before its log entry)."""
    rejection = Rejection(
        id=uuid7(),
        team_id=team.id,
        target_kind=target_kind,
        target_id=target_id,
        target_label=label,
        remark=remark,
        rejected_by=principal.person_id,
        resubmit_until=resubmit_until,
    )
    db.add(rejection)
    db.flush()
    members = list(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))))
    notifications.notify(
        db,
        members,
        kind="rejection",
        key=f"rejection:{rejection.id}",
        title=f"{label} was rejected ({team.code})",
        body=f"{principal.name}: {remark}",
        student_link=f"/team/?id={team.id}",
        staff_link=f"/staff/team/?id={team.id}",
        skip=principal.person_id,
    )
    return rejection


def banner(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """Rejections of the reader's teams that they have not opened yet (students only)."""
    if principal.kind != "student":
        return []
    rows = db.execute(
        select(Rejection, Team.code, Person.name)
        .join(Team, Team.id == Rejection.team_id)
        .join(TeamMember, (TeamMember.team_id == Team.id) & (TeamMember.person_id == principal.person_id) & TeamMember.left_at.is_(None))
        .join(Person, Person.id == Rejection.rejected_by)
        .where(~Rejection.seen_by.any(principal.person_id))
        .order_by(Rejection.rejected_at.desc())
    ).all()
    return [
        {
            "id": rejection.id,
            "team_id": rejection.team_id,
            "team_code": code,
            "label": rejection.target_label,
            "remark": rejection.remark,
            "rejected_by": name,
            "rejected_at": rejection.rejected_at,
        }
        for rejection, code, name in rows
    ]


def mark_seen(db: Session, principal: Principal, rejection_id: uuid.UUID) -> None:
    rejection = db.get(Rejection, rejection_id)
    member = rejection is not None and db.scalar(
        select(func.count())
        .select_from(TeamMember)
        .where(TeamMember.team_id == rejection.team_id, TeamMember.person_id == principal.person_id, TeamMember.left_at.is_(None))
    )
    if not member:
        raise ApiError("This rejection was not found.", 404)
    db.execute(
        update(Rejection)
        .where(Rejection.id == rejection_id, ~Rejection.seen_by.any(principal.person_id))
        .values(seen_by=func.array_append(Rejection.seen_by, principal.person_id))
    )
    audit.record(db, principal.audit_actor(), "rejection.seen", "rejection", rejection_id, team_id=rejection.team_id)
    db.commit()

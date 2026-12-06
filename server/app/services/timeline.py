"""The team timeline (Phase 3 step 6): allocation, changes, proposal versions and decisions, submissions and reviews,
rejections and progress reviews, newest first, from the activity log (the single record of what happened).

Students read their own team's timeline without staff-only detail: progress reviews show their date only, staff notes
and contact views are left out.
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AuditLog, Rejection
from ..permissions import Principal
from . import teams

# What students see, and which of each entry's details.
STUDENT_ACTIONS: dict[str, tuple[str, ...]] = {
    "team.create": ("code",),
    "team.allocate": ("bank_entry", "title"),
    "team.member.add": ("member",),
    "team.member.remove": ("member",),
    "team.leader": ("leader",),
    "team.mentor.assign": ("supervisor", "co_supervisor"),
    "team.mentor.end": ("supervisor", "co_supervisor"),
    "team.change": ("title", "status"),
    "change_request.raise": ("kind",),
    "change_request.recommend": ("status",),
    "change_request.approve": ("status", "penalty_percent"),
    "change_request.reject": ("status",),
    "change_request.apply": ("penalty_percent",),
    "change_request.withdraw": (),
    "proposal.submit": ("version",),
    "proposal.approve": ("status", "version"),
    "proposal.return": ("version",),
    "proposal.reject": ("version",),
    "submission.upload": ("slot", "version", "late"),
    "submission.accept": ("slot", "version"),
    "submission.return": ("slot", "version"),
    "submission.reject": ("slot", "version"),
    "progress.add": ("review_date",),
    "penalty.waive": (),
}


def for_team(db: Session, principal: Principal, team_id: uuid.UUID, limit: int = 100) -> dict[str, list[dict[str, Any]]]:
    team = teams.get_visible(db, principal, team_id)
    student = principal.kind == "student"
    query = select(AuditLog).where(AuditLog.team_id == team.id).order_by(AuditLog.id.desc()).limit(limit * 2 if student else limit)
    items = []
    for entry in db.scalars(query):
        if student:
            if entry.action not in STUDENT_ACTIONS:
                continue
            keys = STUDENT_ACTIONS[entry.action]
            after = {k: v for k, v in (entry.after or {}).items() if k in keys}
            reason = entry.reason if entry.action.startswith(("change_request", "proposal.return", "submission.return")) else None
            items.append(
                {
                    "at": entry.at,
                    "action": entry.action,
                    "actor": entry.actor_label,
                    "role": entry.actor_role,
                    "after": after,
                    "reason": reason,
                }
            )
        else:
            if entry.action == "contact_viewed":
                continue
            items.append(
                {
                    "at": entry.at,
                    "action": entry.action,
                    "actor": entry.actor_label,
                    "role": entry.actor_role,
                    "after": entry.after or {},
                    "reason": entry.reason,
                }
            )
        if len(items) >= limit:
            break
    rejections = [
        {
            "id": r.id,
            "label": r.target_label,
            "remark": r.remark,
            "rejected_at": r.rejected_at,
            "seen": principal.person_id in (r.seen_by or []),
        }
        for r in db.scalars(select(Rejection).where(Rejection.team_id == team.id).order_by(Rejection.rejected_at.desc()))
    ]
    return {"rejections": rejections, "events": items}

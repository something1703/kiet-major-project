"""Messages from staff to groups of students (docs/plan/07-registration-and-messages.md §5).

The sender picks who: a department, a batch, a section, a programme run's students (all, or only those without a team),
or chosen teams. The audience is checked against `messages.send` before anything is sent; each recipient gets one
notification and one email (keyed by the message, so a retry never sends twice). The sender's history is the broadcast
table; the log has who sent what to whom.
"""

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import permissions
from ..errors import ApiError
from ..ids import uuid7
from ..models import Batch, Broadcast, Department, Person, ProgrammeRun, Section, Team, TeamMember
from ..permissions import Principal, Target
from . import audit, limits, notifications

SENDS_PER_HOUR = 20
LIVE_TEAMS = ("forming", "active")


def _in_team(programme: str):
    return (
        select(TeamMember.person_id)
        .join(Team, Team.id == TeamMember.team_id)
        .where(TeamMember.programme == programme, TeamMember.left_at.is_(None), Team.status.in_(LIVE_TEAMS))
    )


def resolve(db: Session, principal: Principal, audience: dict[str, Any]) -> tuple[list[uuid.UUID], str, int | None]:
    """(recipients, a label for the history, the department it concerns). Refuses an audience outside the sender's scope."""
    kind = audience.get("kind")
    students = select(Person.id).where(Person.kind == "student", Person.active)

    def need(target: Target) -> None:
        permissions.require(principal, "messages.send", target, entity="broadcast")

    if kind == "department":
        department = db.get(Department, audience.get("department_id"))
        if department is None:
            raise ApiError("Choose a department.", 422)
        need(Target(department_id=department.id))
        ids = db.scalars(students.where(Person.department_id == department.id)).all()
        return list(ids), f"All {department.code} students", department.id
    if kind == "batch":
        batch = db.get(Batch, audience.get("batch_id"))
        if batch is None:
            raise ApiError("Choose a batch.", 422)
        need(Target(department_id=batch.department_id))
        return list(db.scalars(students.where(Person.batch_id == batch.id))), f"{batch.name} students", batch.department_id
    if kind == "section":
        section = db.get(Section, audience.get("section_id"))
        if section is None:
            raise ApiError("Choose a section.", 422)
        batch = db.get(Batch, section.batch_id)
        need(Target(department_id=batch.department_id, section_id=str(section.id)))
        ids = list(db.scalars(students.where(Person.section_id == section.id)))
        return ids, f"{batch.name} section {section.name}", batch.department_id
    if kind in ("run_all", "run_no_team"):
        run = db.get(ProgrammeRun, audience.get("run_id"))
        if run is None:
            raise ApiError("Choose a programme run.", 422)
        batch = db.get(Batch, run.batch_id)
        need(Target(department_id=batch.department_id, programme=run.programme))
        query = students.where(Person.batch_id == batch.id)
        if kind == "run_no_team":
            query = query.where(Person.id.not_in(_in_team(run.programme)))
            return list(db.scalars(query)), f"{run.name} ({batch.name}): students without a team", batch.department_id
        return list(db.scalars(query)), f"{run.name} ({batch.name}): all students", batch.department_id
    if kind == "teams":
        team_ids = [uuid.UUID(str(t)) for t in audience.get("team_ids") or []]
        if not team_ids:
            raise ApiError("Choose at least one team.", 422)
        found = list(db.scalars(select(Team).where(Team.id.in_(team_ids))))
        if len(found) != len(set(team_ids)):
            raise ApiError("Some of these teams were not found.", 404)
        for team in found:
            need(Target(department_id=team.department_id, programme=team.programme, team_ids=frozenset({str(team.id)})))
        ids = db.scalars(
            select(TeamMember.person_id).where(TeamMember.team_id.in_(team_ids), TeamMember.left_at.is_(None)).distinct()
        ).all()
        departments = {t.department_id for t in found}
        label = ", ".join(sorted(t.code for t in found)[:5]) + (f" and {len(found) - 5} more" if len(found) > 5 else "")
        return list(ids), f"Teams {label}", departments.pop() if len(departments) == 1 else None
    raise ApiError("Choose who gets the message.", 422)


def preview(db: Session, principal: Principal, audience: dict[str, Any]) -> dict[str, Any]:
    ids, label, _ = resolve(db, principal, audience)
    return {"recipients": len(ids), "label": label}


def send(db: Session, principal: Principal, audience: dict[str, Any], title: str, body: str, link: str | None) -> Broadcast:
    permissions.require_any(principal, "messages.send")
    title, body = " ".join(title.split()), body.strip()
    if len(title) < 5 or not body:
        raise ApiError("Write a subject (at least 5 characters) and the message.", 422)
    if link and not link.startswith("/"):
        raise ApiError("A link points to a page of the portal, such as /team/ or /schedule/.", 422)
    ids, label, department_id = resolve(db, principal, audience)
    if not ids:
        raise ApiError("Nobody is in this group, so nothing was sent.", 422, code="no_recipients")
    limits.hit(
        f"broadcast:{principal.person_id}", SENDS_PER_HOUR, timedelta(hours=1), "You have sent many messages this hour. Try again later."
    )
    message = Broadcast(
        id=uuid7(),
        sent_by=principal.person_id,
        department_id=department_id,
        audience=audience,
        audience_label=label,
        title=title,
        body=body,
        link=link,
        recipients=len(ids),
    )
    db.add(message)
    db.flush()
    sent = notifications.notify(
        db,
        ids,
        kind="message",
        key=f"broadcast:{message.id}",
        title=title,
        body=f"{body}\n\n— {principal.name}",
        student_link=link,
    )
    message.recipients = sent
    audit.record(
        db,
        principal.audit_actor(permissions.granting(principal, "messages.send", Target(department_id=department_id))),
        "message.send",
        "broadcast",
        message.id,
        after={"to": label, "recipients": sent, "title": title},
        department_id=department_id,
    )
    db.commit()
    return message


def history(db: Session, principal: Principal) -> list[dict[str, Any]]:
    """Messages the reader sent, and those sent to their departments (super admins: all)."""
    permissions.require_any(principal, "messages.send")
    scope = permissions.scope_filter(principal, "messages.send", department=Broadcast.department_id)
    rows = db.execute(
        select(Broadcast, Person.name)
        .join(Person, Person.id == Broadcast.sent_by)
        .where(scope | (Broadcast.sent_by == principal.person_id))
        .order_by(Broadcast.created_at.desc())
        .limit(100)
    ).all()
    return [
        {
            "id": b.id,
            "kind": "absence" if (b.audience or {}).get("kind") == "absence" else "message",
            "to": b.audience_label,
            "title": b.title,
            "body": b.body,
            "link": b.link,
            "recipients": b.recipients,
            "sent_by": name,
            "sent_at": b.created_at,
        }
        for b, name in rows
    ]

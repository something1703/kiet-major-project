"""Messages from staff to groups of students (docs/plan/07-registration-and-messages.md §5).

The sender picks who: a department, a batch, a section, a programme run's students (all, or only those without a team),
or chosen teams (a guide: only the teams they guide, 11 Dec 2026). The body may use a few formatting marks
(emails/rich.py); the sender sees the exact email first (`preview_email`) and can send it to themselves (`send_test`).
Replies reach the sender: each email carries their address as Reply-To. The audience is checked against
`messages.send` before anything is sent; each recipient gets one notification and one email (keyed by the message, so a
retry never sends twice). The sender's history is the broadcast
table; the log has who sent what to whom.
"""

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import permissions
from ..config import get_settings
from ..emails import Email, templates
from ..errors import ApiError
from ..ids import uuid7
from ..models import Batch, Broadcast, Department, Person, ProgrammeRun, Section, Team, TeamMember
from ..permissions import Grant, Principal, Target
from . import audit, jobs, limits, notifications

SENDS_PER_HOUR = 20
TESTS_PER_HOUR = 20
LIVE_TEAMS = ("forming", "active")


def _in_team(programme: str):
    return (
        select(TeamMember.person_id)
        .join(Team, Team.id == TeamMember.team_id)
        .where(TeamMember.programme == programme, TeamMember.left_at.is_(None), Team.status.in_(LIVE_TEAMS))
    )


def resolve(db: Session, principal: Principal, audience: dict[str, Any]) -> tuple[list[uuid.UUID], str, int | None]:
    """(recipients, a label for the history, the department it concerns). Refuses an audience outside the sender's scope."""
    recipients, label, department_id, _ = _resolve(db, principal, audience)
    return recipients, label, department_id


def _resolve(db: Session, principal: Principal, audience: dict[str, Any]) -> tuple[list[uuid.UUID], str, int | None, Grant | None]:
    """resolve() and the grant that allowed it (for the log: a guide sends as a guide)."""
    grants: list[Grant] = []
    recipients, label, department_id = _audience(db, principal, audience, grants)
    return recipients, label, department_id, grants[-1] if grants else None


def _audience(db: Session, principal: Principal, audience: dict[str, Any], grants: list[Grant]) -> tuple[list[uuid.UUID], str, int | None]:
    kind = audience.get("kind")
    students = select(Person.id).where(Person.kind == "student", Person.active)

    def need(target: Target) -> None:
        grants.append(permissions.require(principal, "messages.send", target, entity="broadcast"))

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


def _clean(title: str, body: str, link: str | None) -> tuple[str, str, str | None]:
    title, body, link = " ".join(title.split()), body.strip(), (link or "").strip() or None
    if len(title) < 5 or not body:
        raise ApiError("Write a subject (at least 5 characters) and the message.", 422)
    if link and (not link.startswith("/") or link.startswith("//")):
        raise ApiError("A link points to a page of the portal, such as /team/ or /schedule/.", 422)
    return title, body, link


def _sender(db: Session, principal: Principal) -> tuple[str, str]:
    """(name, email) of the sender: replies to a message reach them."""
    person = db.get(Person, principal.person_id)
    if person is None or not person.email:
        raise ApiError("Your account has no email address, so a message cannot name you for replies.", 422)
    return principal.name, str(person.email)


def _render(title: str, body: str, link: str | None, sender: tuple[str, str], recipient_name: str | None) -> templates.Rendered:
    """The email exactly as each recipient gets it (notifications.notify renders it the same way)."""
    base_url = get_settings().public_url.rstrip("/")
    return templates.render(
        kind="message",
        title=title,
        body=f"{body}\n\n— {sender[0]}",
        link=f"{base_url}{link}" if link else None,
        recipient_name=recipient_name,
        rich=True,
        base_url=base_url,
        reply_to_name=sender[0],
    )


def preview_email(
    db: Session, principal: Principal, audience: dict[str, Any] | None, title: str, body: str, link: str | None
) -> dict[str, Any]:
    """The email as it will be sent, greeting the first recipient (or "Hello," before anyone is chosen). Sends nothing."""
    permissions.require_any(principal, "messages.send")
    title, body, link = _clean(title, body, link)
    name = None
    recipients = 0
    if audience:
        ids, _, _ = resolve(db, principal, audience)
        recipients = len(ids)
        if ids:
            name = db.scalar(select(Person.name).where(Person.id.in_(ids)).order_by(Person.name).limit(1))
    sender = _sender(db, principal)
    mail = _render(title, body, link, sender, name)
    return {
        "subject": mail.subject,
        "html": mail.html,
        "text": mail.text,
        "reply_to": sender[1],
        "greeting_name": name,
        "recipients": recipients,
    }


def send_test(db: Session, principal: Principal, title: str, body: str, link: str | None) -> dict[str, Any]:
    """The same email to the sender alone, marked as a test. Nothing goes to students or into the history."""
    permissions.require_any(principal, "messages.send")
    title, body, link = _clean(title, body, link)
    limits.hit(
        f"broadcast-test:{principal.person_id}",
        TESTS_PER_HOUR,
        timedelta(hours=1),
        "You have sent many test emails this hour. Try again later.",
    )
    sender = _sender(db, principal)
    mail = _render(title, body, link, sender, principal.name)
    jobs.enqueue_email(db, Email(to=sender[1], subject=f"[Test] {mail.subject}", text=mail.text, html=mail.html, reply_to=None))
    audit.record(db, principal.audit_actor(), "message.test", "broadcast", None, after={"to": sender[1], "title": title})
    db.commit()
    return {"to": sender[1]}


def send(db: Session, principal: Principal, audience: dict[str, Any], title: str, body: str, link: str | None) -> Broadcast:
    permissions.require_any(principal, "messages.send")
    title, body, link = _clean(title, body, link)
    ids, label, department_id, grant = _resolve(db, principal, audience)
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
        rich=True,
        reply_to=_sender(db, principal),
    )
    message.recipients = sent
    audit.record(
        db,
        principal.audit_actor(grant),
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
            # absence and marking: the emails after a review (absence_mail, pending_marks); message: a staff message.
            "kind": (b.audience or {}).get("kind") if (b.audience or {}).get("kind") in ("absence", "marking") else "message",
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

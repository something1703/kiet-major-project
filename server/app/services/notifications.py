"""Notifications (Phase 2 step 8): a row per person for the bell, and an email queued in the same transaction.

notify() is called by the service that made the change, inside its transaction and before its activity-log entry, so a
change and its notifications are saved together. Each event has a key; one notification per key per person, so a retried
request never notifies twice. Links are web paths: students and staff have their own pages for the same thing.
"""

import hashlib
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from email.utils import formataddr
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..config import get_settings
from ..emails import Email, templates
from ..errors import ApiError
from ..ids import uuid7
from ..models import Notification, Person, RoleAssignment
from ..permissions import Principal
from . import audit, jobs


def notify(
    db: Session,
    people: Iterable[uuid.UUID | None],
    *,
    kind: str,
    key: str,
    title: str,
    body: str = "",
    student_link: str | None = None,
    staff_link: str | None = None,
    email: bool = True,
    skip: uuid.UUID | None = None,
    rich: bool = False,
    reply_to: tuple[str, str] | None = None,
) -> int:
    """Notifies each active person once for this event (key). `skip` is usually the person who made the change.
    `rich`: the body uses the message marks (emails/rich.py). `reply_to`: (name, email) that replies reach."""
    ids = {person_id for person_id in people if person_id is not None and person_id != skip}
    if not ids:
        return 0
    settings = get_settings()
    # The person's id always fits: a long event key is shortened to its hash, never cut.
    event = key if len(key) <= 100 else hashlib.sha256(key.encode()).hexdigest()
    sent = 0
    for person in db.scalars(select(Person).where(Person.id.in_(ids), Person.active)):
        link = student_link if person.kind == "student" else staff_link
        idempotency_key = f"{event}:{person.id}"
        exists = db.scalar(select(Notification.id).where(Notification.idempotency_key == idempotency_key))
        if exists is not None:
            continue
        job_id = None
        if email:
            mail = templates.render(
                kind=kind,
                title=title,
                body=body,
                link=f"{settings.public_url.rstrip('/')}{link}" if link else None,
                recipient_name=person.name,
                rich=rich,
                base_url=settings.public_url,
                reply_to_name=reply_to[0] if reply_to else None,
            )
            job_id = jobs.enqueue_email(
                db,
                Email(
                    to=str(person.email),
                    subject=mail.subject,
                    text=mail.text,
                    html=mail.html,
                    reply_to=formataddr(reply_to) if reply_to else None,
                ),
                dedupe_key=f"notify:{idempotency_key}"[:200],
            )
        db.execute(
            insert(Notification)
            .values(
                id=uuid7(),
                person_id=person.id,
                kind=kind,
                title=title,
                body=body,
                link=link,
                idempotency_key=idempotency_key,
                email_job_id=job_id,
            )
            .on_conflict_do_nothing(index_elements=[Notification.idempotency_key])
        )
        sent += 1
    return sent


def holders(db: Session, role: str, scope_type: str, scope_id: object) -> list[uuid.UUID]:
    """People holding a role on a scope now, e.g. the deans of a department."""
    return list(
        db.scalars(
            select(RoleAssignment.person_id).where(
                RoleAssignment.role == role,
                RoleAssignment.scope_type == scope_type,
                RoleAssignment.scope_id == str(scope_id),
                RoleAssignment.revoked_at.is_(None),
            )
        )
    )


# ---------- The bell ----------


def mine(
    db: Session, principal: Principal, *, unread_only: bool = False, limit: int = 30, offset: int = 0
) -> tuple[list[Notification], int, int]:
    query = select(Notification).where(Notification.person_id == principal.person_id)
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    unread = unread_count(db, principal)
    rows = list(db.scalars(query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit).offset(offset)))
    return rows, total, unread


def unread_count(db: Session, principal: Principal) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.person_id == principal.person_id, Notification.read_at.is_(None))
        )
        or 0
    )


def mark_read(db: Session, principal: Principal, notification_id: uuid.UUID | None = None) -> int:
    """One notification, or all of the reader's. Only ever their own."""
    statement = update(Notification).where(Notification.person_id == principal.person_id, Notification.read_at.is_(None))
    if notification_id is not None:
        found = db.get(Notification, notification_id)
        if found is None or found.person_id != principal.person_id:
            raise ApiError("This notification was not found.", 404)
        statement = statement.where(Notification.id == notification_id)
    count = db.execute(statement.values(read_at=datetime.now(UTC))).rowcount or 0
    if count:
        after: dict[str, Any] = {"count": count}
        audit.record(db, principal.audit_actor(), "notifications.read", "notification", notification_id, after=after)
    db.commit()
    return count

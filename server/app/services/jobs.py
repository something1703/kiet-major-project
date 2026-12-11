"""Queueing background work (architecture §7). Call enqueue() inside the transaction of the change that causes the work
(the "outbox" pattern): if the change rolls back, the job never existed; if it commits, the worker will run it.
"""

from datetime import datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..emails import Email
from ..models import Job


def enqueue(
    db: Session, kind: str, payload: dict[str, Any] | None = None, *, run_at: datetime | None = None, dedupe_key: str | None = None
) -> int | None:
    """Adds a job to the caller's transaction. With a dedupe_key, a second job with the same key is silently skipped
    (returns None), so a retried request or a second scheduler never queues the same work twice."""
    values: dict[str, Any] = {"kind": kind, "payload": payload or {}, "dedupe_key": dedupe_key}
    if run_at is not None:
        values["run_at"] = run_at
    statement = insert(Job).values(**values).returning(Job.id)
    if dedupe_key is not None:
        statement = statement.on_conflict_do_nothing(index_elements=[Job.dedupe_key])
    return db.execute(statement).scalar_one_or_none()


def enqueue_email(db: Session, email: Email, *, dedupe_key: str | None = None) -> int | None:
    payload = {"to": email.to, "subject": email.subject, "text": email.text, "html": email.html}
    if email.reply_to:
        payload["reply_to"] = email.reply_to
    return enqueue(db, "email.send", payload, dedupe_key=dedupe_key)

"""What each kind of background job does (architecture §7). A handler runs in its own transaction; raising means
"try again later" (the worker retries with backoff, then marks the job failed and alerts).

Phase 1 kinds: email.send, log.anchor, cleanup, heartbeat. Phase 3: reminders.daily (jobs/reminders.py).
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import emails
from ..config import get_settings
from ..models import AuditLog, Job, LogAnchor, RateLimit
from ..services import audit, kpis
from . import reminders

IST = ZoneInfo("Asia/Kolkata")
Handler = Callable[[Session, dict[str, Any]], None]


def send_email(db: Session, payload: dict[str, Any]) -> None:
    emails.send(
        emails.Email(
            to=payload["to"], subject=payload["subject"], text=payload["text"], html=payload.get("html"), reply_to=payload.get("reply_to")
        )
    )


def anchor_log(db: Session, payload: dict[str, Any]) -> None:
    """The day's last activity-log entry and hash, kept in log_anchor and sent off the server by email (architecture §4).
    `kpp verify-log` compares the chain with these anchors, which catches entries removed from the end of the log."""
    settings = get_settings()
    last = db.execute(select(AuditLog.id, AuditLog.hash).order_by(AuditLog.id.desc()).limit(1)).first()
    if last is None:
        return
    day = datetime.fromisoformat(payload["date"]).date() if payload.get("date") else datetime.now(IST).date()
    if db.get(LogAnchor, day) is not None:
        return
    sent_to = settings.log_anchor_email or "not configured"
    db.add(LogAnchor(date=day, last_id=last.id, last_hash=last.hash, sent_to=sent_to, sent_at=datetime.now(UTC)))
    db.flush()
    if settings.log_anchor_email:
        text, html = emails.layout(
            f"Activity log anchor for {day.isoformat()}",
            [
                f"Last entry: {last.id}",
                f"Hash: {last.hash}",
                "Keep this email. It lets KIET check later that no entry up to this one was changed or removed (kpp verify-log).",
            ],
        )
        # Sent here, not queued: the anchor only counts once it has left the server. A send failure rolls the row back
        # and the job is retried.
        emails.send(emails.Email(to=settings.log_anchor_email, subject=f"KIET Projects log anchor {day.isoformat()}", text=text, html=html))
    audit.record(
        db,
        audit.SYSTEM,
        "log.anchor",
        "log_anchor",
        day.isoformat(),
        after={"last_id": last.id, "last_hash": last.hash, "sent_to": sent_to},
    )


def cleanup(db: Session, payload: dict[str, Any]) -> None:
    """Housekeeping: old rate-limit windows and old finished jobs. Never touches records or the activity log."""
    now = datetime.now(UTC)
    db.execute(delete(RateLimit).where(RateLimit.window_start < now - timedelta(days=1)))
    db.execute(delete(Job).where(Job.status == "done", Job.updated_at < now - timedelta(days=30)))


def heartbeat(db: Session, payload: dict[str, Any]) -> None:
    """Does nothing: its completion time is how /api/health knows the worker is alive."""


HANDLERS: dict[str, Handler] = {
    "email.send": send_email,
    "log.anchor": anchor_log,
    "cleanup": cleanup,
    "heartbeat": heartbeat,
    "reminders.daily": reminders.daily,
    "kpi.snapshot": kpis.snapshot,
}

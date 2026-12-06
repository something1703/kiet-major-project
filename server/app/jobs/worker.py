"""
The background worker: `python -m app.jobs.worker` (one container, same image as the API; architecture §7).

Each tick:
1. schedule: queue the periodic jobs that are due, each with a dedupe key, so restarts or a second worker never double them;
2. recover: jobs left "running" by a worker that died are queued again;
3. claim up to 10 due jobs with FOR UPDATE SKIP LOCKED (two workers never take the same job) and run each in its own
   transaction. A failure is retried after 1 min, 5 min, 30 min and 2 h, then the job is marked failed and alerted.
"""

import logging
import signal
import sys
import time
import traceback
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text

from .. import emails
from ..config import get_settings
from ..db import get_engine, get_sessionmaker
from ..services import jobs
from .handlers import HANDLERS

logger = logging.getLogger("app.jobs")

IST = ZoneInfo("Asia/Kolkata")
BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30), timedelta(hours=2))
MAX_ATTEMPTS = len(BACKOFF) + 1
STALE_AFTER = timedelta(minutes=15)
BATCH = 10
# The nightly jobs run after this time of day (IST), when the campus is quiet; backups run at 02:00 (deployment §6).
MORNING_AT = (8, 0)
NIGHTLY_AT = (0, 10)


@dataclass(frozen=True)
class Claimed:
    id: int
    kind: str
    payload: dict[str, Any]
    attempts: int


def schedule(now: datetime | None = None) -> None:
    now = now or datetime.now(UTC)
    local = now.astimezone(IST)
    with get_sessionmaker()() as db:
        jobs.enqueue(db, "heartbeat", dedupe_key=f"heartbeat:{now:%Y-%m-%dT%H:%M}")
        if (local.hour, local.minute) >= NIGHTLY_AT:
            day = local.date().isoformat()
            jobs.enqueue(db, "log.anchor", {"date": day}, dedupe_key=f"log.anchor:{day}")
            jobs.enqueue(db, "cleanup", dedupe_key=f"cleanup:{day}")
            jobs.enqueue(db, "kpi.snapshot", {"date": day}, dedupe_key=f"kpi.snapshot:{day}")
        if (local.hour, local.minute) >= MORNING_AT:
            # Reminders and digests (Phase 3 step 7), once a day in the morning.
            day = local.date().isoformat()
            jobs.enqueue(db, "reminders.daily", {"date": day}, dedupe_key=f"reminders.daily:{day}")
        db.commit()


def recover() -> int:
    """Jobs a dead worker left running go back to the queue (their attempt still counts)."""
    with get_engine().begin() as connection:
        result = connection.execute(
            text("UPDATE job SET status = 'queued', locked_at = NULL, updated_at = now() WHERE status = 'running' AND locked_at < :before"),
            {"before": datetime.now(UTC) - STALE_AFTER},
        )
        return result.rowcount or 0


def claim(limit: int = BATCH) -> list[Claimed]:
    with get_engine().begin() as connection:
        rows = connection.execute(
            text(
                """
                UPDATE job SET status = 'running', locked_at = now(), attempts = attempts + 1, updated_at = now()
                WHERE id IN (
                    SELECT id FROM job WHERE status = 'queued' AND run_at <= now()
                    ORDER BY run_at, id LIMIT :limit FOR UPDATE SKIP LOCKED
                )
                RETURNING id, kind, payload, attempts
                """
            ),
            {"limit": limit},
        ).all()
    return [Claimed(row.id, row.kind, row.payload or {}, row.attempts) for row in rows]


def run(job: Claimed) -> bool:
    """Runs one claimed job. True when it succeeded."""
    handler = HANDLERS.get(job.kind)
    try:
        if handler is None:
            raise LookupError(f"No handler for job kind {job.kind!r}.")
        with get_sessionmaker()() as db:
            handler(db, job.payload)
            db.commit()
    except Exception as exc:
        error = "".join(traceback.format_exception_only(exc)).strip()[:2000]
        _failed(job, error)
        return False
    with get_engine().begin() as connection:
        connection.execute(
            text("UPDATE job SET status = 'done', locked_at = NULL, last_error = NULL, updated_at = now() WHERE id = :id"), {"id": job.id}
        )
    return True


def _failed(job: Claimed, error: str) -> None:
    final = job.attempts >= MAX_ATTEMPTS or job.kind not in HANDLERS
    with get_engine().begin() as connection:
        if final:
            connection.execute(
                text("UPDATE job SET status = 'failed', locked_at = NULL, last_error = :error, updated_at = now() WHERE id = :id"),
                {"id": job.id, "error": error},
            )
        else:
            connection.execute(
                text(
                    "UPDATE job SET status = 'queued', locked_at = NULL, last_error = :error, run_at = :run_at, updated_at = now() "
                    "WHERE id = :id"
                ),
                {"id": job.id, "error": error, "run_at": datetime.now(UTC) + BACKOFF[job.attempts - 1]},
            )
    if final:
        logger.error("Job %s (%s) failed for good after %s attempts: %s", job.id, job.kind, job.attempts, error)
        _alert(job, error)
    else:
        logger.warning("Job %s (%s) failed (attempt %s), will retry: %s", job.id, job.kind, job.attempts, error)


def _alert(job: Claimed, error: str) -> None:
    """Tells the team a job has given up. An alert about a failed alert email is not queued again (no loop)."""
    settings = get_settings()
    if not settings.alert_emails or (job.kind == "email.send" and job.payload.get("alert")):
        return
    text_body, html = emails.layout(
        f"Background job {job.id} failed", [f"Kind: {job.kind}", f"Attempts: {job.attempts}", f"Error: {error}"]
    )
    with get_sessionmaker()() as db:
        for address in settings.alert_emails:
            jobs.enqueue(
                db,
                "email.send",
                {"to": address, "subject": f"KIET Projects: job {job.kind} failed", "text": text_body, "html": html, "alert": True},
            )
        db.commit()


def tick(now: datetime | None = None) -> int:
    """One round of the loop. Returns how many jobs ran."""
    schedule(now)
    recover()
    claimed = claim()
    for job in claimed:
        run(job)
    return len(claimed)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    stopping = False

    def stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    logger.info("Worker started (version %s).", get_settings().app_version)
    while not stopping:
        try:
            ran = tick()
        except Exception:
            # The database may be restarting: wait and try again instead of crashing the container.
            logger.exception("Worker tick failed")
            ran = 0
        if not ran:
            time.sleep(2)
    logger.info("Worker stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

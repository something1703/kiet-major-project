"""The background worker (Phase 1 step 9): queueing, retries, locking, scheduling, the nightly anchor, cleanup."""

import logging
import threading
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, func, select, text

from app.config import get_settings
from app.db import get_engine, get_sessionmaker
from app.jobs import handlers, worker
from app.models import Job, LogAnchor, RateLimit
from app.services import audit, jobs


@pytest.fixture(autouse=True)
def empty_queue():
    """Jobs are not records: each test starts with an empty queue (the activity log is never touched)."""
    with get_engine().begin() as connection:
        connection.execute(delete(Job))
    yield


@pytest.fixture
def settings():
    current = get_settings()
    saved = current.model_dump()
    yield current
    for key, value in saved.items():
        setattr(current, key, value)


def add(kind: str, payload: dict | None = None, **kwargs) -> int:
    with get_sessionmaker()() as db:
        job_id = jobs.enqueue(db, kind, payload, **kwargs)
        db.commit()
        return job_id


def job(job_id: int) -> Job:
    with get_sessionmaker()() as db:
        return db.get(Job, job_id)


def test_a_dedupe_key_queues_the_same_work_once():
    first = add("heartbeat", dedupe_key="heartbeat:test")
    second = add("heartbeat", dedupe_key="heartbeat:test")
    assert first is not None
    assert second is None


def test_an_email_job_is_sent_through_the_configured_backend(caplog):
    job_id = add("email.send", {"to": "someone@kiet.edu", "subject": "Hello", "text": "Body text"})
    with caplog.at_level(logging.INFO, logger="app.emails"):
        assert worker.run(worker.claim()[0])
    assert job(job_id).status == "done"
    assert "to=someone@kiet.edu" in caplog.text
    assert "Body text" in caplog.text


def test_a_failing_job_is_retried_with_backoff_then_fails_and_alerts(monkeypatch, settings):
    settings.alert_emails = ["developers@kiet.edu"]

    def broken(db, payload):
        raise RuntimeError("the mail server is down")

    monkeypatch.setitem(handlers.HANDLERS, "test.broken", broken)
    monkeypatch.setitem(worker.HANDLERS, "test.broken", broken)
    job_id = add("test.broken")
    for attempt in range(1, worker.MAX_ATTEMPTS + 1):
        claimed = worker.claim()
        assert [c.id for c in claimed] == [job_id], f"attempt {attempt}"
        assert worker.run(claimed[0]) is False
        stored = job(job_id)
        assert stored.attempts == attempt
        assert "the mail server is down" in stored.last_error
        if attempt < worker.MAX_ATTEMPTS:
            assert stored.status == "queued"
            wait = stored.run_at - datetime.now(UTC)
            assert worker.BACKOFF[attempt - 1] - timedelta(seconds=5) < wait <= worker.BACKOFF[attempt - 1]
            # Pretend the wait is over.
            with get_engine().begin() as connection:
                connection.execute(text("UPDATE job SET run_at = now() WHERE id = :id"), {"id": job_id})
    assert job(job_id).status == "failed"
    with get_sessionmaker()() as db:
        alert = db.scalar(select(Job).where(Job.kind == "email.send"))
    assert alert.payload["to"] == "developers@kiet.edu"
    assert "test.broken" in alert.payload["subject"]


def test_an_unknown_kind_fails_at_once():
    job_id = add("no.such.kind")
    worker.run(worker.claim()[0])
    assert job(job_id).status == "failed"


def test_jobs_due_later_wait():
    add("heartbeat", run_at=datetime.now(UTC) + timedelta(hours=1))
    assert worker.claim() == []


def test_two_workers_never_take_the_same_job():
    for n in range(60):
        add("heartbeat", dedupe_key=f"many:{n}")
    taken: list[int] = []
    lock = threading.Lock()

    def take() -> None:
        while claimed := worker.claim(limit=7):
            with lock:
                taken.extend(job.id for job in claimed)

    threads = [threading.Thread(target=take) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(taken) == 60
    assert len(set(taken)) == 60


def test_jobs_left_running_by_a_dead_worker_are_queued_again():
    job_id = add("heartbeat")
    worker.claim()
    with get_engine().begin() as connection:
        connection.execute(text("UPDATE job SET locked_at = now() - interval '20 minutes' WHERE id = :id"), {"id": job_id})
    assert worker.recover() == 1
    assert job(job_id).status == "queued"


def test_the_scheduler_queues_each_periodic_job_once():
    at = datetime(2026, 12, 4, 19, 5, tzinfo=UTC)  # 00:35 IST on 5 December: past the nightly time
    worker.schedule(at)
    worker.schedule(at + timedelta(seconds=30))
    with get_sessionmaker()() as db:
        kinds = sorted(db.scalars(select(Job.kind)))
    assert kinds == ["cleanup", "heartbeat", "kpi.snapshot", "log.anchor"]
    # The morning reminders wait for 08:00 IST.
    worker.schedule(at + timedelta(hours=8))
    with get_sessionmaker()() as db:
        assert db.scalar(select(func.count()).select_from(Job).where(Job.kind == "reminders.daily")) == 1
    with get_sessionmaker()() as db:
        anchor = db.scalar(select(Job).where(Job.kind == "log.anchor"))
    assert anchor.payload == {"date": "2026-12-05"}


def test_the_nightly_anchor_records_the_last_entry_and_is_emailed(settings, caplog):
    settings.log_anchor_email = "anchors@kiet.edu"
    with get_sessionmaker()() as db:
        last = audit.record(db, audit.SYSTEM, "test.before_anchor", "test")
        db.commit()
    day = date(2031, 1, 1) + timedelta(days=datetime.now(UTC).microsecond % 300)
    with caplog.at_level(logging.INFO, logger="app.emails"):
        add("log.anchor", {"date": day.isoformat()})
        assert worker.run(worker.claim()[0])
    with get_sessionmaker()() as db:
        anchor = db.get(LogAnchor, day)
        assert anchor.last_id == last.id
        assert anchor.last_hash == last.hash
        assert anchor.sent_to == "anchors@kiet.edu"
        assert audit.verify(db).ok
    assert "to=anchors@kiet.edu" in caplog.text
    assert last.hash in caplog.text


def test_cleanup_removes_old_rate_limit_windows_only():
    old = datetime.now(UTC) - timedelta(days=3)
    recent = datetime.now(UTC)
    with get_sessionmaker()() as db:
        db.add_all([RateLimit(key="test:old", window_start=old, count=1), RateLimit(key="test:new", window_start=recent, count=1)])
        db.commit()
    add("cleanup")
    worker.run(worker.claim()[0])
    with get_sessionmaker()() as db:
        keys = set(db.scalars(select(RateLimit.key).where(RateLimit.key.like("test:%"))))
    assert keys == {"test:new"}


def test_health_reports_the_queue_and_the_worker(client):
    add("heartbeat")
    worker.run(worker.claim()[0])
    add("no.such.kind")
    worker.run(worker.claim()[0])
    add("email.send", {"to": "a@kiet.edu", "subject": "s", "text": "t"})
    body = client.get("/api/health").json()
    assert body["jobs_due"] == 1
    assert body["jobs_failed"] == 1
    assert 0 <= body["worker_seen_seconds_ago"] < 60


def test_nightly_time_is_after_midnight_in_india():
    before = datetime(2026, 12, 5, 0, 5, tzinfo=ZoneInfo("Asia/Kolkata"))
    worker.schedule(before)
    with get_sessionmaker()() as db:
        assert db.scalar(select(func.count()).select_from(Job).where(Job.kind == "log.anchor")) == 0

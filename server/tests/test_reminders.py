"""Reminders and digests (Phase 3 step 7): only teams that have not submitted, never twice."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.jobs import reminders
from app.models import Notification
from conftest import bearer
from test_mentoring import build_team, slot_for, upload


@pytest.fixture
def team(client, make):
    return build_team(client, make)


def count(db, person, kind):
    return db.scalar(select(func.count()).select_from(Notification).where(Notification.person_id == person.id, Notification.kind == kind))


def test_due_reminders_go_to_teams_that_have_not_submitted_once(client, make, team, db):
    students = team["students"]
    slot = slot_for(make, team["run"], title="Synopsis", due_at=datetime.now(UTC) + timedelta(hours=20))
    reminders.daily(db, {"date": date.today().isoformat()})
    reminders.daily(db, {"date": date.today().isoformat()})
    db.commit()
    assert count(db, students[0], "reminder.due") == 1
    other = slot_for(make, team["run"], title="Slides", kind="presentation", due_at=datetime.now(UTC) + timedelta(hours=20))
    upload(client, students[0], other, team["team"]["id"])
    reminders.daily(db, {"date": date.today().isoformat()})
    db.commit()
    titles = list(
        db.scalars(select(Notification.title).where(Notification.person_id == students[1].id, Notification.kind == "reminder.due"))
    )
    assert titles == [f"Synopsis is due tomorrow ({team['team']['code']})"]
    # The upload is waiting for the supervisor: their daily digest says so.
    assert count(db, team["supervisor"], "digest.reviews") == 1
    assert slot


def test_monday_digest_lists_overdue_progress_sheets(client, team, db):
    monday = date.today() - timedelta(days=date.today().weekday())
    reminders.daily(db, {"date": monday.isoformat()})
    db.commit()
    body = db.scalar(
        select(Notification.body).where(Notification.person_id == team["supervisor"].id, Notification.kind == "digest.progress")
    )
    assert team["team"]["code"] in body
    client.post(f"/api/teams/{team['team']['id']}/progress", json={"review_date": str(date.today())}, headers=bearer(team["supervisor"]))

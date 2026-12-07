"""Reminders and digests (Phase 3 step 7), run by the worker every morning (IST).

- Due soon: a team that has not submitted to a slot due in 3 days, then in 1 day, is reminded (each member).
- Reviews waiting: each mentor or coordinator gets one notification a day listing proposals and submissions that wait
  for them.
- Events starting tomorrow: everyone they concern is reminded (services/events.remind).
- Mondays: each supervisor hears which of their teams have no progress entry for `progress.overdue_weeks` weeks.

Every notification has a key per day (or week), so a retried or doubled job never notifies twice.
"""

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from ..models import Phase, ProgressEntry, Proposal, Submission, SubmissionSlot, Team, TeamMember, TeamMentor
from ..services import change_requests, events, notifications
from ..services.progress import overdue_weeks

IST = ZoneInfo("Asia/Kolkata")
LIVE = ("forming", "active")


def daily(db: Session, payload: dict[str, Any]) -> None:
    today = date.fromisoformat(payload["date"]) if payload.get("date") else datetime.now(IST).date()
    now = datetime.now(UTC)
    _due_soon(db, now, today)
    _reviews_waiting(db, today)
    events.remind(db, today)
    if today.weekday() == 0:
        _progress_overdue(db, today)


def _due_soon(db: Session, now: datetime, today: date) -> None:
    slots = db.execute(
        select(SubmissionSlot, Phase.programme_run_id)
        .join(Phase, Phase.id == SubmissionSlot.phase_id)
        .where(SubmissionSlot.due_at > now, SubmissionSlot.due_at <= now + timedelta(days=3))
    ).all()
    for slot, run_id in slots:
        days = 1 if slot.due_at <= now + timedelta(days=1) else 3
        waiting = db.scalars(
            select(Team).where(
                Team.programme_run_id == run_id,
                Team.status.in_(LIVE),
                ~exists().where(Submission.slot_id == slot.id, Submission.team_id == Team.id),
            )
        )
        for team in waiting:
            members = list(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))))
            notifications.notify(
                db,
                members,
                kind="reminder.due",
                key=f"reminder.due:{slot.id}:{team.id}:{days}",
                title=f"{slot.title} is due {'tomorrow' if days == 1 else 'in 3 days'} ({team.code})",
                body=f"Due {slot.due_at.astimezone(IST):%a %-d %b, %-I:%M %p}. Upload it on your team page.",
                student_link=f"/team/?id={team.id}#submissions",
            )


def _reviews_waiting(db: Session, today: date) -> None:
    """One digest per reviewer: what waits for their decision."""
    waiting: dict[Any, list[str]] = defaultdict(list)
    proposals = db.execute(
        select(Proposal, Team)
        .join(Team, Team.id == Proposal.team_id)
        .where(Proposal.status.in_(("submitted", "supervisor_approved")), Team.status.in_(LIVE))
    ).all()
    for proposal, team in proposals:
        if proposal.status == "submitted" and team.programme == "major":
            for person_id in _supervisors(db, team):
                waiting[person_id].append(f"{team.code}: proposal version {proposal.version}")
        elif proposal.status == "submitted" and team.committee_id:
            for person_id in notifications.holders(db, "committee_member", "committee", team.committee_id):
                waiting[person_id].append(f"{team.code}: proposal version {proposal.version}")
        elif proposal.status == "supervisor_approved":
            for person_id in change_requests.step_holders(db, team, "coordinator"):
                waiting[person_id].append(f"{team.code}: proposal (department step)")
    latest = (
        select(Submission.slot_id, Submission.team_id, func.max(Submission.version).label("version"))
        .group_by(Submission.slot_id, Submission.team_id)
        .subquery()
    )
    submitted = db.execute(
        select(Submission, Team, SubmissionSlot.title)
        .join(
            latest,
            (latest.c.slot_id == Submission.slot_id) & (latest.c.team_id == Submission.team_id) & (latest.c.version == Submission.version),
        )
        .join(Team, Team.id == Submission.team_id)
        .join(SubmissionSlot, SubmissionSlot.id == Submission.slot_id)
        .where(Submission.status == "submitted", Team.status.in_(LIVE))
    ).all()
    for _, team, title in submitted:
        for person_id in _supervisors(db, team) or (
            notifications.holders(db, "committee_member", "committee", team.committee_id) if team.committee_id else []
        ):
            waiting[person_id].append(f"{team.code}: {title}")
    for person_id, items in waiting.items():
        notifications.notify(
            db,
            [person_id],
            kind="digest.reviews",
            key=f"digest.reviews:{today.isoformat()}:{person_id}",
            title=f"{len(items)} {'item waits' if len(items) == 1 else 'items wait'} for your review",
            body="\n".join(sorted(items)[:30]),
            staff_link="/staff/",
        )


def _progress_overdue(db: Session, today: date) -> None:
    limit = today - timedelta(weeks=overdue_weeks(db))
    last = select(ProgressEntry.team_id, func.max(ProgressEntry.review_date).label("last")).group_by(ProgressEntry.team_id).subquery()
    rows = db.execute(
        select(Team, last.c.last)
        .outerjoin(last, last.c.team_id == Team.id)
        .where(Team.status == "active", (last.c.last.is_(None)) | (last.c.last < limit))
    ).all()
    overdue: dict[Any, list[str]] = defaultdict(list)
    for team, last_review in rows:
        for person_id in _supervisors(db, team):
            overdue[person_id].append(f"{team.code}: last review {last_review or 'never'}")
    week = today.isocalendar()
    for person_id, items in overdue.items():
        notifications.notify(
            db,
            [person_id],
            kind="digest.progress",
            key=f"digest.progress:{week.year}-{week.week}:{person_id}",
            title=f"Progress sheets overdue for {len(items)} {'team' if len(items) == 1 else 'teams'}",
            body="\n".join(sorted(items)),
            staff_link="/staff/teams/?view=mine",
        )


def _supervisors(db: Session, team: Team) -> list:
    return list(
        db.scalars(
            select(TeamMentor.person_id).where(TeamMentor.team_id == team.id, TeamMentor.kind == "supervisor", TeamMentor.to_at.is_(None))
        )
    )

"""What waits for the reader (Phase 3 step 8: dashboards v2), for the staff home: their decisions and their overdue work,
each with a count and a link. Built from the same queues the pages use, so the numbers always match."""

from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import permissions
from ..models import ProgressEntry, Submission, Team, TeamMentor
from ..permissions import Principal
from . import bank, change_requests, marking, proposals, registration, team_requests, teams
from .progress import overdue_weeks


def for_staff(db: Session, principal: Principal) -> list[dict[str, Any]]:
    if principal.kind == "student":
        return []
    items: list[dict[str, Any]] = []

    def add(key: str, count: int, title: str, link: str) -> None:
        if count:
            items.append({"key": key, "count": count, "title": title, "link": link})

    # Marking open now (12 Dec 2026): the teams the reader still has to mark, as guide and as judge, apart.
    guiding = [t for t in marking.my_guide_teams(db, principal) if not t["submitted"] and not t["given_for_you"]]
    add("marking_guide", len(guiding), "teams to mark as guide", "/staff/judge/#guide")
    judging = [t for p in marking.my_panels(db, principal) if p["state"] == "open" for t in p["teams"] if not t["submitted"]]
    add("marking_judge", len(judging), "teams to mark as judge", "/staff/judge/")
    queue = proposals.queue(db, principal)
    add("proposals", len(queue), "proposals to review", f"/staff/team/?id={queue[0]['team_id']}#proposal" if queue else "")
    changes = change_requests.waiting_for(db, principal)
    add("changes", len(changes), "change requests to decide or apply", "/staff/change-requests/")
    _, to_review = bank.list_entries(db, principal, to_review=True, limit=1)
    add("bank", to_review, "Project Bank ideas to review", "/staff/bank/")
    add("registrations", registration.pending_count(db, principal), "student accounts to approve", "/staff/registration/?tab=accounts")
    add("team_requests", team_requests.pending_count(db, principal), "team requests to approve", "/staff/registration/?tab=teams")
    # Submissions whose latest version waits, on teams the reader mentors.
    mentored = select(TeamMentor.team_id).where(TeamMentor.person_id == principal.person_id, TeamMentor.to_at.is_(None))
    latest = (
        select(Submission.slot_id, Submission.team_id, func.max(Submission.version).label("v"))
        .group_by(Submission.slot_id, Submission.team_id)
        .subquery()
    )
    pending = (
        db.scalar(
            select(func.count())
            .select_from(Submission)
            .join(
                latest,
                (latest.c.slot_id == Submission.slot_id) & (latest.c.team_id == Submission.team_id) & (latest.c.v == Submission.version),
            )
            .where(Submission.status == "submitted", Submission.team_id.in_(mentored))
        )
        or 0
    )
    add("submissions", pending, "submissions to review", "/staff/teams/?view=mine")
    limit = date.today() - timedelta(weeks=overdue_weeks(db))
    last = select(ProgressEntry.team_id, func.max(ProgressEntry.review_date).label("last")).group_by(ProgressEntry.team_id).subquery()
    overdue = (
        db.scalar(
            select(func.count())
            .select_from(Team)
            .outerjoin(last, last.c.team_id == Team.id)
            .where(
                Team.id.in_(mentored.where(TeamMentor.kind == "supervisor")),
                Team.status == "active",
                (last.c.last.is_(None)) | (last.c.last < limit),
            )
        )
        or 0
    )
    add("progress", overdue, f"teams with no progress review for {overdue_weeks(db)} weeks", "/staff/teams/?view=mine")
    unallocated = (
        db.scalar(
            select(func.count())
            .select_from(Team)
            .where(teams.visible_to(principal), Team.bank_entry_id.is_(None), Team.status == "forming")
        )
        or 0
    )
    if permissions.has_any(principal, "teams.allocate"):
        add("allocation", unallocated, "teams without a project", "/staff/allocation/")
    return items

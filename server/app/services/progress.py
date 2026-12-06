"""Progress sheets and notes (Phase 3 steps 3-4; Major Project Policy §9; policy-rules §1.8).

The supervisor (or a Mini team's committee) adds an entry after each review; students read the sheet. An entry changed
more than 24 hours after it was written needs a reason; the log keeps the old values. A team with no entry for
`progress.overdue_weeks` weeks is overdue (reminders, KPIs).

Notes are either for staff (mentors and the department) or shared with the team, which reads them. They are pinned,
edited (logged) and deleted softly with a reason: the text stays for the record.
"""

import io
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..ids import uuid7
from ..models import Note, Person, ProgressEntry, Team, TeamMember
from ..permissions import Principal
from . import audit, notifications, teams
from . import settings as app_settings

FIELDS = ("review_date", "present", "work_reviewed", "progress", "guidance", "targets", "action_on_previous", "remarks", "next_review_date")
EDIT_WINDOW = timedelta(hours=24)


def overdue_weeks(db: Session) -> int:
    return int(app_settings.value(db, "progress.overdue_weeks") or 2)


def last_review(db: Session, team_id: uuid.UUID) -> date | None:
    return db.scalar(select(func.max(ProgressEntry.review_date)).where(ProgressEntry.team_id == team_id))


def sheet(db: Session, principal: Principal, team_id: uuid.UUID) -> dict[str, Any]:
    team = teams.get_visible(db, principal, team_id)
    teams.require(db, principal, "progress.read", team)
    entries = list(
        db.scalars(
            select(ProgressEntry)
            .where(ProgressEntry.team_id == team.id)
            .order_by(ProgressEntry.review_date.desc(), ProgressEntry.created_at.desc())
        )
    )
    names = dict(
        db.execute(
            select(Person.id, Person.name).where(Person.id.in_({e.author for e in entries} | {p for e in entries for p in e.present}))
        ).all()
    )
    last = entries[0].review_date if entries else None
    return {
        "entries": [
            {
                "id": entry.id,
                **{field: getattr(entry, field) for field in FIELDS if field != "present"},
                "present": [{"id": person_id, "name": names.get(person_id, "")} for person_id in entry.present],
                "author": names.get(entry.author),
                "created_at": entry.created_at,
                "updated_at": entry.updated_at,
            }
            for entry in entries
        ],
        "last_review": last,
        "overdue": last is None or last < date.today() - timedelta(weeks=overdue_weeks(db)),
        "overdue_weeks": overdue_weeks(db),
        "can_write": principal.kind != "student" and teams.granting(db, principal, "progress.write", team) is not None,
        # "Add review" starts from the last entry's targets (Phase 3 step 3).
        "previous_targets": entries[0].targets if entries else "",
    }


def _check(db: Session, team: Team, values: dict[str, Any]) -> None:
    members = set(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team.id)))
    if any(person_id not in members for person_id in values.get("present") or []):
        raise ApiError("Members present must be the team's students.", 422)
    if values.get("review_date") and values["review_date"] > date.today():
        raise ApiError("The review date can't be in the future.", 422)


def add(db: Session, principal: Principal, team_id: uuid.UUID, values: dict[str, Any]) -> ProgressEntry:
    team = teams.get_visible(db, principal, team_id, lock=True)
    grant = teams.require(db, principal, "progress.write", team)
    _check(db, team, values)
    entry = ProgressEntry(id=uuid7(), team_id=team.id, author=principal.person_id, **values)
    db.add(entry)
    db.flush()
    members = list(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))))
    notifications.notify(
        db,
        members,
        kind="progress.entry",
        key=f"progress.entry:{entry.id}",
        title=f"Your {values['review_date']:%-d %b} review is on your progress sheet ({team.code})",
        body=f"Targets: {values.get('targets') or 'none recorded'}",
        student_link=f"/team/?id={team.id}#progress",
        email=False,
    )
    audit.record(
        db,
        principal.audit_actor(grant),
        "progress.add",
        "progress_entry",
        entry.id,
        after={field: values.get(field) for field in FIELDS if field in values},
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return entry


def change(db: Session, principal: Principal, entry_id: uuid.UUID, values: dict[str, Any], reason: str | None) -> ProgressEntry:
    entry = db.get(ProgressEntry, entry_id, with_for_update=True)
    if entry is None:
        raise ApiError("This progress entry was not found.", 404)
    team = teams.get_visible(db, principal, entry.team_id)
    grant = teams.require(db, principal, "progress.write", team)
    if datetime.now(UTC) - entry.created_at > EDIT_WINDOW and not reason:
        raise ApiError("This entry is more than a day old. Give a reason for changing it.", 422, code="reason_required")
    _check(db, team, values)
    before = {field: getattr(entry, field) for field in values}
    after = {field: value for field, value in values.items() if before[field] != value}
    if not after:
        raise ApiError("Nothing to change.", 422)
    for field, value in after.items():
        setattr(entry, field, value)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "progress.change",
        "progress_entry",
        entry.id,
        before={k: before[k] for k in after},
        after=after,
        reason=reason,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return entry


# ---------- Notes ----------


def _note_rights(db: Session, principal: Principal, team: Team) -> dict[str, bool]:
    staff = principal.kind != "student"
    return {
        "staff": staff and teams.granting(db, principal, "notes.staff", team) is not None,
        "shared_read": teams.granting(db, principal, "notes.shared", team) is not None,
        "shared_write": staff and teams.granting(db, principal, "notes.shared", team) is not None,
    }


def notes(db: Session, principal: Principal, team_id: uuid.UUID) -> dict[str, Any]:
    team = teams.get_visible(db, principal, team_id)
    rights = _note_rights(db, principal, team)
    kinds = [kind for kind, allowed in (("staff", rights["staff"]), ("team", rights["shared_read"])) if allowed]
    rows = list(
        db.scalars(
            select(Note)
            .where(Note.team_id == team.id, Note.visibility.in_(kinds), Note.deleted_at.is_(None))
            .order_by(Note.pinned.desc(), Note.created_at.desc())
        )
    )
    names = dict(db.execute(select(Person.id, Person.name).where(Person.id.in_({n.author for n in rows}))).all())
    return {
        "notes": [
            {
                "id": n.id,
                "body": n.body,
                "visibility": n.visibility,
                "pinned": n.pinned,
                "author": names.get(n.author),
                "mine": n.author == principal.person_id,
                "created_at": n.created_at,
                "updated_at": n.updated_at,
            }
            for n in rows
        ],
        "can_write_staff": rights["staff"],
        "can_write_team": rights["shared_write"],
    }


def _note_grant(db: Session, principal: Principal, team: Team, visibility: str):
    if principal.kind == "student":
        raise ApiError("Notes are written by mentors and the department.", 403, code="forbidden")
    return teams.require(db, principal, "notes.staff" if visibility == "staff" else "notes.shared", team)


def add_note(db: Session, principal: Principal, team_id: uuid.UUID, body: str, visibility: str, pinned: bool) -> Note:
    team = teams.get_visible(db, principal, team_id)
    grant = _note_grant(db, principal, team, visibility)
    note = Note(id=uuid7(), team_id=team.id, author=principal.person_id, body=body, visibility=visibility, pinned=pinned)
    db.add(note)
    db.flush()
    if visibility == "team":
        members = list(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))))
        notifications.notify(
            db,
            members,
            kind="note",
            key=f"note:{note.id}",
            title=f"New note from {principal.name} ({team.code})",
            body=body[:300],
            student_link=f"/team/?id={team.id}#notes",
        )
    audit.record(
        db,
        principal.audit_actor(grant),
        "note.add",
        "note",
        note.id,
        after={"visibility": visibility, "pinned": pinned, "body": body},
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return note


def change_note(
    db: Session, principal: Principal, note_id: uuid.UUID, *, body: str | None, pinned: bool | None, delete_reason: str | None
) -> Note:
    note = db.get(Note, note_id, with_for_update=True)
    if note is None or note.deleted_at is not None:
        raise ApiError("This note was not found.", 404)
    team = teams.get_visible(db, principal, note.team_id)
    grant = _note_grant(db, principal, team, note.visibility)
    if body is not None and note.author != principal.person_id:
        raise ApiError("Only its author edits a note.", 403, code="forbidden")
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    action = "note.change"
    if delete_reason:
        note.deleted_at, note.deleted_reason = datetime.now(UTC), delete_reason
        action = "note.delete"
    if body is not None and body != note.body:
        before["body"], after["body"] = note.body, body
        note.body = body
    if pinned is not None and pinned != note.pinned:
        before["pinned"], after["pinned"] = note.pinned, pinned
        note.pinned = pinned
    if not after and not delete_reason:
        raise ApiError("Nothing to change.", 422)
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        action,
        "note",
        note.id,
        before=before,
        after=after,
        reason=delete_reason,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return note


def export_xlsx(db: Session, principal: Principal, team_id: uuid.UUID) -> tuple[str, bytes]:
    """The progress sheet as an Excel file with plain columns (opens in Google Sheets too, C13)."""
    team = teams.get_visible(db, principal, team_id)
    data = sheet(db, principal, team.id)
    workbook = Workbook()
    page = workbook.active
    page.title = "Progress"
    page.append([f"{team.code} · {team.title or 'No project yet'}"])
    page["A1"].font = Font(bold=True, size=13)
    headers = [
        "Review date",
        "Members present",
        "Work reviewed",
        "Progress",
        "Guidance given",
        "Targets set",
        "Action on previous targets",
        "Remarks",
        "Next review",
        "Written by",
    ]
    page.append([])
    page.append(headers)
    for cell in page[3]:
        cell.font = Font(bold=True)
    for entry in reversed(data["entries"]):
        page.append(
            [
                entry["review_date"],
                ", ".join(p["name"] for p in entry["present"]),
                entry["work_reviewed"],
                entry["progress"],
                entry["guidance"],
                entry["targets"],
                entry["action_on_previous"],
                entry["remarks"],
                entry["next_review_date"],
                entry["author"],
            ]
        )
    for letter, width in zip("ABCDEFGHIJ", (12, 28, 40, 40, 40, 40, 40, 30, 12, 20), strict=True):
        page.column_dimensions[letter].width = width
    for row in page.iter_rows(min_row=4):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    buffer = io.BytesIO()
    workbook.save(buffer)
    return f"progress-{team.code}.xlsx", buffer.getvalue()

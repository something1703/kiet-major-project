"""Phases, submission slots and submissions (Phase 3 steps 1 and 5).

A phase belongs to a programme run (Major Semesters 5-8, Mini CA1 and CA2; its rubric comes in Phase 4). The department
defines submission slots in a phase: a report, a presentation, a code link, a Moodle link... with a due date. Students
upload into a slot; every upload is a new version, marked late after the due date (refused if the slot takes no late
work, unless a mentor returned it with a later resubmission date). Mentors accept, return or reject; a rejection is seen
by every member (services/rejections). Files are checked by size and by their first bytes, not only their name, and are
only ever served through a permission check.
"""

import re
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import permissions
from ..config import get_settings
from ..db import violated_constraint
from ..errors import ApiError
from ..ids import uuid7
from ..models import Batch, File, Person, Phase, ProgrammeRun, RoleAssignment, Submission, SubmissionSlot, Team, TeamMember
from ..permissions import Principal, Target
from . import audit, files, notifications, rejections, teams

PHASE_NAMES = {
    "major_s5": "Semester 5 review",
    "major_s6": "Semester 6 review",
    "major_s7": "Semester 7 review",
    "major_s8": "Semester 8 final",
    "mini_ca1": "Mini Project CA1",
    "mini_ca2": "Mini Project CA2",
}
DEFAULT_TYPES = ("pdf", "docx", "pptx", "xlsx", "zip", "png", "jpg", "jpeg")
# A synopsis is a document: PDF or Word, never a photo of pages.
SYNOPSIS_TYPES = ("pdf", "doc", "docx")
# What the first bytes of each kind of file look like.
SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "pdf": (b"%PDF-",),
    "doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    "docx": (b"PK\x03\x04",),
    "pptx": (b"PK\x03\x04",),
    "xlsx": (b"PK\x03\x04",),
    "zip": (b"PK\x03\x04",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
}
MIME = {
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "zip": "application/zip",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}


def allowed_types(slot: SubmissionSlot) -> list[str]:
    """The slot's own list, or the default for its kind."""
    return list(slot.allowed_types or (SYNOPSIS_TYPES if slot.kind == "synopsis" else DEFAULT_TYPES))


# ---------- Phases ----------


def phases(db: Session, principal: Principal, run_id: uuid.UUID) -> list[Phase]:
    if principal.kind == "student":
        raise ApiError("You don't have access to this.", 403, code="forbidden")
    return list(db.scalars(select(Phase).where(Phase.programme_run_id == run_id).order_by(Phase.code)))


def create_phase(db: Session, principal: Principal, run_id: uuid.UUID, code: str, name: str | None) -> Phase:
    grant = permissions.require(principal, "settings.rubrics", entity=f"programme_run:{run_id}")
    run = db.get(ProgrammeRun, run_id)
    if run is None:
        raise ApiError("This programme run was not found.", 404)
    if not code.startswith(run.programme):
        raise ApiError(f"Choose a {run.programme.title()} Project phase.", 422)
    phase = Phase(id=uuid7(), programme_run_id=run.id, code=code, name=name or PHASE_NAMES[code], state="draft")
    db.add(phase)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if violated_constraint(exc) == "uq_phase_run_code":
            raise ApiError("This run already has that phase.", 409) from exc
        raise
    batch = db.get(Batch, run.batch_id)
    audit.record(
        db,
        principal.audit_actor(grant),
        "phase.create",
        "phase",
        phase.id,
        after={"code": code, "name": phase.name},
        department_id=batch.department_id,
    )
    db.commit()
    return phase


# ---------- Slots ----------


def _run_target(db: Session, phase: Phase) -> tuple[Target, ProgrammeRun, Batch]:
    run = db.get(ProgrammeRun, phase.programme_run_id)
    batch = db.get(Batch, run.batch_id)
    return Target(department_id=batch.department_id, programme=run.programme), run, batch


def slots(db: Session, principal: Principal, phase_id: uuid.UUID) -> list[SubmissionSlot]:
    if principal.kind == "student":
        raise ApiError("You don't have access to this.", 403, code="forbidden")
    return list(
        db.scalars(
            select(SubmissionSlot)
            .where(SubmissionSlot.phase_id == phase_id)
            .order_by(SubmissionSlot.due_at.nulls_last(), SubmissionSlot.title)
        )
    )


def save_slot(
    db: Session,
    principal: Principal,
    phase_id: uuid.UUID,
    values: dict[str, Any],
    slot_id: uuid.UUID | None = None,
    reason: str | None = None,
) -> SubmissionSlot:
    phase = db.get(Phase, phase_id)
    if phase is None:
        raise ApiError("This phase was not found.", 404)
    target, _, batch = _run_target(db, phase)
    grant = permissions.require(principal, "submission.slots", target, entity=str(phase.id))
    types = [t.lower().lstrip(".") for t in values.get("allowed_types") or []]
    if any(t not in SIGNATURES for t in types):
        raise ApiError(f"Allowed file types are: {', '.join(SIGNATURES)}.", 422)
    values["allowed_types"] = types
    if values.get("kind") == "synopsis":
        if any(t not in SYNOPSIS_TYPES for t in types):
            raise ApiError("A synopsis slot takes PDF or Word files only (pdf, doc, docx).", 422)
        if values.get("accepts", "file") != "file":
            raise ApiError("A synopsis slot takes a file, not a link.", 422)
    if slot_id is None:
        slot = SubmissionSlot(id=uuid7(), phase_id=phase.id, created_by=principal.person_id, **values)
        db.add(slot)
        before: dict[str, Any] = {}
        action = "slot.create"
    else:
        slot = db.get(SubmissionSlot, slot_id, with_for_update=True)
        if slot is None or slot.phase_id != phase.id:
            raise ApiError("This slot was not found.", 404)
        if not reason:
            raise ApiError("Give a reason for changing the slot: students may already be working to it.", 422, code="reason_required")
        before = {k: getattr(slot, k) for k in values}
        for k, v in values.items():
            setattr(slot, k, v)
        action = "slot.change"
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        action,
        "submission_slot",
        slot.id,
        before=before or None,
        after=values,
        reason=reason,
        department_id=batch.department_id,
    )
    db.commit()
    return slot


# ---------- Submitting ----------


def _check_file(slot: SubmissionSlot, name: str, data: bytes) -> str:
    limit = get_settings().max_upload_mb * 1024 * 1024
    if len(data) > limit:
        raise ApiError(f"The file is larger than {get_settings().max_upload_mb} MB.", 413)
    if not data:
        raise ApiError("The file is empty.", 422)
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    allowed = allowed_types(slot)
    if extension not in allowed:
        raise ApiError(f"This slot takes {', '.join(allowed)} files.", 422, code="type")
    if not data.startswith(SIGNATURES[extension]):
        raise ApiError(f"This file is not really a .{extension} file. Save it again in that format and upload it.", 422, code="type")
    return MIME[extension]


def _check_url(slot: SubmissionSlot, url: str) -> str:
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or len(url) > 2000:
        raise ApiError("Enter a full link starting with https://.", 422)
    if slot.kind == "code" and not re.match(r"^(www\.)?(github\.com|gitlab\.com|bitbucket\.org)$", parsed.netloc.lower()):
        raise ApiError("Link the code repository on GitHub, GitLab or Bitbucket.", 422)
    return url


def submit(
    db: Session,
    principal: Principal,
    slot_id: uuid.UUID,
    team_id: uuid.UUID,
    *,
    filename: str | None,
    data: bytes | None,
    url: str | None,
    note: str | None,
) -> Submission:
    slot = db.get(SubmissionSlot, slot_id)
    if slot is None:
        raise ApiError("This slot was not found.", 404)
    team = teams.get_visible(db, principal, team_id, lock=True)
    phase = db.get(Phase, slot.phase_id)
    if phase.programme_run_id != team.programme_run_id:
        raise ApiError("This slot is not for your team's programme.", 422)
    grant = teams.require(db, principal, "submission.upload", team)
    if principal.kind != "student" and not note:
        raise ApiError("Say why you are uploading for the team (it is kept in the activity log).", 422, code="reason_required")
    missing = (slot.accepts == "file" and data is None) or (slot.accepts == "url" and not url) or (data is None and not url)
    if missing:
        raise ApiError(
            {"file": "Choose a file to upload.", "url": "Enter the link.", "both": "Upload a file or enter a link."}[slot.accepts], 422
        )
    now = datetime.now(UTC)
    latest = db.scalar(
        select(Submission).where(Submission.slot_id == slot.id, Submission.team_id == team.id).order_by(Submission.version.desc())
    )
    reopened = latest is not None and latest.status == "returned" and latest.resubmit_until is not None and now <= latest.resubmit_until
    late = slot.due_at is not None and now > slot.due_at and not reopened
    if late and not slot.late_allowed:
        raise ApiError("The due date has passed and this slot takes no late work. Ask your mentor.", 409, code="closed")
    if latest is not None and latest.status == "accepted":
        raise ApiError("Your mentor has accepted this already. Ask them to return it if you need to change it.", 409)
    stored: File | None = None
    if data is not None:
        mime = _check_file(slot, filename or "upload", data)
        stored = files.store(db, principal.person_id, filename or "upload", mime, data)
    checked_url = _check_url(slot, url) if url else None
    submission = Submission(
        id=uuid7(),
        slot_id=slot.id,
        team_id=team.id,
        version=(latest.version + 1) if latest else 1,
        file_id=stored.id if stored else None,
        url=checked_url,
        note=note,
        submitted_by=principal.person_id,
        late=late,
    )
    db.add(submission)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError("Someone in your team uploaded at the same moment. Check the slot and try again.", 409) from exc
    mentors = teams._mentors_of(db, [team.id]).get(team.id, [])
    if slot.kind == "synopsis":
        _tell_synopsis(db, principal, team, slot, submission, [m["person_id"] for m in mentors])
    else:
        notifications.notify(
            db,
            [m["person_id"] for m in mentors]
            or (notifications.holders(db, "committee_member", "committee", team.committee_id) if team.committee_id else []),
            kind="submission.review",
            key=f"submission:{submission.id}",
            title=f"{team.code} uploaded {slot.title}" + (" (late)" if late else ""),
            body=f"Version {submission.version}",
            staff_link=f"/staff/team/?id={team.id}#submissions",
            email=False,
        )
    audit.record(
        db,
        principal.audit_actor(grant),
        "submission.upload",
        "submission",
        submission.id,
        after={"slot": slot.title, "version": submission.version, "file": filename, "url": checked_url, "late": late},
        reason=note if principal.kind != "student" else None,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return submission


def _coordinators(db: Session, team: Team) -> list[uuid.UUID]:
    """The team's department's project coordinators and department admins (for its programme, or for every programme)."""
    return list(
        db.scalars(
            select(RoleAssignment.person_id).where(
                RoleAssignment.role.in_(("project_coordinator", "dept_admin")),
                RoleAssignment.scope_type == "department",
                RoleAssignment.scope_id == str(team.department_id),
                RoleAssignment.revoked_at.is_(None),
                (RoleAssignment.programme.is_(None)) | (RoleAssignment.programme == team.programme),
            )
        )
    )


def _tell_synopsis(
    db: Session, principal: Principal, team: Team, slot: SubmissionSlot, submission: Submission, mentors: list[uuid.UUID]
) -> None:
    """A synopsis upload is emailed to the supervisor and the coordinators ("uploaded", or "changed" from the second
    version), and the rest of the team is told it is in."""
    verb = "uploaded" if submission.version == 1 else "changed"
    late = " (late)" if submission.late else ""
    number = team.code.rsplit("-", 1)[-1]
    name = f"Group {int(number)}" if number.isdigit() else team.code
    notifications.notify(
        db,
        set(mentors) | set(_coordinators(db, team)),
        kind="submission.synopsis",
        key=f"submission:{submission.id}",
        title=f"{name} {verb} its synopsis{late}",
        body=f"{team.code}: {team.title or 'no title yet'}.\n{slot.title}, version {submission.version}, by {principal.name}."
        + ("\nPlease review it in the portal: accept it, or return it with a remark." if mentors else ""),
        staff_link=f"/staff/team/?id={team.id}#submissions",
        skip=principal.person_id,
    )
    notifications.notify(
        db,
        db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))),
        kind="submission.synopsis",
        key=f"submission:{submission.id}:team",
        title=f"Your team's synopsis was {verb}",
        body=f"{principal.name} {verb} it (version {submission.version}). Your guide has been told.",
        student_link=f"/team/?id={team.id}#submissions",
        skip=principal.person_id,
    )


def review(
    db: Session, principal: Principal, submission_id: uuid.UUID, decision: str, remark: str | None, resubmit_until: datetime | None
) -> Submission:
    submission = db.get(Submission, submission_id, with_for_update=True)
    if submission is None:
        raise ApiError("This submission was not found.", 404)
    team = teams.get_visible(db, principal, submission.team_id)
    grant = teams.require(db, principal, "submission.review", team)
    if principal.kind == "student":
        raise ApiError("Mentors review submissions.", 403, code="forbidden")
    latest = db.scalar(select(func.max(Submission.version)).where(Submission.slot_id == submission.slot_id, Submission.team_id == team.id))
    if submission.version != latest or submission.status != "submitted":
        raise ApiError("Only the latest version, not yet reviewed, can be reviewed.", 409)
    remark = (remark or "").strip() or None
    if decision in ("return", "reject") and (remark is None or len(remark) < 10):
        raise ApiError("Write a remark of at least 10 characters. Every member reads it.", 422)
    slot = db.get(SubmissionSlot, submission.slot_id)
    status = {"accept": "accepted", "return": "returned", "reject": "rejected"}[decision]
    submission.status, submission.review_remark, submission.reviewed_by, submission.reviewed_at = (
        status,
        remark,
        principal.person_id,
        datetime.now(UTC),
    )
    if decision == "return":
        submission.resubmit_until = resubmit_until
    members = list(db.scalars(select(TeamMember.person_id).where(TeamMember.team_id == team.id, TeamMember.left_at.is_(None))))
    if decision == "reject":
        rejections.record(
            db,
            principal,
            team,
            target_kind="submission",
            target_id=submission.id,
            label=f"{slot.title} (version {submission.version})",
            remark=remark or "",
        )
    else:
        notifications.notify(
            db,
            members,
            kind=f"submission.{status}",
            key=f"submission.{status}:{submission.id}",
            title=f"{slot.title} was {'accepted' if decision == 'accept' else 'returned to you'} ({team.code})",
            body=remark or "",
            student_link=f"/team/?id={team.id}#submissions",
        )
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        f"submission.{decision}",
        "submission",
        submission.id,
        before={"status": "submitted"},
        after={"status": status, "slot": slot.title, "version": submission.version, "resubmit_until": resubmit_until},
        reason=remark,
        team_id=team.id,
        department_id=team.department_id,
    )
    db.commit()
    return submission


# ---------- Reading ----------


def for_team(db: Session, principal: Principal, team_id: uuid.UUID) -> dict[str, Any]:
    team = teams.get_visible(db, principal, team_id)
    team_phases = list(db.scalars(select(Phase).where(Phase.programme_run_id == team.programme_run_id).order_by(Phase.code)))
    all_slots = list(
        db.scalars(
            select(SubmissionSlot)
            .where(SubmissionSlot.phase_id.in_([p.id for p in team_phases]))
            .order_by(SubmissionSlot.due_at.nulls_last())
        )
    )
    uploads = list(db.scalars(select(Submission).where(Submission.team_id == team.id).order_by(Submission.version.desc())))
    file_rows = {f.id: f for f in db.scalars(select(File).where(File.id.in_({u.file_id for u in uploads if u.file_id})))}
    names = dict(
        db.execute(
            select(Person.id, Person.name).where(
                Person.id.in_({u.submitted_by for u in uploads} | {u.reviewed_by for u in uploads if u.reviewed_by})
            )
        ).all()
    )
    now = datetime.now(UTC)
    can_upload = teams.granting(db, principal, "submission.upload", team) is not None
    can_review = principal.kind != "student" and teams.granting(db, principal, "submission.review", team) is not None
    out = []
    for phase in team_phases:
        phase_slots = []
        for slot in (s for s in all_slots if s.phase_id == phase.id):
            versions = [u for u in uploads if u.slot_id == slot.id]
            phase_slots.append(
                {
                    "id": slot.id,
                    "kind": slot.kind,
                    "title": slot.title,
                    "instructions": slot.instructions,
                    "required": slot.required,
                    "accepts": slot.accepts,
                    "allowed_types": allowed_types(slot),
                    "due_at": slot.due_at,
                    "late_allowed": slot.late_allowed,
                    "overdue": slot.due_at is not None and now > slot.due_at and not versions,
                    "versions": [
                        {
                            "id": u.id,
                            "version": u.version,
                            "file_id": u.file_id,
                            "file_name": file_rows[u.file_id].name if u.file_id in file_rows else None,
                            "file_size": file_rows[u.file_id].size_bytes if u.file_id in file_rows else None,
                            "url": u.url,
                            "note": u.note,
                            "submitted_by": names.get(u.submitted_by),
                            "submitted_at": u.submitted_at,
                            "late": u.late,
                            "status": u.status,
                            "review_remark": u.review_remark,
                            "reviewed_by": names.get(u.reviewed_by) if u.reviewed_by else None,
                            "reviewed_at": u.reviewed_at,
                            "resubmit_until": u.resubmit_until,
                        }
                        for u in versions
                    ],
                }
            )
        out.append({"id": phase.id, "code": phase.code, "name": phase.name, "state": phase.state, "slots": phase_slots})
    return {"phases": out, "can_upload": can_upload, "can_review": can_review}


def download(db: Session, principal: Principal, file_id: uuid.UUID) -> File:
    """A submitted file, for whoever may see its team (another team's file answers "not found")."""
    stored = db.get(File, file_id)
    team_id = db.scalar(select(Submission.team_id).where(Submission.file_id == file_id).limit(1))
    if stored is None or team_id is None:
        raise ApiError("This file was not found.", 404)
    team: Team = teams.get_visible(db, principal, team_id)
    if principal.kind != "student" and teams.granting(db, principal, "teams.view", team) is None:
        raise ApiError("This file was not found.", 404)
    return stored

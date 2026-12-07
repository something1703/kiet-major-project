"""Registration (docs/plan/07-registration-and-messages.md).

Windows: a department opens account and team registration per programme run, from a date to a date. Without an open
window, students cannot register themselves; the Excel import works as before.

Accounts: a KIET student whose Google sign-in is refused as "not on the list" may ask for an account. Google proves the
email (KIET Workspace only, as for signing in); a short registration token, not a session, carries it to the form. Staff
in the student's department or section approve or reject; approving creates the person, who then signs in as usual and
accepts the consent text. Nobody is created at sign-in, and a refused request creates nobody.

Tracking: per programme run, who has an account, a team, a team request or nothing, with an Excel export.
"""

import io
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import permissions
from ..auth import SESSION_ISSUER, GoogleIdentity
from ..config import Settings, get_settings
from ..emails import Email
from ..errors import ApiError
from ..ids import uuid7
from ..imports import sheet
from ..models import (
    Batch,
    Department,
    Person,
    ProgrammeRun,
    RegistrationWindow,
    Section,
    StudentRegistration,
    Team,
    TeamMember,
    TeamRequest,
    TeamRequestMember,
)
from ..permissions import Principal, Target
from . import audit, jobs

TOKEN_AUDIENCE = "register"
TOKEN_SECONDS = 2 * 3600
LIVE_TEAMS = ("forming", "active")
LIVE_REQUESTS = ("open", "submitted")


def now() -> datetime:
    return datetime.now(UTC)


# ---------- Windows ----------


def _run(db: Session, run_id: uuid.UUID) -> tuple[ProgrammeRun, Batch]:
    run = db.get(ProgrammeRun, run_id)
    if run is None:
        raise ApiError("This programme run was not found.", 404)
    return run, db.get(Batch, run.batch_id)


def window_open(db: Session, run_id: uuid.UUID, kind: str, at: datetime | None = None) -> RegistrationWindow | None:
    at = at or now()
    return db.scalar(
        select(RegistrationWindow).where(
            RegistrationWindow.programme_run_id == run_id,
            RegistrationWindow.kind == kind,
            RegistrationWindow.opens_at <= at,
            RegistrationWindow.closes_at > at,
        )
    )


def _window_out(window: RegistrationWindow | None) -> dict[str, Any] | None:
    if window is None:
        return None
    at = now()
    state = "upcoming" if window.opens_at > at else "open" if window.closes_at > at else "closed"
    return {"opens_at": window.opens_at, "closes_at": window.closes_at, "note": window.note, "state": state}


def windows(db: Session, principal: Principal, department_id: int | None = None) -> list[dict[str, Any]]:
    """Programme runs in the reader's scope, each with its account and team windows."""
    permissions.require_any(principal, "registration.track")
    scope = permissions.scope_filter(principal, "registration.track", department=Batch.department_id, programme=ProgrammeRun.programme)
    query = (
        select(ProgrammeRun, Batch, Department)
        .join(Batch, Batch.id == ProgrammeRun.batch_id)
        .join(Department, Department.id == Batch.department_id)
        .where(scope, ProgrammeRun.status != "closed")
        .order_by(Department.code, Batch.admission_year.desc(), ProgrammeRun.programme)
    )
    if department_id is not None:
        query = query.where(Batch.department_id == department_id)
    rows = db.execute(query).all()
    found = {
        (w.programme_run_id, w.kind): w
        for w in db.scalars(select(RegistrationWindow).where(RegistrationWindow.programme_run_id.in_([r.id for r, _, _ in rows])))
    }
    return [
        {
            "run_id": run.id,
            "run": run.name,
            "programme": run.programme,
            "batch_id": batch.id,
            "batch": batch.name,
            "department_id": department.id,
            "department": department.code,
            "team_min": run.team_min,
            "team_max": run.team_max,
            "account": _window_out(found.get((run.id, "account"))),
            "team": _window_out(found.get((run.id, "team"))),
            "can_edit": permissions.can(principal, "registration.windows", Target(department_id=department.id, programme=run.programme)),
        }
        for run, batch, department in rows
    ]


def set_window(
    db: Session, principal: Principal, run_id: uuid.UUID, kind: str, opens_at: datetime, closes_at: datetime, note: str
) -> RegistrationWindow:
    run, batch = _run(db, run_id)
    grant = permissions.require(
        principal, "registration.windows", Target(department_id=batch.department_id, programme=run.programme), entity="registration_window"
    )
    if run.status == "closed":
        raise ApiError(f"{run.name} is closed.", 409)
    if closes_at <= opens_at:
        raise ApiError("The window must close after it opens.", 422)
    window = db.scalar(
        select(RegistrationWindow).where(RegistrationWindow.programme_run_id == run.id, RegistrationWindow.kind == kind).with_for_update()
    )
    before = _window_out(window)
    if window is None:
        window = RegistrationWindow(id=uuid7(), programme_run_id=run.id, kind=kind, created_by=principal.person_id)
        db.add(window)
    window.opens_at, window.closes_at, window.note = opens_at, closes_at, note.strip()
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "registration.window",
        "programme_run",
        run.id,
        before={"kind": kind} | (before or {}),
        after={"kind": kind, "run": run.name} | (_window_out(window) or {}),
        department_id=batch.department_id,
    )
    db.commit()
    return window


def close_window(db: Session, principal: Principal, run_id: uuid.UUID, kind: str) -> None:
    """Closes an open or upcoming window now (it stays on record)."""
    run, batch = _run(db, run_id)
    grant = permissions.require(
        principal, "registration.windows", Target(department_id=batch.department_id, programme=run.programme), entity="registration_window"
    )
    window = db.scalar(
        select(RegistrationWindow).where(RegistrationWindow.programme_run_id == run.id, RegistrationWindow.kind == kind).with_for_update()
    )
    at = now()
    if window is None or window.closes_at <= at:
        raise ApiError("This registration is not open.", 409)
    before = _window_out(window)
    if window.opens_at >= at:
        # Not open yet: it becomes a window that has already ended (the row keeps closes_at after opens_at).
        window.opens_at = at - timedelta(seconds=1)
    window.closes_at = at
    db.flush()
    audit.record(
        db,
        principal.audit_actor(grant),
        "registration.window_close",
        "programme_run",
        run.id,
        before={"kind": kind} | (before or {}),
        after={"kind": kind, "closes_at": window.closes_at},
        department_id=batch.department_id,
    )
    db.commit()


# ---------- The registration token ----------


def issue_token(identity: GoogleIdentity, settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    issued = int(time.time())
    claims = {
        "iss": SESSION_ISSUER,
        "aud": TOKEN_AUDIENCE,
        "sub": identity.email,
        "name": identity.name,
        "iat": issued,
        "exp": issued + TOKEN_SECONDS,
    }
    return {
        "token": jwt.encode(claims, settings.session_secret, algorithm="HS256"),
        "expires_at": datetime.fromtimestamp(issued + TOKEN_SECONDS, UTC).isoformat(),
    }


def read_token(token: str, settings: Settings | None = None) -> GoogleIdentity:
    settings = settings or get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.session_secret,
            algorithms=["HS256"],
            audience=TOKEN_AUDIENCE,
            issuer=SESSION_ISSUER,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            leeway=30,
        )
    except jwt.PyJWTError as exc:
        raise ApiError(
            "Your registration link has expired. Sign in with Google again to continue.", 401, code="registration_expired"
        ) from exc
    return GoogleIdentity(email=str(claims["sub"]), name=str(claims.get("name") or ""), sub="")


def start(db: Session, identity: GoogleIdentity) -> dict[str, Any]:
    """After Google: a token for the form, unless the student already has an account."""
    person = db.scalar(select(Person).where(Person.email == identity.email))
    if person is not None:
        if person.active:
            raise ApiError("You already have an account. Sign in with Google.", 409, code="already_registered")
        raise ApiError("Your account is not active. Please contact your project coordinator.", 403, code="inactive")
    return issue_token(identity) | status(db, identity)


# ---------- The student's side ----------


def _registration_out(db: Session, row: StudentRegistration) -> dict[str, Any]:
    department = db.get(Department, row.department_id)
    batch = db.get(Batch, row.batch_id)
    section = db.get(Section, row.section_id) if row.section_id else None
    return {
        "id": row.id,
        "email": row.email,
        "google_name": row.google_name,
        "name": row.name,
        "roll_no": row.roll_no,
        "phone": row.phone,
        "department_id": row.department_id,
        "department": department.code if department else None,
        "batch_id": row.batch_id,
        "batch": batch.name if batch else None,
        "section_id": row.section_id,
        "section": section.name if section else None,
        "status": row.status,
        "submitted_at": row.submitted_at,
        "decided_at": row.decided_at,
        "decision_reason": row.decision_reason,
    }


def open_batches(db: Session) -> list[dict[str, Any]]:
    """Departments, batches and sections whose account registration is open now."""
    at = now()
    rows = db.execute(
        select(Batch, Department, RegistrationWindow.closes_at)
        .join(ProgrammeRun, ProgrammeRun.batch_id == Batch.id)
        .join(RegistrationWindow, RegistrationWindow.programme_run_id == ProgrammeRun.id)
        .join(Department, Department.id == Batch.department_id)
        .where(
            RegistrationWindow.kind == "account",
            RegistrationWindow.opens_at <= at,
            RegistrationWindow.closes_at > at,
            Department.active,
        )
        .order_by(Department.code, Batch.admission_year.desc())
    ).all()
    seen: dict[uuid.UUID, dict[str, Any]] = {}
    for batch, department, closes in rows:
        entry = seen.setdefault(
            batch.id,
            {"batch_id": batch.id, "batch": batch.name, "department_id": department.id, "department": department.code, "closes_at": closes},
        )
        entry["closes_at"] = max(entry["closes_at"], closes)
    sections = db.execute(select(Section.id, Section.name, Section.batch_id).where(Section.batch_id.in_(seen)).order_by(Section.name)).all()
    for entry in seen.values():
        entry["sections"] = [{"id": sid, "name": name} for sid, name, batch_id in sections if batch_id == entry["batch_id"]]
    return list(seen.values())


def status(db: Session, identity: GoogleIdentity) -> dict[str, Any]:
    row = db.scalar(select(StudentRegistration).where(StudentRegistration.email == identity.email))
    return {
        "email": identity.email,
        "google_name": identity.name,
        "registration": _registration_out(db, row) if row else None,
        "open": open_batches(db),
    }


def submit(db: Session, identity: GoogleIdentity, data: dict[str, Any]) -> dict[str, Any]:
    """Sends (or corrects) the student's account request."""
    if db.scalar(select(Person.id).where(Person.email == identity.email)) is not None:
        raise ApiError("You already have an account. Sign in with Google.", 409, code="already_registered")
    row = db.scalar(select(StudentRegistration).where(StudentRegistration.email == identity.email).with_for_update())
    if row is not None and row.status == "approved":
        raise ApiError("Your account is already approved. Sign in with Google.", 409, code="already_registered")
    batch = db.get(Batch, data["batch_id"])
    if batch is None or batch.department_id != data["department_id"]:
        raise ApiError("Choose your batch from your department's list.", 422)
    if not any(entry["batch_id"] == batch.id for entry in open_batches(db)):
        raise ApiError(
            f"Registration for {batch.name} is not open. Your department announces when it opens.", 409, code="registration_closed"
        )
    section_id = data.get("section_id")
    if section_id is not None:
        section = db.get(Section, section_id)
        if section is None or section.batch_id != batch.id:
            raise ApiError("Choose your section from your batch's list.", 422)
    try:
        roll_no = sheet.identifier(data["roll_no"], "roll number")
        phone = sheet.phone(data.get("phone"))
    except sheet.CellError as exc:
        raise ApiError(str(exc), 422) from exc
    name = " ".join(str(data["name"]).split())
    if len(name) < 3:
        raise ApiError("Write your full name as in the University's records.", 422)
    if db.scalar(select(Person.id).where(func.upper(Person.roll_no) == roll_no)) is not None:
        raise ApiError(
            f"Roll number {roll_no} already belongs to an account. If it is yours, ask your class coordinator to correct your email.",
            409,
            code="roll_taken",
        )
    other = db.scalar(
        select(StudentRegistration.id).where(
            StudentRegistration.roll_no == roll_no,
            StudentRegistration.status != "rejected",
            StudentRegistration.email != identity.email,
        )
    )
    if other is not None:
        raise ApiError(f"Someone else has already asked for roll number {roll_no}. Ask your class coordinator.", 409, code="roll_taken")
    values = {
        "name": name,
        "roll_no": roll_no,
        "phone": phone,
        "department_id": batch.department_id,
        "batch_id": batch.id,
        "section_id": section_id,
    }
    before = _registration_out(db, row) if row else None
    if row is None:
        row = StudentRegistration(id=uuid7(), email=identity.email, google_name=identity.name, **values)
        db.add(row)
    else:
        for field, value in values.items():
            setattr(row, field, value)
        row.status, row.submitted_at, row.decided_by, row.decided_at, row.decision_reason = "pending", now(), None, None, None
    db.flush()
    audit.record(
        db,
        audit.Actor(person_id=None, label=f"google:{identity.email}", role="registrant"),
        "registration.submit",
        "student_registration",
        row.id,
        before=before,
        after=_registration_out(db, row),
        department_id=batch.department_id,
    )
    db.commit()
    return status(db, identity)


# ---------- Staff: deciding ----------


def _target(row: StudentRegistration) -> Target:
    return Target(department_id=row.department_id, section_id=str(row.section_id) if row.section_id else None)


def queue(
    db: Session, principal: Principal, status_filter: str = "pending", department_id: int | None = None, batch_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    permissions.require_any(principal, "registration.decide")
    scope = permissions.scope_filter(
        principal, "registration.decide", department=StudentRegistration.department_id, section=StudentRegistration.section_id
    )
    query = select(StudentRegistration).where(scope).order_by(StudentRegistration.submitted_at)
    if status_filter != "all":
        query = query.where(StudentRegistration.status == status_filter)
    if department_id is not None:
        query = query.where(StudentRegistration.department_id == department_id)
    if batch_id is not None:
        query = query.where(StudentRegistration.batch_id == batch_id)
    return [_registration_out(db, row) for row in db.scalars(query.limit(1000))]


def pending_count(db: Session, principal: Principal) -> int:
    if not permissions.has_any(principal, "registration.decide"):
        return 0
    scope = permissions.scope_filter(
        principal, "registration.decide", department=StudentRegistration.department_id, section=StudentRegistration.section_id
    )
    return db.scalar(select(func.count()).select_from(StudentRegistration).where(scope, StudentRegistration.status == "pending")) or 0


def decide(db: Session, principal: Principal, ids: list[uuid.UUID], approve: bool, reason: str | None) -> dict[str, Any]:
    """Approves or rejects pending requests, each checked on its own; one transaction for all."""
    if not ids:
        raise ApiError("Choose at least one request.", 422)
    if not approve and not (reason and len(reason.strip()) >= 10):
        raise ApiError("Say why, so the student can correct it (at least 10 characters).", 422, code="reason_required")
    rows = list(db.scalars(select(StudentRegistration).where(StudentRegistration.id.in_(ids)).with_for_update()))
    if len(rows) != len(set(ids)):
        raise ApiError("Some of these requests were not found.", 404)
    settings = get_settings()
    done = []
    for row in rows:
        grant = permissions.require(principal, "registration.decide", _target(row), entity="student_registration")
        if row.status != "pending":
            raise ApiError(f"{row.name}'s request was already decided.", 409, code="already_decided")
        if approve:
            clash = db.scalar(select(Person.name).where(or_(Person.email == row.email, func.upper(Person.roll_no) == row.roll_no)))
            if clash is not None:
                raise ApiError(f"{row.name}: the email or roll number already belongs to {clash}.", 409, code="roll_taken")
            person = Person(
                id=uuid7(),
                kind="student",
                email=row.email,
                name=row.name,
                phone=row.phone,
                department_id=row.department_id,
                roll_no=row.roll_no,
                batch_id=row.batch_id,
                section_id=row.section_id,
                active=True,
            )
            db.add(person)
            db.flush()
            row.person_id = person.id
            subject, text = (
                "Your KIET Projects account is ready",
                f"Hello {row.name},\n\nYour account is approved. Sign in with your KIET Google account at "
                f"{settings.public_url.rstrip('/')}/sign-in/ to see your team, schedule and results.\n\nKIET Projects",
            )
        else:
            subject, text = (
                "Your KIET Projects registration needs a correction",
                f"Hello {row.name},\n\nYour registration was not approved:\n\n{reason}\n\nSign in with your KIET Google account at "
                f"{settings.public_url.rstrip('/')}/sign-in/ to correct it and send it again.\n\nKIET Projects",
            )
        row.status = "approved" if approve else "rejected"
        row.decided_by, row.decided_at, row.decision_reason = principal.person_id, now(), None if approve else reason.strip()
        db.flush()
        jobs.enqueue_email(
            db, Email(to=row.email, subject=subject, text=text), dedupe_key=f"registration:{row.id}:{row.status}:{row.decided_at}"
        )
        audit.record(
            db,
            principal.audit_actor(grant),
            "registration.approve" if approve else "registration.reject",
            "student_registration",
            row.id,
            after={"email": row.email, "name": row.name, "roll_no": row.roll_no, "person_id": row.person_id},
            reason=None if approve else reason.strip(),
            department_id=row.department_id,
        )
        done.append(row.id)
    db.commit()
    return {"decided": len(done)}


# ---------- Tracking ----------


def tracking(db: Session, principal: Principal, run_id: uuid.UUID) -> dict[str, Any]:
    """A run's students: in a team, in a team request, or neither; and account requests still waiting."""
    run, batch = _run(db, run_id)
    department = db.get(Department, batch.department_id)
    permissions.require(principal, "registration.track", Target(department_id=batch.department_id, programme=run.programme), entity="run")
    scope = permissions.scope_filter(
        principal, "registration.track", department=Person.department_id, section=Person.section_id, programme=None
    )
    students = db.execute(
        select(Person, Section.name)
        .outerjoin(Section, Section.id == Person.section_id)
        .where(Person.batch_id == batch.id, Person.kind == "student", Person.active, scope)
        .order_by(Section.name, Person.roll_no)
    ).all()
    ids = [p.id for p, _ in students]
    teams = dict(
        db.execute(
            select(TeamMember.person_id, Team.code)
            .join(Team, Team.id == TeamMember.team_id)
            .where(
                TeamMember.person_id.in_(ids),
                TeamMember.programme == run.programme,
                TeamMember.left_at.is_(None),
                Team.status.in_(LIVE_TEAMS),
            )
        ).all()
    )
    requests: dict[uuid.UUID, str] = {}
    for person_id, member_status, request_status in db.execute(
        select(TeamRequestMember.person_id, TeamRequestMember.status, TeamRequest.status)
        .join(TeamRequest, TeamRequest.id == TeamRequestMember.request_id)
        .where(TeamRequestMember.person_id.in_(ids), TeamRequest.programme_run_id == run.id, TeamRequest.status.in_(LIVE_REQUESTS))
    ):
        if member_status == "declined":
            continue
        label = (
            "waiting for approval" if request_status == "submitted" else "invited" if member_status == "invited" else "forming a request"
        )
        if requests.get(person_id) != "waiting for approval":
            requests[person_id] = label
    rows = []
    for person, section in students:
        state = "team" if person.id in teams else "request" if person.id in requests else "none"
        rows.append(
            {
                "id": person.id,
                "name": person.name,
                "roll_no": person.roll_no,
                "section": section,
                "state": state,
                "team": teams.get(person.id),
                "request": requests.get(person.id),
                "consented": person.consent_at is not None,
            }
        )
    pending = (
        db.scalar(
            select(func.count())
            .select_from(StudentRegistration)
            .where(StudentRegistration.batch_id == batch.id, StudentRegistration.status == "pending")
        )
        or 0
    )
    windows_now = {
        kind: _window_out(
            db.scalar(select(RegistrationWindow).where(RegistrationWindow.programme_run_id == run.id, RegistrationWindow.kind == kind))
        )
        for kind in ("account", "team")
    }
    return {
        "run": {"id": run.id, "name": run.name, "programme": run.programme, "batch": batch.name, "department": department.code},
        "windows": windows_now,
        "counts": {
            "students": len(rows),
            "signed_in": sum(1 for r in rows if r["consented"]),
            "in_team": sum(1 for r in rows if r["state"] == "team"),
            "in_request": sum(1 for r in rows if r["state"] == "request"),
            "no_team": sum(1 for r in rows if r["state"] == "none"),
            "pending_accounts": pending,
            "requests_waiting": db.scalar(
                select(func.count())
                .select_from(TeamRequest)
                .where(TeamRequest.programme_run_id == run.id, TeamRequest.status == "submitted")
            )
            or 0,
        },
        "students": rows,
    }


def tracking_xlsx(db: Session, principal: Principal, run_id: uuid.UUID) -> tuple[str, bytes]:
    data = tracking(db, principal, run_id)
    workbook = Workbook()
    page = workbook.active
    page.title = "Students"
    page.append([f"{data['run']['name']} · {data['run']['batch']}"])
    page["A1"].font = Font(bold=True, size=13)
    page.append([])
    page.append(["Roll number", "Name", "Section", "Team", "Team request", "Signed in"])
    for cell in page[3]:
        cell.font = Font(bold=True)
    for row in data["students"]:
        page.append(
            [
                row["roll_no"],
                row["name"],
                row["section"] or "",
                row["team"] or "",
                row["request"] or "",
                "yes" if row["consented"] else "no",
            ]
        )
    for column, width in zip("ABCDEF", (18, 32, 10, 16, 22, 10), strict=True):
        page.column_dimensions[column].width = width
    out = io.BytesIO()
    workbook.save(out)
    safe = "".join(ch if ch.isalnum() else "-" for ch in f"{data['run']['batch']}-{data['run']['programme']}").strip("-")
    return f"registration-{safe}.xlsx", out.getvalue()

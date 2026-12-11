"""Registration (docs/plan/07): students' account requests, registration windows, tracking, team requests and messages."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import Field
from sqlalchemy.orm import Session

from .. import auth, request_context
from ..auth import CurrentPrincipal
from ..config import Settings, get_settings
from ..db import get_db
from ..downloads import attachment
from ..errors import ApiError
from ..schemas import Input
from ..schemas.people import GoogleSignInInput
from ..services import broadcasts, limits, registration, team_requests
from .auth import SIGN_IN_ATTEMPTS, SIGN_IN_WINDOW

router = APIRouter(prefix="/api", tags=["registration"])
DB = Annotated[Session, Depends(get_db)]
Json = dict[str, Any]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ---------- A student without an account ----------


def registrant(authorization: Annotated[str | None, Header()] = None) -> auth.GoogleIdentity:
    """The KIET student behind a registration token (not a session: they have no account yet)."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError("Sign in with Google to register.", 401, code="registration_expired")
    return registration.read_token(authorization[7:].strip())


Registrant = Annotated[auth.GoogleIdentity, Depends(registrant)]


class RegistrationInput(Input):
    name: str = Field(min_length=3, max_length=120)
    roll_no: str = Field(min_length=3, max_length=32)
    phone: str | None = Field(default=None, max_length=20)
    department_id: int
    batch_id: uuid.UUID
    section_id: uuid.UUID | None = None


@router.post("/registration/start")
def start(data: GoogleSignInInput, request: Request, db: DB, settings: Annotated[Settings, Depends(get_settings)]) -> Json:
    """After a "not on the list" sign-in: Google proves the KIET email again, and the student gets a registration token."""
    limits.hit(
        f"sign-in:{request_context.ip_of(request)}",
        SIGN_IN_ATTEMPTS,
        SIGN_IN_WINDOW,
        "Too many sign-in attempts from this network. Please wait a few minutes and try again.",
    )
    try:
        identity = auth.verify_google_credential(data.credential, settings)
    except auth.RefusedSignIn as refusal:
        auth.log_refused_sign_in(refusal)
        raise refusal.error from None
    return registration.start(db, identity)


@router.get("/registration/me")
def my_registration(identity: Registrant, db: DB) -> Json:
    return registration.status(db, identity)


@router.put("/registration/me")
def submit_registration(data: RegistrationInput, identity: Registrant, db: DB) -> Json:
    return registration.submit(db, identity, data.model_dump())


# ---------- Staff: account requests ----------


class DecideInput(Input):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=2000)


@router.get("/registrations")
def registrations(
    principal: CurrentPrincipal, db: DB, status: str = "pending", department: int | None = None, batch: uuid.UUID | None = None
) -> list[Json]:
    return registration.queue(db, principal, status, department, batch)


@router.post("/registrations/decide")
def decide(data: DecideInput, principal: CurrentPrincipal, db: DB) -> Json:
    return registration.decide(db, principal, data.ids, data.decision == "approve", data.reason)


# ---------- Staff: windows and tracking ----------


class WindowInput(Input):
    opens_at: datetime
    closes_at: datetime
    note: str = Field(default="", max_length=500)


@router.get("/registration/windows")
def windows(principal: CurrentPrincipal, db: DB, department: int | None = None) -> list[Json]:
    return registration.windows(db, principal, department)


@router.put("/registration/windows/{run_id}/{kind}")
def set_window(run_id: uuid.UUID, kind: Literal["account", "team"], data: WindowInput, principal: CurrentPrincipal, db: DB) -> Json:
    registration.set_window(db, principal, run_id, kind, data.opens_at, data.closes_at, data.note)
    return {"ok": True}


@router.post("/registration/windows/{run_id}/{kind}/close")
def close_window(run_id: uuid.UUID, kind: Literal["account", "team"], principal: CurrentPrincipal, db: DB) -> Json:
    registration.close_window(db, principal, run_id, kind)
    return {"ok": True}


@router.get("/registration/tracking/{run_id}")
def tracking(run_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    return registration.tracking(db, principal, run_id)


@router.get("/registration/tracking/{run_id}/students.xlsx")
def tracking_xlsx(run_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Response:
    name, content = registration.tracking_xlsx(db, principal, run_id)
    return Response(content=content, media_type=XLSX, headers=attachment(name))


# ---------- Team requests ----------


class TeamRequestInput(Input):
    run_id: uuid.UUID
    members: list[str] = Field(default_factory=list, max_length=10)
    title: str = Field(default="", max_length=200)
    size_exception_reason: str | None = Field(default=None, max_length=1000)


class TeamRequestChangeInput(Input):
    members: list[str] = Field(default_factory=list, max_length=10)
    title: str = Field(default="", max_length=200)
    size_exception_reason: str | None = Field(default=None, max_length=1000)


class RespondInput(Input):
    accept: bool


class ApproveInput(Input):
    committee_id: uuid.UUID | None = None


class RejectInput(Input):
    reason: str = Field(min_length=10, max_length=2000)


@router.get("/team-requests/mine")
def my_team_requests(principal: CurrentPrincipal, db: DB) -> Json:
    return team_requests.mine(db, principal)


@router.post("/team-requests", status_code=201)
def create_team_request(data: TeamRequestInput, principal: CurrentPrincipal, db: DB) -> Json:
    return team_requests.create(db, principal, data.run_id, data.members, data.title, data.size_exception_reason)


@router.put("/team-requests/{request_id}")
def change_team_request(request_id: uuid.UUID, data: TeamRequestChangeInput, principal: CurrentPrincipal, db: DB) -> Json:
    return team_requests.change(db, principal, request_id, data.members, data.title, data.size_exception_reason)


@router.post("/team-requests/{request_id}/respond")
def respond(request_id: uuid.UUID, data: RespondInput, principal: CurrentPrincipal, db: DB) -> Json:
    return team_requests.respond(db, principal, request_id, data.accept)


@router.post("/team-requests/{request_id}/submit")
def submit_team_request(request_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    return team_requests.submit(db, principal, request_id)


@router.post("/team-requests/{request_id}/withdraw")
def withdraw(request_id: uuid.UUID, principal: CurrentPrincipal, db: DB) -> Json:
    return team_requests.withdraw(db, principal, request_id)


@router.get("/team-requests")
def team_request_queue(principal: CurrentPrincipal, db: DB, run: uuid.UUID | None = None, status: str = "submitted") -> list[Json]:
    return team_requests.queue(db, principal, run, status)


@router.post("/team-requests/{request_id}/approve")
def approve(request_id: uuid.UUID, data: ApproveInput, principal: CurrentPrincipal, db: DB) -> Json:
    return team_requests.approve(db, principal, request_id, data.committee_id)


@router.post("/team-requests/{request_id}/reject")
def reject(request_id: uuid.UUID, data: RejectInput, principal: CurrentPrincipal, db: DB) -> Json:
    return team_requests.reject(db, principal, request_id, data.reason)


# ---------- Messages ----------


class AudienceInput(Input):
    kind: Literal["department", "batch", "section", "run_all", "run_no_team", "teams"]
    department_id: int | None = None
    batch_id: uuid.UUID | None = None
    section_id: uuid.UUID | None = None
    run_id: uuid.UUID | None = None
    team_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)


class MessageInput(Input):
    audience: AudienceInput
    title: str = Field(min_length=5, max_length=120)
    body: str = Field(min_length=1, max_length=2000)
    link: str | None = Field(default=None, max_length=200)


def _audience(data: AudienceInput) -> Json:
    return data.model_dump(mode="json", exclude_none=True)


@router.post("/messages/preview")
def preview_message(data: AudienceInput, principal: CurrentPrincipal, db: DB) -> Json:
    return broadcasts.preview(db, principal, _audience(data))


@router.post("/messages", status_code=201)
def send_message(data: MessageInput, principal: CurrentPrincipal, db: DB) -> Json:
    message = broadcasts.send(db, principal, _audience(data.audience), data.title, data.body, data.link or None)
    return {"id": message.id, "recipients": message.recipients, "to": message.audience_label}


class DraftInput(Input):
    """A message being written: shown as its email, or sent to the writer alone. The subject and message are checked by
    the service, so a half-written draft gets a plain sentence rather than a field error."""

    audience: AudienceInput | None = None
    title: str = Field(default="", max_length=120)
    body: str = Field(default="", max_length=2000)
    link: str | None = Field(default=None, max_length=200)


@router.post("/messages/email-preview")
def preview_message_email(data: DraftInput, principal: CurrentPrincipal, db: DB) -> Json:
    audience = _audience(data.audience) if data.audience else None
    return broadcasts.preview_email(db, principal, audience, data.title, data.body, data.link)


@router.post("/messages/test")
def send_test_message(data: DraftInput, principal: CurrentPrincipal, db: DB) -> Json:
    return broadcasts.send_test(db, principal, data.title, data.body, data.link)


@router.get("/messages")
def messages(principal: CurrentPrincipal, db: DB) -> list[Json]:
    return broadcasts.history(db, principal)

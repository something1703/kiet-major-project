"""Signing in and out (Phase 1 step 4). Sessions are our own JWTs; see app/auth.py."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from .. import auth, request_context
from ..config import Settings, get_settings
from ..db import get_db
from ..models import Person
from ..schemas.people import GoogleSignInInput, SessionOut
from ..services import audit, limits

router = APIRouter(prefix="/api/auth", tags=["auth"])

SIGN_IN_ATTEMPTS = 30
SIGN_IN_WINDOW = timedelta(minutes=10)


def complete_sign_in(db: Session, person: Person, settings: Settings, method: str) -> SessionOut:
    audit.record(
        db,
        audit.Actor(person.id, person.name, person.kind),
        "auth.sign_in",
        "person",
        person.id,
        after={"method": method},
        department_id=person.department_id,
    )
    db.commit()
    return SessionOut(**auth.issue_session(person, settings))


@router.post("/google")
def google(
    data: GoogleSignInInput,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SessionOut:
    """Exchanges a Google ID token from KIET's Workspace for a session. Unknown or non-KIET accounts are refused and logged."""
    limits.hit(
        f"sign-in:{request_context.ip_of(request)}",
        SIGN_IN_ATTEMPTS,
        SIGN_IN_WINDOW,
        "Too many sign-in attempts from this network. Please wait a few minutes and try again.",
    )
    try:
        identity = auth.verify_google_credential(data.credential, settings)
        person = auth.find_person(db, identity.email)
    except auth.RefusedSignIn as refusal:
        auth.log_refused_sign_in(refusal)
        raise refusal.error from None
    return complete_sign_in(db, person, settings, "google")


@router.post("/refresh")
def refresh(person: auth.CurrentPerson, settings: Annotated[Settings, Depends(get_settings)]) -> SessionOut:
    """A fresh token while the session is still valid (same session version, person still active)."""
    return SessionOut(**auth.issue_session(person, settings))


@router.post("/logout", status_code=204)
def logout(person: auth.CurrentPerson, db: Annotated[Session, Depends(get_db)]) -> Response:
    """The browser forgets the token; this records the sign-out."""
    audit.record(
        db, audit.Actor(person.id, person.name, person.kind), "auth.sign_out", "person", person.id, department_id=person.department_id
    )
    db.commit()
    return Response(status_code=204)

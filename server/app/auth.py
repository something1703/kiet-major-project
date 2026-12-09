"""
Who is calling (architecture.md §2). Copied from InnoTech26 and trimmed.

Signing in exchanges a Google ID token for our own session token:
- The browser gets an ID token from Google Identity Services and posts it to /api/auth/google. It must be signed by
  Google, issued to one of our OAuth clients, unexpired, carry a verified email and come from KIET's Google Workspace
  ("hd" claim). A personal Google account that happens to use a @kiet.edu address has no "hd" and is refused.
- The email must belong to an imported, active person. Nobody is created at sign-in.

Every other request carries the session token (Authorization: Bearer <token>): an HS256 JWT for the audience "web"
holding only the person's id and session version. Roles are read from the database on every request, so a revoked role
stops working at once, and raising person.session_version signs the person out everywhere.
"""

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Any, Literal

import jwt
from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .db import get_db, get_sessionmaker
from .errors import ApiError
from .models import Person, RoleAssignment
from .permissions import Grant, Principal
from .services import audit

logger = logging.getLogger(__name__)

Audience = Literal["web", "devconsole"]

GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
SESSION_ISSUER = "kpp-api"

EXPIRED = "Your session has ended. Please sign in again."
NOT_ON_LIST = (
    "You are not on the list yet. Your department adds students and staff each semester: please ask your class "
    "coordinator or project coordinator to add you, then sign in again."
)
NOT_KIET = "Sign in with your official KIET Google account (ending in @kiet.edu)."
INACTIVE = "Your account is not active. Please contact your project coordinator."


@dataclass(frozen=True)
class GoogleIdentity:
    email: str
    name: str
    sub: str


# ---------- Signing in ----------


@lru_cache
def _google_keys() -> jwt.PyJWKClient:
    # Keys are cached; an unknown key id triggers one refetch, which handles Google's key rotation.
    return jwt.PyJWKClient(GOOGLE_JWKS_URL, cache_keys=True, lifespan=3600, timeout=5)


def _truthy(value: Any) -> bool:
    return value is True or (isinstance(value, str) and value.lower() == "true")


def verify_google_credential(credential: str, settings: Settings, allow_external: bool = False) -> GoogleIdentity:
    """The identity behind a Google ID token. Refuses anything but a verified account of KIET's Workspace, except, when
    `allow_external` (signing in, never registering), the exact accounts listed in EXTERNAL_SIGN_IN_EMAILS."""
    invalid = ApiError("Google sign-in failed. Please try again.", 401)
    if not settings.google_client_ids:
        raise ApiError("Google sign-in is not configured on this server.", 503)
    try:
        key = _google_keys().get_signing_key_from_jwt(credential)
        claims = jwt.decode(
            credential,
            key.key,
            algorithms=["RS256"],
            audience=settings.google_client_ids,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "email"]},
            leeway=30,
        )
    except jwt.PyJWKClientConnectionError as exc:
        logger.error("Could not fetch Google signing keys: %s", exc)
        raise ApiError("Sign-in is temporarily unavailable. Please try again shortly.", 503) from exc
    except jwt.PyJWTError as exc:
        raise invalid from exc
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise invalid
    email = str(claims["email"]).strip().lower()
    name = str(claims.get("name") or claims.get("given_name") or "").strip()[:200]
    identity = GoogleIdentity(email=email, name=name, sub=str(claims["sub"]))
    if not _truthy(claims.get("email_verified")):
        raise RefusedSignIn(identity, "email_not_verified", ApiError("Your Google account email is not verified.", 403))
    if allow_external and is_external(email, settings):
        return identity
    if claims.get("hd") != settings.kiet_google_domain or not email.endswith("@" + settings.kiet_google_domain):
        raise RefusedSignIn(identity, "not_kiet", ApiError(NOT_KIET, 403, code="not_kiet"))
    return identity


def is_external(email: str, settings: Settings) -> bool:
    """A verified Google account outside KIET's Workspace that the server's settings let sign in (exact match)."""
    return email.strip().lower() in settings.external_sign_in_emails


class RefusedSignIn(Exception):
    """A sign-in refused for who the person is (not a bad token): logged, then returned as `error`."""

    def __init__(self, identity: GoogleIdentity | None, reason: str, error: ApiError):
        super().__init__(reason)
        self.identity = identity
        self.reason = reason
        self.error = error


def find_person(db: Session, email: str) -> Person:
    person = db.scalar(select(Person).where(Person.email == email.strip().lower()))
    if person is None:
        raise RefusedSignIn(GoogleIdentity(email, "", ""), "not_on_list", ApiError(NOT_ON_LIST, 403, code="not_on_list"))
    if not person.active:
        raise RefusedSignIn(GoogleIdentity(email, person.name, ""), "inactive", ApiError(INACTIVE, 403, code="inactive"))
    return person


def log_refused_sign_in(refusal: RefusedSignIn) -> None:
    """Every refused sign-in is in the activity log (Phase 1 acceptance), in its own transaction."""
    email = refusal.identity.email if refusal.identity else "unknown"
    with get_sessionmaker()() as session:
        audit.record(
            session,
            audit.Actor(person_id=None, label=f"google:{email}"),
            "auth.refused",
            "person",
            after={"email": email, "reason": refusal.reason},
        )
        session.commit()


def session_lifetime(person: Person, settings: Settings) -> int:
    if person.kind == "student":
        return settings.student_session_days * 24 * 3600
    return settings.staff_session_hours * 3600


def issue_session(person: Person, settings: Settings, audience: Audience = "web", lifetime: int | None = None) -> dict[str, str]:
    """Our session token, returned to the browser as {token, expires_at}. Console sessions pass a shorter lifetime."""
    now = int(time.time())
    expires = now + (lifetime or session_lifetime(person, settings))
    claims = {
        "iss": SESSION_ISSUER,
        "aud": audience,
        "sub": str(person.id),
        "sv": person.session_version,
        "iat": now,
        "exp": expires,
    }
    return {
        "token": jwt.encode(claims, settings.session_secret, algorithm="HS256"),
        "expires_at": datetime.fromtimestamp(expires, UTC).isoformat(),
    }


# ---------- Every request ----------


@dataclass(frozen=True)
class SessionClaims:
    person_id: uuid.UUID
    session_version: int


def verify_session(token: str, settings: Settings, audience: Audience = "web") -> SessionClaims:
    try:
        claims = jwt.decode(
            token,
            settings.session_secret,
            algorithms=["HS256"],
            audience=audience,
            issuer=SESSION_ISSUER,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "sv"]},
            leeway=30,
        )
        return SessionClaims(person_id=uuid.UUID(str(claims["sub"])), session_version=int(claims["sv"]))
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise ApiError(EXPIRED, 401, code="session_expired") from exc


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError("Please sign in.", 401, code="sign_in")
    return authorization[7:].strip()


def active_grants(db: Session, person_id: uuid.UUID) -> tuple[Grant, ...]:
    rows = db.scalars(select(RoleAssignment).where(RoleAssignment.person_id == person_id, RoleAssignment.revoked_at.is_(None)))
    return tuple(Grant(row.id, row.role, row.scope_type, row.scope_id, row.programme) for row in rows)


def principal_for(db: Session, person: Person) -> Principal:
    return Principal(
        person_id=person.id,
        name=person.name,
        kind=person.kind,
        department_id=person.department_id,
        grants=active_grants(db, person.id),
    )


def get_person(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> Person:
    """The signed-in person. A deactivated person, or a session older than a sign-out-everywhere, is refused."""
    claims = verify_session(_bearer(authorization), settings)
    person = db.get(Person, claims.person_id)
    if person is None or not person.active or person.session_version != claims.session_version:
        raise ApiError(EXPIRED, 401, code="session_expired")
    return person


CurrentPerson = Annotated[Person, Depends(get_person)]


def get_principal(person: CurrentPerson, db: Annotated[Session, Depends(get_db)]) -> Principal:
    return principal_for(db, person)


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]

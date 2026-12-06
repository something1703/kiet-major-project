"""The developer console (Phase 5 step 3). A one-hour console session, for developers only (services/console)."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header
from pydantic import Field
from sqlalchemy.orm import Session

from ..auth import CurrentPerson, _bearer, issue_session, verify_session
from ..config import Settings, get_settings
from ..db import get_db
from ..errors import ApiError
from ..models import Person
from ..schemas import Input
from ..services import audit, console
from ..services import settings as app_settings

router = APIRouter(prefix="/api/console", tags=["developer console"])
DB = Annotated[Session, Depends(get_db)]
CONSOLE_SECONDS = 3600


def developer(
    db: DB,
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
    cf_access_authenticated_user_email: Annotated[str | None, Header()] = None,
) -> Person:
    """A console session (audience devconsole), still a developer, still behind Cloudflare Access in production."""
    claims = verify_session(_bearer(authorization), settings, audience="devconsole")
    person = console.session_person(db, claims.person_id)
    if person.session_version != claims.session_version:
        raise ApiError("Please open the console again.", 401, code="session_expired")
    console.check_access(person, settings, cf_access_authenticated_user_email)
    return person


Developer = Annotated[Person, Depends(developer)]


class SqlInput(Input):
    sql: str = Field(min_length=1, max_length=20000)


class FixInput(SqlInput):
    reason: str = Field(min_length=10, max_length=2000)


class CommitInput(FixInput):
    count: int = Field(ge=0)
    token: str = Field(min_length=32, max_length=32)


class JobActionInput(Input):
    action: Literal["retry", "give_up"]
    reason: str = Field(min_length=10, max_length=2000)


class FlagInput(Input):
    enabled: bool
    note: str = Field(min_length=10, max_length=500)


@router.post("/session")
def open_session(
    person: CurrentPerson,
    db: DB,
    settings: Annotated[Settings, Depends(get_settings)],
    cf_access_authenticated_user_email: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    """Exchanges a signed-in developer's session for a one-hour console session."""
    console.check_access(person, settings, cf_access_authenticated_user_email)
    audit.record(db, audit.Actor(person.id, person.name, "developer"), "console.open", "console", None)
    db.commit()
    return issue_session(person, settings, audience="devconsole", lifetime=CONSOLE_SECONDS)


@router.post("/query")
def query(data: SqlInput, person: Developer, db: DB) -> dict[str, Any]:
    return console.run_read(db, person, data.sql)


@router.post("/fix/preview")
def preview(data: FixInput, person: Developer) -> dict[str, Any]:
    return console.preview_fix(person, data.sql, data.reason)


@router.post("/fix/commit")
def commit(data: CommitInput, person: Developer) -> dict[str, Any]:
    return console.commit_fix(person, data.sql, data.reason, data.count, data.token)


@router.get("/jobs")
def jobs(person: Developer, db: DB) -> dict[str, Any]:
    return console.jobs(db)


@router.post("/jobs/{job_id}")
def job_action(job_id: int, data: JobActionInput, person: Developer, db: DB) -> dict[str, Any]:
    console.job_action(db, person, job_id, data.action, data.reason)
    return console.jobs(db)


@router.get("/flags")
def flags(person: Developer, db: DB) -> list[dict[str, Any]]:
    return app_settings.flags_for_console(db)


@router.get("/health")
def health(person: Developer, db: DB) -> dict[str, Any]:
    return {"tables": console.table_sizes(db)}


@router.post("/verify-log")
def verify_log(person: Developer, db: DB) -> dict[str, Any]:
    return console.verify_log(db, person)

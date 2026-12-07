"""The signed-in person: profile, roles, consent (Phase 1 step 4).

The active role is chosen in the browser (role switcher, remembered there). The server checks every action against all
of the person's roles, so it needs no active-role state.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from ..auth import CurrentPerson, CurrentPrincipal
from ..db import get_db
from ..schemas import Output
from ..schemas.people import ConsentInput, MeOut
from ..services import event_marks, events, people
from ..services import waiting as waiting_service

router = APIRouter(prefix="/api/me", tags=["me"])


@router.get("")
def me(person: CurrentPerson, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> MeOut:
    return MeOut(person=people.person_detail(db, principal, person.id), consent=people.consent_out(db, person))


@router.post("/consent", status_code=204)
def consent(data: ConsentInput, person: CurrentPerson, principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> Response:
    """Records that the person read the privacy notice (DPDP Act 2023), for the version they saw."""
    people.accept_consent(db, principal, person, data.version)
    return Response(status_code=204)


class WaitingItem(Output):
    key: str
    count: int
    title: str
    link: str


@router.get("/waiting")
def waiting(principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> list[WaitingItem]:
    """The staff home's "Waiting for you": the reader's decisions and overdue work, each with a link."""
    return [WaitingItem(**item) for item in waiting_service.for_staff(db, principal)]


@router.get("/agenda")
def agenda(principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    """A student's "To do": upcoming events, their presentation slots and submissions still due, soonest first."""
    return events.agenda(db, principal)


@router.get("/event-marks")
def event_marks_released(principal: CurrentPrincipal, db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    """A student's released event marks, latest first (the Results page)."""
    return event_marks.my_released(db, principal)

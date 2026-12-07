"""
Development only: sign in as any seeded person without Google (Phase 1 step 2).
main.py registers this router only when ENVIRONMENT=development and DEV_SIGN_IN=true; config.py refuses DEV_SIGN_IN
anywhere else, so it can never reach staging or production.
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import EmailStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth
from ..config import Settings, get_settings
from ..db import get_db
from ..errors import ApiError
from ..models import Department, Person, RoleAssignment
from ..schemas import Input, Output
from ..schemas.people import SessionOut
from ..services import registration
from .auth import complete_sign_in

router = APIRouter(prefix="/api/dev", tags=["development"])


class DevSignInInput(Input):
    email: EmailStr


class DevPerson(Output):
    email: str
    name: str
    kind: str
    department: str | None
    roles: list[str]


@router.get("/people")
def seeded_people(db: Annotated[Session, Depends(get_db)]) -> list[DevPerson]:
    """Everyone with a role, then a few students per department: enough to try every kind of user."""
    roles: dict = {}
    for person_id, role in db.execute(select(RoleAssignment.person_id, RoleAssignment.role).where(RoleAssignment.revoked_at.is_(None))):
        roles.setdefault(person_id, []).append(role)
    staff = db.execute(
        select(Person, Department.code)
        .outerjoin(Department, Department.id == Person.department_id)
        .where(Person.id.in_(roles))
        .order_by(Person.name)
    ).all()
    students = db.execute(
        select(Person, Department.code)
        .outerjoin(Department, Department.id == Person.department_id)
        .where(Person.kind == "student", Person.active)
        .order_by(Department.code, Person.roll_no)
        .limit(12)
    ).all()
    return [
        DevPerson(email=person.email, name=person.name, kind=person.kind, department=code, roles=sorted(roles.get(person.id, [])))
        for person, code in [*staff, *students]
    ]


@router.post("/sign-in")
def dev_sign_in(
    data: DevSignInInput,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SessionOut:
    try:
        person = auth.find_person(db, str(data.email))
    except auth.RefusedSignIn as refusal:
        raise refusal.error from None
    return complete_sign_in(db, person, settings, "dev")


class DevRegistrationInput(Input):
    email: EmailStr
    name: str = ""


@router.post("/registration-start")
def dev_registration_start(
    data: DevRegistrationInput, db: Annotated[Session, Depends(get_db)], settings: Annotated[Settings, Depends(get_settings)]
) -> dict:
    """The registration form without Google: a KIET address not on the list gets a registration token."""
    email = str(data.email).lower()
    if not email.endswith("@" + settings.kiet_google_domain):
        raise ApiError(auth.NOT_KIET, 403, code="not_kiet")
    return registration.start(db, auth.GoogleIdentity(email=email, name=data.name, sub=""))

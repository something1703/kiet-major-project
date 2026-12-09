"""
Tests run against a real PostgreSQL database (TEST_DATABASE_URL, default: the one in deploy/compose.dev.yml), because
locks, triggers, grants and partial unique indexes are part of what is being tested (CLAUDE.md).

TEST_DATABASE_URL connects as the schema owner (migrations, setup). The app under test connects as kpp_app, exactly as
in production, so a missing grant fails a test instead of a release. The schema is built by the real migrations.

The activity log cannot be emptied, so tests do not clean it: each test makes its own rows with unique values.
"""

import os
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy.engine import make_url

OWNER_URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://kpp:kpp@localhost:5432/kpp_test")
APP_URL = make_url(OWNER_URL).set(username="kpp_app", password="kpp_app").render_as_string(hide_password=False)
CONSOLE_RO_URL = make_url(OWNER_URL).set(username="kpp_console_ro", password="kpp_console_ro").render_as_string(hide_password=False)
CONSOLE_RW_URL = make_url(OWNER_URL).set(username="kpp_console_rw", password="kpp_console_rw").render_as_string(hide_password=False)
DEVELOPER_EMAIL = "console.developer@kiet.edu"
# An account outside KIET's Workspace that the server lets sign in (EXTERNAL_SIGN_IN_EMAILS), as for the developers.
EXTERNAL_EMAIL = "outside.developer@gmail.com"

os.environ.update(
    ENVIRONMENT="development",
    APP_VERSION="test",
    DATABASE_URL=APP_URL,
    DATABASE_URL_OWNER=OWNER_URL,
    DATABASE_URL_CONSOLE_RO=CONSOLE_RO_URL,
    DATABASE_URL_CONSOLE_RW=CONSOLE_RW_URL,
    DEVELOPER_EMAILS=DEVELOPER_EMAIL,
    EXTERNAL_SIGN_IN_EMAILS=EXTERNAL_EMAIL,
    SESSION_SECRET="test-session-secret-that-is-long-enough-for-hs256",
    GOOGLE_CLIENT_IDS="test-client.apps.googleusercontent.com",
    DEV_SIGN_IN="false",
    EMAIL_BACKEND="log",
    FILES_DIR=str(Path(__file__).resolve().parent / ".files"),
)

import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.orm import Session

from app.auth import issue_session
from app.config import get_settings
from app.db import get_engine, get_sessionmaker
from app.ids import uuid7
from app.main import create_app
from app.models import Batch, Department, Person, RoleAssignment, Section

SERVER_DIR = Path(__file__).resolve().parents[1]

# The roles `kpp` creates at install (architecture §5). Passwords only matter where the server asks for them.
DATABASE_ROLES = ("kpp_app", "kpp_console_ro", "kpp_console_rw")


def alembic_config() -> Config:
    config = Config(str(SERVER_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(SERVER_DIR / "migrations"))
    return config


@pytest.fixture(scope="session")
def owner_engine() -> Iterator[Engine]:
    engine = create_engine(OWNER_URL)
    yield engine
    engine.dispose()


def rebuild_schema(owner_engine: Engine) -> None:
    """Drops everything and applies every migration. Only for a throwaway test database."""
    get_engine().dispose()
    with owner_engine.begin() as connection:
        for role in DATABASE_ROLES:
            create = f"CREATE ROLE {role} LOGIN PASSWORD '{role}'"
            connection.execute(
                text(f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN {create}; END IF; END $$")
            )
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    command.upgrade(alembic_config(), "head")


@pytest.fixture(scope="session", autouse=True)
def schema(owner_engine) -> None:
    rebuild_schema(owner_engine)


@pytest.fixture
def db() -> Iterator[Session]:
    """A session as kpp_app, like a request's. Tests commit what they need."""
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture(scope="session")
def app():
    return create_app()


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


# ---------- Factories ----------
# Each call commits, as kpp_app, rows with unique values: tables are never emptied (the log refers to people).


class Factory:
    def __init__(self) -> None:
        self.session = get_sessionmaker()()

    def _save(self, row):
        self.session.add(row)
        self.session.commit()
        return row

    def department(self) -> Department:
        code = f"T{uuid.uuid4().hex[:7].upper()}"
        return self._save(Department(code=code, name=f"Test department {code}"))

    def section(self, department: Department | None = None, year: int = 2024) -> Section:
        department = department or self.department()
        batch = self.session.scalar(select(Batch).where(Batch.department_id == department.id, Batch.admission_year == year))
        if batch is None:
            batch = self._save(Batch(id=uuid7(), department_id=department.id, admission_year=year, name=f"{department.code} {year}"))
        return self._save(Section(id=uuid7(), batch_id=batch.id, name=uuid.uuid4().hex[:4].upper()))

    def person(self, kind: str = "faculty", department: Department | None = None, section: Section | None = None, **values) -> Person:
        number = uuid.uuid4().hex[:10]
        if section is not None:
            values.setdefault("batch_id", section.batch_id)
            values.setdefault("section_id", section.id)
        if kind == "student":
            values.setdefault("roll_no", number)
        else:
            values.setdefault("employee_no", number)
        values.setdefault("phone", "+910000123456")
        return self._save(
            Person(
                id=uuid7(),
                kind=kind,
                email=values.pop("email", f"p{number}@kiet.edu"),
                name=values.pop("name", f"Test {kind.title()} {number[:4]}"),
                department_id=department.id if department else None,
                **values,
            )
        )

    def role(
        self, person: Person, role: str, scope_type: str, scope_id: object | None = None, programme: str | None = None
    ) -> RoleAssignment:
        return self._save(
            RoleAssignment(
                id=uuid7(),
                person_id=person.id,
                role=role,
                scope_type=scope_type,
                scope_id=None if scope_id is None else str(scope_id),
                programme=programme,
            )
        )

    def staff(self, role: str, department: Department, programme: str | None = None) -> Person:
        """A faculty member holding a department-scoped role."""
        person = self.person("faculty", department)
        self.role(person, role, "department", department.id, programme)
        return person

    def super_admin(self) -> Person:
        person = self.person("faculty")
        self.role(person, "super_admin", "university")
        return person


@pytest.fixture
def make() -> Iterator[Factory]:
    factory = Factory()
    yield factory
    factory.session.close()


def bearer(person: Person) -> dict[str, str]:
    """Request headers signed in as the person, with a real session token."""
    return {"Authorization": f"Bearer {issue_session(person, get_settings())['token']}"}

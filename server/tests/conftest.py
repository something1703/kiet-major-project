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

os.environ.update(
    ENVIRONMENT="development",
    APP_VERSION="test",
    DATABASE_URL=APP_URL,
    DATABASE_URL_OWNER=OWNER_URL,
    SESSION_SECRET="test-session-secret-that-is-long-enough-for-hs256",
    GOOGLE_CLIENT_IDS="test-client.apps.googleusercontent.com",
    DEV_SIGN_IN="false",
    EMAIL_BACKEND="log",
    FILES_DIR=str(Path(__file__).resolve().parent / ".files"),
)

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from app.db import get_engine, get_sessionmaker
from app.main import create_app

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

"""Alembic migrations: `alembic upgrade head`.

Migrations run as the schema owner (kpp_owner), never as kpp_app: the app role cannot change the schema, and only the
owner can create the activity-log trigger. DATABASE_URL_OWNER falls back to DATABASE_URL for local development,
where one role owns everything.
"""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app import models  # registers the tables on Base.metadata
from app.config import get_settings

if context.config.config_file_name:
    # Keep the app's loggers: by default fileConfig disables every logger that already exists, which silences the app when
    # migrations run in the same process (the tests, `alembic` called from code).
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

target_metadata = models.Base.metadata


def database_url() -> str:
    return os.environ.get("DATABASE_URL_OWNER") or get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(url=database_url(), target_metadata=target_metadata, literal_binds=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(database_url())
    with engine.connect() as connection:
        # transaction_per_migration=False: the whole upgrade is one transaction, so a failure leaves nothing half-done.
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

"""GET /api/health: used by Docker's health check, the updater's smoke test and the uptime monitor.

Reports the database, the migration state, free disk space, the version and the job queue (due, failed, last worker
heartbeat). Backup age is added with the backups (architecture §11).
"""

import logging
import shutil
from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import APIRouter, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from ..config import get_settings
from ..db import get_engine

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["health"])

SERVER_DIR = Path(__file__).resolve().parents[2]


@lru_cache
def _scripts() -> ScriptDirectory:
    config = Config(str(SERVER_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(SERVER_DIR / "migrations"))
    return ScriptDirectory.from_config(config)


@lru_cache
def expected_heads() -> frozenset[str]:
    """Migration heads shipped with this image."""
    return frozenset(_scripts().get_heads())


@lru_cache
def known_revisions() -> frozenset[str]:
    """Every migration this image knows."""
    return frozenset(revision.revision for revision in _scripts().walk_revisions())


def migration_state(applied: frozenset[str] | None) -> str:
    """ "at head"; "ahead" when the database has migrations this image does not know (a newer release migrated it, or
    this is the old colour during a release or after a rollback: fine, migrations only add, CLAUDE.md); "behind" when
    this image has migrations the database lacks (an error: the code would use tables that are not there)."""
    if applied is None:
        return "unreadable"
    if applied == expected_heads():
        return "at head"
    if applied and not applied & known_revisions():
        return "ahead"
    return "behind"


def database_state() -> tuple[bool, frozenset[str] | None]:
    """(reachable, applied heads). Heads are None when they cannot be read (for example a missing grant), and empty for a
    database no migration has touched yet. A reachable database with unreadable heads is reported as such, not as down."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
            try:
                exists = connection.execute(text("SELECT to_regclass('alembic_version') IS NOT NULL")).scalar_one()
                if not exists:
                    return True, frozenset()
                return True, frozenset(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
            except SQLAlchemyError:
                logger.exception("Health: cannot read the migration version")
                return True, None
    except SQLAlchemyError:
        logger.exception("Health: database unreachable")
        return False, None


def jobs_state() -> dict:
    """Queue depth, failed jobs and the worker's last heartbeat (deployment §7 alerts: failed > 0 or depth > 500)."""
    try:
        with get_engine().connect() as connection:
            row = connection.execute(
                text(
                    "SELECT count(*) FILTER (WHERE status = 'queued' AND run_at <= now()) AS due, "
                    "count(*) FILTER (WHERE status = 'failed') AS failed, "
                    "extract(epoch FROM now() - max(updated_at) FILTER (WHERE kind = 'heartbeat' AND status = 'done')) AS heartbeat_age "
                    "FROM job"
                )
            ).one()
    except SQLAlchemyError:
        return {"jobs_due": None, "jobs_failed": None, "worker_seen_seconds_ago": None}
    age = None if row.heartbeat_age is None else round(float(row.heartbeat_age))
    return {"jobs_due": row.due, "jobs_failed": row.failed, "worker_seen_seconds_ago": age}


@router.get("/health")
def health(response: Response) -> dict:
    settings = get_settings()
    reachable, applied = database_state()
    migrations = migration_state(applied) if reachable else "unknown"
    migrations_ok = migrations in ("at head", "ahead")
    disk = shutil.disk_usage(settings.files_dir if Path(settings.files_dir).exists() else "/")
    ok = reachable and migrations_ok
    if not ok:
        response.status_code = 503
    return {
        "status": "ok" if ok else "error",
        "version": settings.app_version,
        "environment": settings.environment,
        "database": "ok" if reachable else "unreachable",
        "migrations": migrations,
        "disk_free_percent": round(disk.free * 100 / disk.total, 1),
        # Reported, not part of "status": the API keeps serving while the worker restarts.
        **(jobs_state() if reachable else {"jobs_due": None, "jobs_failed": None, "worker_seen_seconds_ago": None}),
    }

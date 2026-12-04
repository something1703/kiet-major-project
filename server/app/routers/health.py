"""GET /api/health: used by Docker's health check, the updater's smoke test and the uptime monitor.

Phase 1 reports the database, the migration state, free disk space and the version. Backup age and job queue depth
are added with the backup and job steps (architecture §11).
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
def expected_heads() -> frozenset[str]:
    """Migration heads shipped with this image."""
    config = Config(str(SERVER_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(SERVER_DIR / "migrations"))
    return frozenset(ScriptDirectory.from_config(config).get_heads())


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


@router.get("/health")
def health(response: Response) -> dict:
    settings = get_settings()
    reachable, applied = database_state()
    migrations_ok = applied is not None and applied == expected_heads()
    disk = shutil.disk_usage(settings.files_dir if Path(settings.files_dir).exists() else "/")
    ok = reachable and migrations_ok
    if not ok:
        response.status_code = 503
    return {
        "status": "ok" if ok else "error",
        "version": settings.app_version,
        "environment": settings.environment,
        "database": "ok" if reachable else "unreachable",
        "migrations": "at head" if migrations_ok else ("unreadable" if applied is None and reachable else "behind or unknown"),
        "disk_free_percent": round(disk.free * 100 / disk.total, 1),
    }

"""The developer console (Phase 5 step 3). Developers only: the DEVELOPER_EMAILS setting (never the database), a KIET
Google sign-in, and in production Cloudflare Access in front of projects-dev.kiet.edu, whose verified email header must
match. A console session lasts one hour.

- Read: SQL as kpp_console_ro, in a read-only transaction, 10 s statement timeout, at most 5,000 rows. Every query is in
  the activity log.
- Data fix: one INSERT, UPDATE or DELETE as kpp_console_rw with a reason. "Preview" runs it and rolls back, showing the
  row count and up to 50 rows; "Commit" runs it again and commits only if the row count is the same as the preview, with
  the activity-log entry (SQL, reason, row count) in the same transaction. DDL, several statements, and anything naming
  the activity log or its anchors, or role assignments, are refused before running (the database refuses changes to the log anyway).
- Jobs: queue depth and failed jobs; retry or give up on one (logged). Log verification: the hash chain and anchors.
"""

import hashlib
import re
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, func, select, text, update
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..errors import ApiError
from ..models import Job, Person
from . import audit

MAX_ROWS = 5000
PREVIEW_ROWS = 50
TIMEOUT = "10s"
FORBIDDEN = re.compile(r"\b(audit_log|log_anchor|audit_row_hash|append_only|pg_catalog|pg_authid)\b", re.IGNORECASE)
DDL = re.compile(
    r"^\s*(create|alter|drop|truncate|grant|revoke|comment|vacuum|reindex|cluster|copy|do|call|set|reset|lock)\b", re.IGNORECASE
)
WRITE = re.compile(r"^\s*(insert|update|delete)\b", re.IGNORECASE)
# Roles (including super admin) change through the admin screens or `kpp`, where the permission checks are; never here.
ROLES = re.compile(r"\brole_assignment\b", re.IGNORECASE)
READ = re.compile(r"^\s*(select|with|explain|table|values)\b", re.IGNORECASE)


def is_developer(person: Person, settings: Settings) -> bool:
    return str(person.email).lower() in {email.lower() for email in settings.developer_emails}


def check_access(person: Person, settings: Settings, access_email: str | None) -> None:
    """Developers only; in production the Cloudflare Access email must be the same person."""
    if not is_developer(person, settings):
        raise ApiError("The developer console is for the portal's developers.", 403, code="forbidden")
    if (
        settings.environment == "production"
        and settings.console_requires_cloudflare_access
        and (access_email or "").lower() != str(person.email).lower()
    ):
        raise ApiError("Open the console through projects-dev.kiet.edu (Cloudflare Access).", 403, code="access")


@lru_cache
def _engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, pool_size=2, max_overflow=0)


def engine(kind: str) -> Engine:
    settings = get_settings()
    url = settings.database_url_console_ro if kind == "ro" else settings.database_url_console_rw
    if not url:
        raise ApiError("The console's database connection is not configured on this server.", 503)
    return _engine(url)


def _single(sql: str) -> str:
    statement = sql.strip().rstrip(";").strip()
    if not statement:
        raise ApiError("Enter a statement.", 422)
    if ";" in statement:
        raise ApiError("One statement at a time.", 422, code="several")
    if FORBIDDEN.search(statement):
        raise ApiError("The activity log and system catalogues cannot be touched from the console.", 403, code="forbidden_table")
    if DDL.match(statement):
        raise ApiError("Schema changes go through migrations, not the console.", 403, code="ddl")
    return statement


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, bool | int | float | str):
        return value
    return str(value)


def run_read(db: Session, person: Person, sql: str) -> dict[str, Any]:
    statement = _single(sql)
    if not READ.match(statement):
        raise ApiError("Read mode runs SELECT statements. Use Data fix for changes.", 422, code="not_read")
    started = datetime.now(UTC)
    with engine("ro").connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.execute(text(f"SET LOCAL statement_timeout = '{TIMEOUT}'"))
            result = connection.execute(text(statement))
            columns = list(result.keys())
            rows = [[_jsonable(v) for v in row] for row in result.fetchmany(MAX_ROWS + 1)]
        except Exception as exc:  # the database's own message is what the developer needs
            raise ApiError(f"The query failed: {getattr(exc, 'orig', exc)}", 422, code="sql") from exc
        finally:
            transaction.rollback()
    truncated = len(rows) > MAX_ROWS
    rows = rows[:MAX_ROWS]
    milliseconds = int((datetime.now(UTC) - started).total_seconds() * 1000)
    audit.record(
        db, _actor(person), "console.query", "console", None, after={"sql": statement[:4000], "rows": len(rows), "ms": milliseconds}
    )
    db.commit()
    return {"columns": columns, "rows": rows, "truncated": truncated, "ms": milliseconds}


def _write(person: Person, statement: str, reason: str, *, commit: bool, expected: int | None) -> dict[str, Any]:
    returning = statement if re.search(r"\breturning\b", statement, re.IGNORECASE) else f"{statement} RETURNING *"
    with engine("rw").connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(text(f"SET LOCAL statement_timeout = '{TIMEOUT}'"))
            result = connection.execute(text(returning))
            columns = list(result.keys())
            rows = [[_jsonable(v) for v in row] for row in result.fetchall()]
            count = len(rows)
            if commit:
                if count != expected:
                    raise ApiError(
                        f"The statement would now change {count} rows, not the {expected} you previewed. Preview again.",
                        409,
                        code="changed",
                    )
                # The log entry is part of the same transaction: no change without its record.
                with Session(bind=connection) as session:
                    audit.record(
                        session,
                        _actor(person),
                        "console.fix",
                        "console",
                        None,
                        after={"sql": statement[:4000], "rows": count},
                        reason=reason,
                    )
                    session.flush()
                transaction.commit()
            else:
                transaction.rollback()
        except ApiError:
            transaction.rollback()
            raise
        except Exception as exc:
            transaction.rollback()
            raise ApiError(f"The statement failed: {getattr(exc, 'orig', exc)}", 422, code="sql") from exc
    return {"columns": columns, "rows": rows[:PREVIEW_ROWS], "count": count, "committed": commit, "token": _token(statement, reason, count)}


def _token(statement: str, reason: str, count: int) -> str:
    return hashlib.sha256(f"{statement}\n{reason}\n{count}".encode()).hexdigest()[:32]


def _writable(sql: str) -> str:
    statement = _single(sql)
    if not WRITE.match(statement):
        raise ApiError("Data fix runs one INSERT, UPDATE or DELETE.", 422, code="not_write")
    if ROLES.search(statement):
        raise ApiError("Roles are changed on the People screen, where the permission checks are, not from the console.", 403, code="roles")
    return statement


def preview_fix(person: Person, sql: str, reason: str) -> dict[str, Any]:
    statement = _writable(sql)
    return _write(person, statement, reason, commit=False, expected=None)


def commit_fix(person: Person, sql: str, reason: str, count: int, token: str) -> dict[str, Any]:
    statement = _writable(sql)
    if token != _token(statement, reason, count):
        raise ApiError("Preview this exact statement and reason first.", 409, code="not_previewed")
    return _write(person, statement, reason, commit=True, expected=count)


def jobs(db: Session) -> dict[str, Any]:
    by_status = dict(db.execute(select(Job.status, func.count()).group_by(Job.status)).all())
    failed = list(db.scalars(select(Job).where(Job.status == "failed").order_by(Job.updated_at.desc()).limit(50)))
    return {
        "counts": by_status,
        "failed": [{"id": j.id, "kind": j.kind, "attempts": j.attempts, "error": j.last_error, "updated_at": j.updated_at} for j in failed],
    }


def job_action(db: Session, person: Person, job_id: int, action: str, reason: str) -> None:
    job = db.get(Job, job_id, with_for_update=True)
    if job is None:
        raise ApiError("This job was not found.", 404)
    if job.status != "failed":
        raise ApiError("Only a failed job can be retried or given up.", 409)
    if action == "retry":
        db.execute(update(Job).where(Job.id == job.id).values(status="queued", attempts=0, run_at=func.now(), last_error=None))
    else:
        db.execute(update(Job).where(Job.id == job.id).values(status="done", last_error=f"Given up: {reason}"))
    audit.record(db, _actor(person), f"console.job.{action}", "job", job.id, after={"kind": job.kind}, reason=reason)
    db.commit()


def verify_log(db: Session, person: Person) -> dict[str, Any]:
    result = audit.verify(db)
    audit.record(db, _actor(person), "console.verify_log", "console", None, after={"ok": result.ok, "entries": result.entries})
    db.commit()
    return {"ok": result.ok, "entries": result.entries, "last_id": result.last_id, "problem": result.problem}


def table_sizes(db: Session) -> list[dict[str, Any]]:
    rows = db.execute(
        text(
            "SELECT relname, n_live_tup, pg_total_relation_size(relid) FROM pg_stat_user_tables "
            "ORDER BY pg_total_relation_size(relid) DESC LIMIT 40"
        )
    ).all()
    return [{"table": r[0], "rows": r[1], "bytes": r[2]} for r in rows]


def _actor(person: Person) -> audit.Actor:
    return audit.Actor(person_id=person.id, label=person.name, role="developer")


def session_person(db: Session, person_id: uuid.UUID) -> Person:
    person = db.get(Person, person_id)
    if person is None or not person.active:
        raise ApiError("Please sign in again.", 401, code="session_expired")
    return person

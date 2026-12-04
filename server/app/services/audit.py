"""The activity log (architecture.md §4).

record() adds one entry in the caller's transaction, so the change and its log entry are saved together or not at all.
The database sets the entry's id, time and hashes under a lock (trigger audit_log_chain), which serialises log writers
until they commit: call record() as the last write of a transaction.

verify() recomputes the whole chain in the database and compares it with the daily anchors.
"""

import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import request_context
from ..models import AuditLog


@dataclass(frozen=True)
class Actor:
    """Who made a change. person_id is None for the system (jobs, the updater, `kpp admin add`)."""

    person_id: uuid.UUID | None
    label: str
    role: str | None = None


SYSTEM = Actor(person_id=None, label="system")


def _jsonable(value: dict[str, Any] | None) -> dict[str, Any] | None:
    """Dates, UUIDs and decimals become strings, so any dict can be stored as JSONB."""
    return None if value is None else json.loads(json.dumps(value, default=str))


def changed_fields(before: dict[str, Any], after: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Only the fields that differ, as (before, after): what the log keeps for an edit."""
    keys = [key for key in after if before.get(key) != after.get(key)]
    return {key: before.get(key) for key in keys}, {key: after[key] for key in keys}


def record(
    db: Session,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: object | None = None,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
    team_id: uuid.UUID | None = None,
    department_id: int | None = None,
) -> AuditLog:
    """Adds an entry to the caller's transaction (flushed, not committed). action is "<area>.<verb>", e.g. "roles.assign"."""
    entry = AuditLog(
        actor_id=actor.person_id,
        actor_label=actor.label,
        actor_role=actor.role,
        action=action,
        entity_type=entity_type,
        entity_id=None if entity_id is None else str(entity_id),
        team_id=team_id,
        department_id=department_id,
        before=_jsonable(before),
        after=_jsonable(after),
        reason=reason,
        ip=request_context.client_ip.get(),
        request_id=request_context.request_id.get(),
    )
    db.add(entry)
    db.flush()
    return entry


@dataclass(frozen=True)
class Verification:
    ok: bool
    entries: int
    last_id: int | None
    last_hash: str | None
    problem: str | None = None


_FIRST_BROKEN = text(
    """
    WITH chain AS (
        SELECT id, prev_hash, hash, audit_row_hash(a) AS recomputed,
               coalesce(lag(hash) OVER (ORDER BY id), repeat('0', 64)) AS expected_prev
        FROM audit_log a
    )
    SELECT id, prev_hash <> expected_prev AS broken_link, hash <> recomputed AS altered
    FROM chain WHERE prev_hash <> expected_prev OR hash <> recomputed
    ORDER BY id LIMIT 1
    """
)

_ANCHOR_MISMATCH = text(
    """
    SELECT a.date, a.last_id, l.id IS NULL AS missing
    FROM log_anchor a LEFT JOIN audit_log l ON l.id = a.last_id
    WHERE l.hash IS DISTINCT FROM a.last_hash
    ORDER BY a.date LIMIT 1
    """
)


def verify(db: Session) -> Verification:
    """Recomputes every hash and link. Detects an edited entry, a removed entry (except at the very end) and a reordered
    one. Entries removed from the end are caught by the anchors, which also live outside the server."""
    entries, last_id, last_hash = db.execute(
        text("SELECT count(*), max(id), (SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1) FROM audit_log")
    ).one()
    broken = db.execute(_FIRST_BROKEN).first()
    if broken:
        what = "was changed after it was written" if broken.altered else "does not follow the entry before it (an entry was removed)"
        return Verification(False, entries, last_id, last_hash, f"Entry {broken.id} {what}.")
    anchor = db.execute(_ANCHOR_MISMATCH).first()
    if anchor:
        what = "is missing" if anchor.missing else "no longer matches"
        return Verification(False, entries, last_id, last_hash, f"Entry {anchor.last_id}, anchored on {anchor.date}, {what}.")
    return Verification(True, entries, last_id, last_hash)

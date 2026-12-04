"""The activity log as staff read it."""

import uuid
from datetime import datetime
from typing import Any

from . import Output


class LogEntryOut(Output):
    id: int
    at: datetime
    actor_id: uuid.UUID | None
    actor_label: str
    actor_role: str | None
    action: str
    entity_type: str
    entity_id: str | None
    team_id: uuid.UUID | None
    department_id: int | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    reason: str | None
    # Super admins only.
    ip: str | None = None


class LogPage(Output):
    items: list[LogEntryOut]
    total: int


class VerificationOut(Output):
    ok: bool
    entries: int
    last_id: int | None
    problem: str | None

"""Notifications (Phase 2 step 8)."""

import uuid
from datetime import datetime

from . import Output


class NotificationOut(Output):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    link: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationPage(Output):
    items: list[NotificationOut]
    total: int
    unread: int


class UnreadOut(Output):
    unread: int

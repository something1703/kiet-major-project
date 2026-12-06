"""In-app notifications, also sent by email through the job queue (data-model §4; Phase 2 step 8)."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .common import created_at, uuid_pk


class Notification(Base):
    __tablename__ = "notification"
    __table_args__ = (Index("ix_notification_person_unread", "person_id", "created_at", postgresql_where=text("read_at IS NULL")),)

    id: Mapped[uuid.UUID] = uuid_pk()
    person_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("person.id"), index=True)
    # "team.allocated", "bank.reviewed", "change_request.decide"...: what the bell groups and the email subject says.
    kind: Mapped[str] = mapped_column(String(48))
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, server_default=text("''"))
    # A path in the web app, e.g. "/team/?id=…".
    link: Mapped[str | None] = mapped_column(Text)
    # One notification per event per person: a retried request or job adds nothing twice.
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The email job queued with it. No foreign key: finished jobs may be cleared out while notifications stay.
    email_job_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = created_at()

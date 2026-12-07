"""Department events and the schedule (docs/plan/06-events-and-schedule.md): presentations, reviews, workshops and
other dated events, published to the students they concern.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-07 11:12:50.068830
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.grants import grant_tables

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "event",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.SmallInteger(), nullable=True),
        sa.Column("programme", sa.String(length=8), nullable=True),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("phase_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("room_id", sa.Uuid(), nullable=True),
        sa.Column("venue", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("link", sa.Text(), nullable=True),
        sa.Column("notify_staff", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.String(length=10), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("version", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by", sa.Uuid(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "kind IN ('presentation', 'review', 'submission', 'workshop', 'orientation', 'meeting', 'other')", name=op.f("ck_event_kind")
        ),
        sa.CheckConstraint("link IS NULL OR link LIKE 'https://%%'", name=op.f("ck_event_link_https")),
        sa.CheckConstraint("programme IS NULL OR programme IN ('mini', 'major')", name=op.f("ck_event_programme")),
        sa.CheckConstraint("status IN ('draft', 'published', 'cancelled')", name=op.f("ck_event_status")),
        sa.CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name=op.f("ck_event_ends_after_start")),
        sa.ForeignKeyConstraint(["batch_id"], ["batch.id"], name=op.f("fk_event_batch_id_batch")),
        sa.ForeignKeyConstraint(["created_by"], ["person.id"], name=op.f("fk_event_created_by_person")),
        sa.ForeignKeyConstraint(["department_id"], ["department.id"], name=op.f("fk_event_department_id_department")),
        sa.ForeignKeyConstraint(["phase_id"], ["phase.id"], name=op.f("fk_event_phase_id_phase")),
        sa.ForeignKeyConstraint(["published_by"], ["person.id"], name=op.f("fk_event_published_by_person")),
        sa.ForeignKeyConstraint(["room_id"], ["room.id"], name=op.f("fk_event_room_id_room")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event")),
    )
    op.create_index("ix_event_department_starts", "event", ["department_id", "starts_at"], unique=False)
    op.create_index("ix_event_starts", "event", ["starts_at"], unique=False)
    grant_tables(("event",))


def downgrade() -> None:
    op.drop_index("ix_event_starts", table_name="event")
    op.drop_index("ix_event_department_starts", table_name="event")
    op.drop_table("event")

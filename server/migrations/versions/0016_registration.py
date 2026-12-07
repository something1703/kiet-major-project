"""Self-registration (docs/plan/07-registration-and-messages.md): windows when a programme run's students may register their
accounts or teams, and the account requests of KIET students who are not on the list yet.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-07 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from migrations.grants import grant_tables

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "registration_window",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("programme_run_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("note", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("kind IN ('account', 'team')", name=op.f("ck_registration_window_kind")),
        sa.CheckConstraint("closes_at > opens_at", name=op.f("ck_registration_window_closes_after_opens")),
        sa.ForeignKeyConstraint(["created_by"], ["person.id"], name=op.f("fk_registration_window_created_by_person")),
        sa.ForeignKeyConstraint(
            ["programme_run_id"], ["programme_run.id"], name=op.f("fk_registration_window_programme_run_id_programme_run")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_registration_window")),
        sa.UniqueConstraint("programme_run_id", "kind", name=op.f("uq_registration_window_run_kind")),
    )
    op.create_table(
        "student_registration",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("google_name", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("roll_no", sa.String(length=32), nullable=False),
        sa.Column("phone", sa.String(length=13), nullable=True),
        sa.Column("department_id", sa.SmallInteger(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("section_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=8), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("person_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("email::text = lower(email::text) AND email::text LIKE '%%_@_%%'", name=op.f("ck_student_registration_email")),
        sa.CheckConstraint("phone IS NULL OR phone ~ '^\\+91[0-9]{10}$'", name=op.f("ck_student_registration_phone")),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name=op.f("ck_student_registration_status")),
        sa.ForeignKeyConstraint(["batch_id"], ["batch.id"], name=op.f("fk_student_registration_batch_id_batch")),
        sa.ForeignKeyConstraint(["decided_by"], ["person.id"], name=op.f("fk_student_registration_decided_by_person")),
        sa.ForeignKeyConstraint(["department_id"], ["department.id"], name=op.f("fk_student_registration_department_id_department")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_student_registration_person_id_person")),
        sa.ForeignKeyConstraint(["section_id"], ["section.id"], name=op.f("fk_student_registration_section_id_section")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_registration")),
        sa.UniqueConstraint("email", name=op.f("uq_student_registration_email")),
    )
    op.create_index("ix_student_registration_department_status", "student_registration", ["department_id", "status"], unique=False)
    grant_tables(
        (
            "registration_window",
            "student_registration",
        )
    )


def downgrade() -> None:
    op.drop_index("ix_student_registration_department_status", table_name="student_registration")
    op.drop_table("student_registration")
    op.drop_table("registration_window")

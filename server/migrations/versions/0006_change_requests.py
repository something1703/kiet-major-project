"""Change requests, their approval steps and penalties (Phase 2 step 7; Major §7.3), and who decides the last step.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-06 12:27:16.439570
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from migrations.grants import grant_tables

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "change_request",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("semester_at_decision", sa.SmallInteger(), nullable=True),
        sa.Column("penalty_percent", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("exempted", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("exemption_reason", sa.Text(), nullable=True),
        sa.Column("applied_by", sa.Uuid(), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("kind IN ('project', 'title', 'members', 'mentor')", name=op.f("ck_change_request_kind")),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'applied', 'withdrawn')", name=op.f("ck_change_request_status")),
        sa.ForeignKeyConstraint(["applied_by"], ["person.id"], name=op.f("fk_change_request_applied_by_person")),
        sa.ForeignKeyConstraint(["requested_by"], ["person.id"], name=op.f("fk_change_request_requested_by_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_change_request_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_change_request")),
    )
    op.create_index("ix_change_request_team", "change_request", ["team_id"], unique=False)
    op.create_index(
        "uq_change_request_open",
        "change_request",
        ["team_id", "kind"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'approved')"),
    )
    op.create_table(
        "change_request_step",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("step_no", sa.SmallInteger(), nullable=False),
        sa.Column("required_role", sa.String(length=24), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decision", sa.String(length=10), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "decision IS NULL OR decision IN ('recommend', 'approve', 'reject')", name=op.f("ck_change_request_step_decision")
        ),
        sa.ForeignKeyConstraint(["decided_by"], ["person.id"], name=op.f("fk_change_request_step_decided_by_person")),
        sa.ForeignKeyConstraint(["request_id"], ["change_request.id"], name=op.f("fk_change_request_step_request_id_change_request")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_change_request_step")),
        sa.UniqueConstraint("request_id", "step_no", name="uq_change_request_step_request_step"),
    )
    op.create_table(
        "penalty",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=True),
        sa.Column("change_request_id", sa.Uuid(), nullable=True),
        sa.Column("percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("base", sa.String(length=16), server_default=sa.text("'major_phase1'"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("waived_by", sa.Uuid(), nullable=True),
        sa.Column("waived_reason", sa.Text(), nullable=True),
        sa.Column("waived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["change_request_id"], ["change_request.id"], name=op.f("fk_penalty_change_request_id_change_request")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_penalty_person_id_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_penalty_team_id_team")),
        sa.ForeignKeyConstraint(["waived_by"], ["person.id"], name=op.f("fk_penalty_waived_by_person")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_penalty")),
    )
    op.create_index("ix_penalty_team", "penalty", ["team_id"], unique=False)
    grant_tables(("change_request", "change_request_step", "penalty"))
    # Who decides the last step (C8): the competent authority for Major, the coordinator for Mini. Settings, not code.
    op.execute(
        "INSERT INTO app_setting (key, value) VALUES "
        "('change_request.final_approver_role', '\"dean\"'), ('change_request.mini_final_role', '\"coordinator\"') "
        "ON CONFLICT (key) DO NOTHING"
    )


def downgrade() -> None:
    op.execute("DELETE FROM app_setting WHERE key IN ('change_request.final_approver_role', 'change_request.mini_final_role')")
    op.drop_index("ix_penalty_team", table_name="penalty")
    op.drop_table("penalty")
    op.drop_table("change_request_step")
    op.drop_index("uq_change_request_open", table_name="change_request", postgresql_where=sa.text("status IN ('pending', 'approved')"))
    op.drop_index("ix_change_request_team", table_name="change_request")
    op.drop_table("change_request")

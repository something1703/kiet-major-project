"""Team requests (docs/plan/07): a leader asks for a team, members accept, a coordinator approves and the team is formed.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-07 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.grants import grant_tables

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "team_request",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("programme_run_id", sa.Uuid(), nullable=False),
        sa.Column("leader_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("size_exception_reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=10), server_default=sa.text("'open'"), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("team_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('open', 'submitted', 'approved', 'rejected', 'withdrawn')", name=op.f("ck_team_request_status")),
        sa.ForeignKeyConstraint(["decided_by"], ["person.id"], name=op.f("fk_team_request_decided_by_person")),
        sa.ForeignKeyConstraint(["leader_id"], ["person.id"], name=op.f("fk_team_request_leader_id_person")),
        sa.ForeignKeyConstraint(["programme_run_id"], ["programme_run.id"], name=op.f("fk_team_request_programme_run_id_programme_run")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_team_request_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team_request")),
    )
    op.create_index("ix_team_request_run_status", "team_request", ["programme_run_id", "status"], unique=False)
    op.create_index(
        "uq_team_request_live_leader",
        "team_request",
        ["programme_run_id", "leader_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('open', 'submitted')"),
    )
    op.create_table(
        "team_request_member",
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=8), server_default=sa.text("'invited'"), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('invited', 'accepted', 'declined')", name=op.f("ck_team_request_member_status")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_team_request_member_person_id_person")),
        sa.ForeignKeyConstraint(["request_id"], ["team_request.id"], name=op.f("fk_team_request_member_request_id_team_request")),
        sa.PrimaryKeyConstraint("request_id", "person_id", name=op.f("pk_team_request_member")),
    )
    op.create_index("ix_team_request_member_person", "team_request_member", ["person_id"], unique=False)

    grant_tables(
        (
            "team_request",
            "team_request_member",
        )
    )


def downgrade() -> None:
    op.drop_index("ix_team_request_member_person", table_name="team_request_member")
    op.drop_index("uq_team_request_live_leader", table_name="team_request")
    op.drop_index("ix_team_request_run_status", table_name="team_request")
    op.drop_table("team_request_member")
    op.drop_table("team_request")

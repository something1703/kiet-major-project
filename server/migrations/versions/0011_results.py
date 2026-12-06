"""Semester 8 outcomes, geocam snapshots and published results (Phase 4 steps 5, 7, 8).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-06 13:16:10.694325
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from migrations.grants import grant_tables

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "geo_snapshot",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("phase_id", sa.Uuid(), nullable=False),
        sa.Column("panel_id", sa.Uuid(), nullable=True),
        sa.Column("taken_by", sa.Uuid(), nullable=False),
        sa.Column("client_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("server_time", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("lat", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("lng", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("accuracy_m", sa.Numeric(precision=8, scale=1), nullable=True),
        sa.Column("distance_m", sa.Numeric(precision=10, scale=1), nullable=True),
        sa.Column("inside", sa.Boolean(), nullable=True),
        sa.Column("original_file_id", sa.Uuid(), nullable=False),
        sa.Column("stamped_file_id", sa.Uuid(), nullable=True),
        sa.Column("flags", sa.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.ForeignKeyConstraint(["original_file_id"], ["file.id"], name=op.f("fk_geo_snapshot_original_file_id_file")),
        sa.ForeignKeyConstraint(["panel_id"], ["panel.id"], name=op.f("fk_geo_snapshot_panel_id_panel")),
        sa.ForeignKeyConstraint(["phase_id"], ["phase.id"], name=op.f("fk_geo_snapshot_phase_id_phase")),
        sa.ForeignKeyConstraint(["stamped_file_id"], ["file.id"], name=op.f("fk_geo_snapshot_stamped_file_id_file")),
        sa.ForeignKeyConstraint(["taken_by"], ["person.id"], name=op.f("fk_geo_snapshot_taken_by_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_geo_snapshot_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_geo_snapshot")),
    )
    op.create_index("ix_geo_snapshot_team_phase", "geo_snapshot", ["team_id", "phase_id"], unique=False)
    op.create_table(
        "outcome",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("rule_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("venue_or_number", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("evidence_file_id", sa.Uuid(), nullable=True),
        sa.Column("state", sa.String(length=10), server_default=sa.text("'claimed'"), nullable=False),
        sa.Column("claimed_by", sa.Uuid(), nullable=False),
        sa.Column("verified_by", sa.Uuid(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("marks", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("state IN ('claimed', 'verified', 'returned')", name=op.f("ck_outcome_state")),
        sa.ForeignKeyConstraint(["claimed_by"], ["person.id"], name=op.f("fk_outcome_claimed_by_person")),
        sa.ForeignKeyConstraint(["evidence_file_id"], ["file.id"], name=op.f("fk_outcome_evidence_file_id_file")),
        sa.ForeignKeyConstraint(["rule_id"], ["outcome_rule.id"], name=op.f("fk_outcome_rule_id_outcome_rule")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_outcome_team_id_team")),
        sa.ForeignKeyConstraint(["verified_by"], ["person.id"], name=op.f("fk_outcome_verified_by_person")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outcome")),
    )
    op.create_index("ix_outcome_team", "outcome", ["team_id"], unique=False)
    op.create_table(
        "published_result",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("phase_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("total", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("complete", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("published_by", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["phase_id"], ["phase.id"], name=op.f("fk_published_result_phase_id_phase")),
        sa.ForeignKeyConstraint(["published_by"], ["person.id"], name=op.f("fk_published_result_published_by_person")),
        sa.ForeignKeyConstraint(["student_id"], ["person.id"], name=op.f("fk_published_result_student_id_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_published_result_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_published_result")),
        sa.UniqueConstraint("phase_id", "student_id", "version", name="uq_published_result_phase_student_version"),
    )
    grant_tables(("outcome", "geo_snapshot", "published_result"))


def downgrade() -> None:
    op.drop_table("published_result")
    op.drop_index("ix_outcome_team", table_name="outcome")
    op.drop_table("outcome")
    op.drop_index("ix_geo_snapshot_team_phase", table_name="geo_snapshot")
    op.drop_table("geo_snapshot")

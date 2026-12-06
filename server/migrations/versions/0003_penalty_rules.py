"""Penalty rules for changes of project, title or members (Phase 2 step 1; policy-rules §1.6), seeded 5/10/15.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-06 11:58:30.636860
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.grants import grant_tables

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "penalty_rule",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("programme", sa.String(length=8), nullable=False),
        sa.Column("semester", sa.SmallInteger(), nullable=False),
        sa.Column("percent", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("applies_to", sa.String(length=8), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("applies_to IN ('project', 'title', 'members')", name=op.f("ck_penalty_rule_applies_to")),
        sa.CheckConstraint("programme IN ('mini', 'major')", name=op.f("ck_penalty_rule_programme")),
        sa.ForeignKeyConstraint(["updated_by"], ["person.id"], name=op.f("fk_penalty_rule_updated_by_person")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_penalty_rule")),
        sa.UniqueConstraint("programme", "semester", "applies_to", name=op.f("uq_penalty_rule_programme_semester_kind")),
    )
    grant_tables(("penalty_rule",))
    # Major Project Policy §7.3: 5% in Semester 5, 10% in 6, 15% in 7. Members use the same numbers; whether they apply at
    # all is the programme run's switch (C7). Nothing for Semester 8 (C21): no row means no penalty.
    op.execute(
        "INSERT INTO penalty_rule (id, programme, semester, percent, applies_to) "
        "SELECT gen_random_uuid(), 'major', s.semester, s.percent, k.kind "
        "FROM (VALUES (5, 5.00), (6, 10.00), (7, 15.00)) AS s(semester, percent) "
        "CROSS JOIN (VALUES ('project'), ('title'), ('members')) AS k(kind)"
    )


def downgrade() -> None:
    op.drop_table("penalty_rule")

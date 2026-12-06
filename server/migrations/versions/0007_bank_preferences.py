"""Team preferences for Project Bank ideas (Phase 2 step 5), and how many a team may rank.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-06 12:33:09.104214
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.grants import grant_tables

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "bank_preference",
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("bank_entry_id", sa.Uuid(), nullable=False),
        sa.Column("rank", sa.SmallInteger(), nullable=False),
        sa.Column("saved_by", sa.Uuid(), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["bank_entry_id"], ["bank_entry.id"], name=op.f("fk_bank_preference_bank_entry_id_bank_entry")),
        sa.ForeignKeyConstraint(["saved_by"], ["person.id"], name=op.f("fk_bank_preference_saved_by_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_bank_preference_team_id_team")),
        sa.PrimaryKeyConstraint("team_id", "bank_entry_id", name=op.f("pk_bank_preference")),
        sa.UniqueConstraint("team_id", "rank", name="uq_bank_preference_team_rank"),
    )
    grant_tables(("bank_preference",))
    op.execute("INSERT INTO app_setting (key, value) VALUES ('bank.max_preferences', '5') ON CONFLICT (key) DO NOTHING")


def downgrade() -> None:
    op.execute("DELETE FROM app_setting WHERE key = 'bank.max_preferences'")
    op.drop_table("bank_preference")

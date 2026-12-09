"""Marking guidance (assessment day, 9 December 2026): the department's instructions to everyone marking a phase,
instructions for one panel only, and an advised lowest and highest mark per criterion. Advice only: a mark outside it is
still accepted, and the judge is shown a warning. All are optional.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-09 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("phase", sa.Column("marking_note", sa.Text(), nullable=True))
    op.add_column("panel", sa.Column("marking_note", sa.Text(), nullable=True))
    op.add_column("criterion", sa.Column("advised_min", sa.Numeric(5, 2), nullable=True))
    op.add_column("criterion", sa.Column("advised_max", sa.Numeric(5, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("criterion", "advised_max")
    op.drop_column("criterion", "advised_min")
    op.drop_column("panel", "marking_note")
    op.drop_column("phase", "marking_note")

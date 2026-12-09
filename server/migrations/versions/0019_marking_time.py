"""Judges' marking time (assessment day, 9 December 2026): a panel's judges may mark until its closing time, and one judge
may be given longer. Both are optional; without them a judge marks while the phase is open, as before.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-08 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("panel", sa.Column("marks_close_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("panel_judge", sa.Column("marks_until", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("panel_judge", "marks_until")
    op.drop_column("panel", "marks_close_at")

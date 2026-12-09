"""Submission slots: a "synopsis" kind (client request, 9 December 2026). A team uploads its synopsis as PDF or Word, and
the supervisor and the department's coordinators are emailed. Widening the allowed values only: every existing row stays
valid, and the previous release never writes "synopsis".

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-09 15:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "'report', 'presentation', 'code', 'demo_video', 'moodle_link', 'outcome_evidence', 'other'"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_submission_slot_kind"), "submission_slot", type_="check")
    op.create_check_constraint(op.f("ck_submission_slot_kind"), "submission_slot", f"kind IN ({OLD}, 'synopsis')")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_submission_slot_kind"), "submission_slot", type_="check")
    op.create_check_constraint(op.f("ck_submission_slot_kind"), "submission_slot", f"kind IN ({OLD})")

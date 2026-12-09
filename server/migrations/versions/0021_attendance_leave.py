"""Attendance: "leave" as well as present and absent (client request, 9 December 2026). A student on approved leave gets no
marks, like an absent student, but the record says why. Widening the allowed values only: every existing row stays valid,
and the previous release never writes "leave".

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-09 13:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_attendance_status"), "attendance", type_="check")
    op.create_check_constraint(op.f("ck_attendance_status"), "attendance", "status IN ('present', 'absent', 'leave', 'unmarked')")
    op.drop_constraint(op.f("ck_event_attendance_status"), "event_attendance", type_="check")
    op.create_check_constraint(op.f("ck_event_attendance_status"), "event_attendance", "status IN ('present', 'absent', 'leave')")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_event_attendance_status"), "event_attendance", type_="check")
    op.create_check_constraint(op.f("ck_event_attendance_status"), "event_attendance", "status IN ('present', 'absent')")
    op.drop_constraint(op.f("ck_attendance_status"), "attendance", type_="check")
    op.create_check_constraint(op.f("ck_attendance_status"), "attendance", "status IN ('present', 'absent', 'unmarked')")

"""Event attendance and marks (docs/plan/06 §7): a marked event's criteria (adding up to the total its admin chose), its
assessors, attendance, marks per student per criterion per assessor, and remarks. The database refuses an event mark
outside 0 to its criterion's maximum (event_mark_guard), as mark_guard does for phase marks.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-07 11:33:08.962131
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.grants import grant_tables

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "event_assessor",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("added_by", sa.Uuid(), nullable=True),
        sa.Column("added_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["added_by"], ["person.id"], name=op.f("fk_event_assessor_added_by_person")),
        sa.ForeignKeyConstraint(["event_id"], ["event.id"], name=op.f("fk_event_assessor_event_id_event")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_event_assessor_person_id_person")),
        sa.PrimaryKeyConstraint("event_id", "person_id", name=op.f("pk_event_assessor")),
    )
    op.create_table(
        "event_attendance",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("marked_by", sa.Uuid(), nullable=False),
        sa.Column("marked_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('present', 'absent')", name=op.f("ck_event_attendance_status")),
        sa.ForeignKeyConstraint(["event_id"], ["event.id"], name=op.f("fk_event_attendance_event_id_event")),
        sa.ForeignKeyConstraint(["marked_by"], ["person.id"], name=op.f("fk_event_attendance_marked_by_person")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_event_attendance_person_id_person")),
        sa.PrimaryKeyConstraint("event_id", "person_id", name=op.f("pk_event_attendance")),
    )
    op.create_table(
        "event_criterion",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("max_marks", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("sort", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("max_marks > 0", name=op.f("ck_event_criterion_max_marks_positive")),
        sa.ForeignKeyConstraint(["event_id"], ["event.id"], name=op.f("fk_event_criterion_event_id_event")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event_criterion")),
    )
    op.create_index("ix_event_criterion_event", "event_criterion", ["event_id"], unique=False)
    op.create_table(
        "event_remark",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("assessor_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assessor_id"], ["person.id"], name=op.f("fk_event_remark_assessor_id_person")),
        sa.ForeignKeyConstraint(["event_id"], ["event.id"], name=op.f("fk_event_remark_event_id_event")),
        sa.ForeignKeyConstraint(["student_id"], ["person.id"], name=op.f("fk_event_remark_student_id_person")),
        sa.PrimaryKeyConstraint("event_id", "student_id", "assessor_id", name=op.f("pk_event_remark")),
    )
    op.create_table(
        "event_mark",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("criterion_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("assessor_id", sa.Uuid(), nullable=False),
        sa.Column("value", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assessor_id"], ["person.id"], name=op.f("fk_event_mark_assessor_id_person")),
        sa.ForeignKeyConstraint(["criterion_id"], ["event_criterion.id"], name=op.f("fk_event_mark_criterion_id_event_criterion")),
        sa.ForeignKeyConstraint(["event_id"], ["event.id"], name=op.f("fk_event_mark_event_id_event")),
        sa.ForeignKeyConstraint(["student_id"], ["person.id"], name=op.f("fk_event_mark_student_id_person")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event_mark")),
        sa.UniqueConstraint("criterion_id", "student_id", "assessor_id", name="uq_event_mark_criterion_student_assessor"),
    )
    op.create_index("ix_event_mark_event", "event_mark", ["event_id"], unique=False)
    op.add_column("event", sa.Column("max_marks", sa.Numeric(precision=6, scale=2), nullable=True))
    op.add_column("event", sa.Column("marks_released_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("event", sa.Column("marks_released_by", sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f("fk_event_marks_released_by_person"), "event", "person", ["marks_released_by"], ["id"])
    grant_tables(("event_criterion", "event_assessor", "event_attendance", "event_mark", "event_remark"))
    op.execute(EVENT_MARK_GUARD)
    op.execute("CREATE TRIGGER event_mark_guard BEFORE INSERT OR UPDATE ON event_mark FOR EACH ROW EXECUTE FUNCTION event_mark_guard()")


EVENT_MARK_GUARD = """
CREATE FUNCTION event_mark_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    maximum numeric;
    owner uuid;
BEGIN
    SELECT max_marks, event_id INTO maximum, owner FROM event_criterion WHERE id = NEW.criterion_id;
    IF owner IS DISTINCT FROM NEW.event_id THEN
        RAISE EXCEPTION 'event_mark_criterion: the criterion belongs to another event' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.value < 0 OR NEW.value > maximum THEN
        RAISE EXCEPTION 'event_mark_out_of_range: % is outside 0 to %', NEW.value, maximum USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
"""


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS event_mark_guard ON event_mark")
    op.execute("DROP FUNCTION IF EXISTS event_mark_guard()")
    op.drop_constraint(op.f("fk_event_marks_released_by_person"), "event", type_="foreignkey")
    op.drop_column("event", "marks_released_by")
    op.drop_column("event", "marks_released_at")
    op.drop_column("event", "max_marks")
    op.drop_index("ix_event_mark_event", table_name="event_mark")
    op.drop_table("event_mark")
    op.drop_table("event_remark")
    op.drop_index("ix_event_criterion_event", table_name="event_criterion")
    op.drop_table("event_criterion")
    op.drop_table("event_attendance")
    op.drop_table("event_assessor")

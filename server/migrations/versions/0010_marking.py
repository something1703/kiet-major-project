"""Marking (Phase 4 steps 2 and 4): rooms and geofences, panels, judges, slots, attendance, marks with their revisions,
assessor remarks and sheets. The database itself refuses a mark outside 0 to the criterion's maximum, and any mark
while the phase is not open unless the session carries a super admin's logged override (kpp.mark_override).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-06 13:11:19.672672
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.grants import grant_tables

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "geofence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("lat", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("lng", sa.Numeric(precision=9, scale=6), nullable=False),
        sa.Column("radius_m", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_geofence")),
    )
    op.create_table(
        "room",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("building", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("geofence_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["geofence_id"], ["geofence.id"], name=op.f("fk_room_geofence_id_geofence")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_room")),
        sa.UniqueConstraint("building", "name", name="uq_room_building_name"),
    )
    op.create_table(
        "panel",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("phase_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["phase_id"], ["phase.id"], name=op.f("fk_panel_phase_id_phase")),
        sa.ForeignKeyConstraint(["room_id"], ["room.id"], name=op.f("fk_panel_room_id_room")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_panel")),
    )
    op.create_index("ix_panel_phase", "panel", ["phase_id"], unique=False)
    op.create_table(
        "assessor_remark",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("phase_id", sa.Uuid(), nullable=False),
        sa.Column("component_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=True),
        sa.Column("assessor_id", sa.Uuid(), nullable=False),
        sa.Column("remark", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assessor_id"], ["person.id"], name=op.f("fk_assessor_remark_assessor_id_person")),
        sa.ForeignKeyConstraint(["component_id"], ["component.id"], name=op.f("fk_assessor_remark_component_id_component")),
        sa.ForeignKeyConstraint(["phase_id"], ["phase.id"], name=op.f("fk_assessor_remark_phase_id_phase")),
        sa.ForeignKeyConstraint(["student_id"], ["person.id"], name=op.f("fk_assessor_remark_student_id_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_assessor_remark_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assessor_remark")),
        sa.UniqueConstraint(
            "component_id", "team_id", "student_id", "assessor_id", name="uq_assessor_remark_component_team_student_assessor"
        ),
    )
    op.create_table(
        "assessor_sheet",
        sa.Column("phase_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("assessor_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("demo_shown", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(["assessor_id"], ["person.id"], name=op.f("fk_assessor_sheet_assessor_id_person")),
        sa.ForeignKeyConstraint(["phase_id"], ["phase.id"], name=op.f("fk_assessor_sheet_phase_id_phase")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_assessor_sheet_team_id_team")),
        sa.PrimaryKeyConstraint("phase_id", "team_id", "assessor_id", name=op.f("pk_assessor_sheet")),
    )
    op.create_table(
        "attendance",
        sa.Column("phase_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=8), server_default=sa.text("'unmarked'"), nullable=False),
        sa.Column("marked_by", sa.Uuid(), nullable=True),
        sa.Column("marked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('present', 'absent', 'unmarked')", name=op.f("ck_attendance_status")),
        sa.ForeignKeyConstraint(["marked_by"], ["person.id"], name=op.f("fk_attendance_marked_by_person")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_attendance_person_id_person")),
        sa.ForeignKeyConstraint(["phase_id"], ["phase.id"], name=op.f("fk_attendance_phase_id_phase")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_attendance_team_id_team")),
        sa.PrimaryKeyConstraint("phase_id", "person_id", name=op.f("pk_attendance")),
    )
    op.create_table(
        "panel_judge",
        sa.Column("panel_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("is_chair", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("role_assignment_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["panel_id"], ["panel.id"], name=op.f("fk_panel_judge_panel_id_panel")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_panel_judge_person_id_person")),
        sa.ForeignKeyConstraint(
            ["role_assignment_id"], ["role_assignment.id"], name=op.f("fk_panel_judge_role_assignment_id_role_assignment")
        ),
        sa.PrimaryKeyConstraint("panel_id", "person_id", name=op.f("pk_panel_judge")),
    )
    op.create_table(
        "panel_slot",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("panel_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sort", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["panel_id"], ["panel.id"], name=op.f("fk_panel_slot_panel_id_panel")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_panel_slot_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_panel_slot")),
        sa.UniqueConstraint("panel_id", "team_id", name="uq_panel_slot_panel_team"),
    )
    op.create_index("ix_panel_slot_team", "panel_slot", ["team_id"], unique=False)
    op.create_table(
        "mark",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("criterion_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("assessor_id", sa.Uuid(), nullable=False),
        sa.Column("value", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assessor_id"], ["person.id"], name=op.f("fk_mark_assessor_id_person")),
        sa.ForeignKeyConstraint(["criterion_id"], ["criterion.id"], name=op.f("fk_mark_criterion_id_criterion")),
        sa.ForeignKeyConstraint(["student_id"], ["person.id"], name=op.f("fk_mark_student_id_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_mark_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mark")),
        sa.UniqueConstraint("criterion_id", "student_id", "assessor_id", name="uq_mark_criterion_student_assessor"),
    )
    op.create_index("ix_mark_team", "mark", ["team_id"], unique=False)
    op.create_table(
        "mark_revision",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("mark_id", sa.Uuid(), nullable=False),
        sa.Column("old_value", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("new_value", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("changed_by", sa.Uuid(), nullable=False),
        sa.Column("entered_for", sa.Uuid(), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["changed_by"], ["person.id"], name=op.f("fk_mark_revision_changed_by_person")),
        sa.ForeignKeyConstraint(["entered_for"], ["person.id"], name=op.f("fk_mark_revision_entered_for_person")),
        sa.ForeignKeyConstraint(["mark_id"], ["mark.id"], name=op.f("fk_mark_revision_mark_id_mark")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mark_revision")),
    )
    op.create_index("ix_mark_revision_mark", "mark_revision", ["mark_id"], unique=False)
    grant_tables(
        (
            "geofence",
            "room",
            "panel",
            "panel_judge",
            "panel_slot",
            "attendance",
            "mark",
            "mark_revision",
            "assessor_remark",
            "assessor_sheet",
        )
    )
    op.execute(MARK_GUARD)
    op.execute("CREATE TRIGGER mark_guard BEFORE INSERT OR UPDATE ON mark FOR EACH ROW EXECUTE FUNCTION mark_guard()")


MARK_GUARD = """
CREATE FUNCTION mark_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    maximum numeric;
    phase_state text;
BEGIN
    SELECT c.max_marks, p.state INTO maximum, phase_state
    FROM criterion c JOIN component co ON co.id = c.component_id JOIN phase p ON p.id = co.phase_id
    WHERE c.id = NEW.criterion_id;
    IF NEW.value < 0 OR NEW.value > maximum THEN
        RAISE EXCEPTION 'mark_out_of_range: % is outside 0 to %', NEW.value, maximum USING ERRCODE = 'check_violation';
    END IF;
    IF phase_state <> 'open' AND coalesce(current_setting('kpp.mark_override', true), '') = '' THEN
        RAISE EXCEPTION 'phase_not_open: marks change only while the phase is open' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
"""


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS mark_guard ON mark")
    op.execute("DROP FUNCTION IF EXISTS mark_guard()")
    op.drop_index("ix_mark_revision_mark", table_name="mark_revision")
    op.drop_table("mark_revision")
    op.drop_index("ix_mark_team", table_name="mark")
    op.drop_table("mark")
    op.drop_index("ix_panel_slot_team", table_name="panel_slot")
    op.drop_table("panel_slot")
    op.drop_table("panel_judge")
    op.drop_table("attendance")
    op.drop_table("assessor_sheet")
    op.drop_table("assessor_remark")
    op.drop_index("ix_panel_phase", table_name="panel")
    op.drop_table("panel")
    op.drop_table("room")
    op.drop_table("geofence")

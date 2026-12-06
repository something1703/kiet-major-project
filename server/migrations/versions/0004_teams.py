"""Teams, members and mentors (Phase 2 step 4; data-model §4), and the team key of similarity_override.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06 12:08:10.856235
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from migrations.grants import grant_tables

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "team",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("programme_run_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.SmallInteger(), nullable=False),
        sa.Column("programme", sa.String(length=8), nullable=False),
        sa.Column("title", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("bank_entry_id", sa.Uuid(), nullable=True),
        sa.Column("committee_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=10), server_default=sa.text("'forming'"), nullable=False),
        sa.Column("size_exception_reason", sa.Text(), nullable=True),
        sa.Column("interdisciplinary_type", sa.String(length=32), nullable=True),
        sa.Column("interdisciplinary_claim", sa.Text(), nullable=True),
        sa.Column("interdisciplinary_confirmed_by", sa.Uuid(), nullable=True),
        sa.Column("interdisciplinary_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("interdisciplinary_remark", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "interdisciplinary_type IS NULL OR interdisciplinary_type IN "
            "('inter_dept_students', 'cross_dept_cosupervisor', 'cross_dept_adoption')",
            name=op.f("ck_team_interdisciplinary_type"),
        ),
        sa.CheckConstraint("programme IN ('mini', 'major')", name=op.f("ck_team_programme")),
        sa.CheckConstraint("status IN ('forming', 'active', 'withdrawn', 'completed')", name=op.f("ck_team_status")),
        sa.ForeignKeyConstraint(["bank_entry_id"], ["bank_entry.id"], name=op.f("fk_team_bank_entry_id_bank_entry")),
        sa.ForeignKeyConstraint(["committee_id"], ["committee.id"], name=op.f("fk_team_committee_id_committee")),
        sa.ForeignKeyConstraint(["created_by"], ["person.id"], name=op.f("fk_team_created_by_person")),
        sa.ForeignKeyConstraint(["department_id"], ["department.id"], name=op.f("fk_team_department_id_department")),
        sa.ForeignKeyConstraint(
            ["interdisciplinary_confirmed_by"], ["person.id"], name=op.f("fk_team_interdisciplinary_confirmed_by_person")
        ),
        sa.ForeignKeyConstraint(["programme_run_id"], ["programme_run.id"], name=op.f("fk_team_programme_run_id_programme_run")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team")),
        sa.UniqueConstraint("code", name=op.f("uq_team_code")),
    )
    op.create_index("ix_team_department_programme", "team", ["department_id", "programme"], unique=False)
    op.create_index("ix_team_title_trgm", "team", ["title"], unique=False, postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"})
    op.create_table(
        "team_member",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("programme", sa.String(length=8), nullable=False),
        sa.Column("role", sa.String(length=8), server_default=sa.text("'member'"), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("left_reason", sa.Text(), nullable=True),
        sa.CheckConstraint("programme IN ('mini', 'major')", name=op.f("ck_team_member_programme")),
        sa.CheckConstraint("role IN ('leader', 'member')", name=op.f("ck_team_member_role")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_team_member_person_id_person")),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_team_member_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team_member")),
    )
    op.create_index("ix_team_member_team", "team_member", ["team_id"], unique=False)
    op.create_index(
        "uq_team_member_active", "team_member", ["person_id", "programme"], unique=True, postgresql_where=sa.text("left_at IS NULL")
    )
    op.create_table(
        "team_mentor",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("role_assignment_id", sa.Uuid(), nullable=True),
        sa.Column("from_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("to_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("contribution", sa.Text(), nullable=True),
        sa.CheckConstraint("kind IN ('supervisor', 'co_supervisor')", name=op.f("ck_team_mentor_kind")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_team_mentor_person_id_person")),
        sa.ForeignKeyConstraint(
            ["role_assignment_id"], ["role_assignment.id"], name=op.f("fk_team_mentor_role_assignment_id_role_assignment")
        ),
        sa.ForeignKeyConstraint(["team_id"], ["team.id"], name=op.f("fk_team_mentor_team_id_team")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_team_mentor")),
    )
    op.create_index("ix_team_mentor_person", "team_mentor", ["person_id"], unique=False)
    op.create_index(
        "uq_team_mentor_supervisor",
        "team_mentor",
        ["team_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'supervisor' AND to_at IS NULL"),
    )
    op.create_foreign_key(op.f("fk_similarity_override_team_id_team"), "similarity_override", "team", ["team_id"], ["id"])
    grant_tables(("team", "team_member", "team_mentor"))


def downgrade() -> None:
    op.drop_constraint(op.f("fk_similarity_override_team_id_team"), "similarity_override", type_="foreignkey")
    op.drop_index("uq_team_mentor_supervisor", table_name="team_mentor", postgresql_where=sa.text("kind = 'supervisor' AND to_at IS NULL"))
    op.drop_index("ix_team_mentor_person", table_name="team_mentor")
    op.drop_table("team_mentor")
    op.drop_index("uq_team_member_active", table_name="team_member", postgresql_where=sa.text("left_at IS NULL"))
    op.drop_index("ix_team_member_team", table_name="team_member")
    op.drop_table("team_member")
    op.drop_index("ix_team_title_trgm", table_name="team", postgresql_using="gin", postgresql_ops={"title": "gin_trgm_ops"})
    op.drop_index("ix_team_department_programme", table_name="team")
    op.drop_table("team")

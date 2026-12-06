"""Foundation: academic structure, people and roles, files, imports, jobs, settings, and the append-only activity log.

Revision ID: 0001
Revises:
Create Date: 2026-12-04

Phase 1 step 3 (docs/plan/01-phase-1-foundation.md). Columns are in docs/plan/data-model.md §1, §2 and §7.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from migrations.grants import grant_schema, grant_tables

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSONB = postgresql.JSONB(astext_type=sa.Text())


def timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def upgrade() -> None:
    # Both are trusted extensions: the database owner can create them without being a superuser.
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # Academic structure -------------------------------------------------------------------------------------------------
    op.create_table(
        "department",
        sa.Column("id", sa.SmallInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_department")),
        sa.UniqueConstraint("code", name=op.f("uq_department_code")),
    )
    op.create_table(
        "academic_term",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("current", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        *timestamps(),
        sa.CheckConstraint("ends_on > starts_on", name=op.f("ck_academic_term_dates")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_academic_term")),
        sa.UniqueConstraint("name", name=op.f("uq_academic_term_name")),
    )
    op.create_index(op.f("uq_academic_term_current"), "academic_term", ["current"], unique=True, postgresql_where=sa.text("current"))
    op.create_table(
        "batch",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.SmallInteger(), nullable=False),
        sa.Column("admission_year", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("admission_year BETWEEN 2000 AND 2100", name=op.f("ck_batch_admission_year")),
        sa.ForeignKeyConstraint(["department_id"], ["department.id"], name=op.f("fk_batch_department_id_department")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_batch")),
        sa.UniqueConstraint("department_id", "admission_year", name=op.f("uq_batch_department_year")),
    )
    op.create_table(
        "section",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        *timestamps(),
        sa.ForeignKeyConstraint(["batch_id"], ["batch.id"], name=op.f("fk_section_batch_id_batch")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_section")),
        sa.UniqueConstraint("batch_id", "name", name=op.f("uq_section_batch_name")),
    )
    op.create_table(
        "committee",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.SmallInteger(), nullable=False),
        sa.Column("programme", sa.String(length=8), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("domain", sa.Text(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        *timestamps(),
        sa.CheckConstraint("kind IN ('steering', 'department_project')", name=op.f("ck_committee_kind")),
        sa.CheckConstraint("programme IN ('mini', 'major')", name=op.f("ck_committee_programme")),
        sa.ForeignKeyConstraint(["department_id"], ["department.id"], name=op.f("fk_committee_department_id_department")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_committee")),
        sa.UniqueConstraint("department_id", "programme", "name", name=op.f("uq_committee_department_programme_name")),
    )
    op.create_table(
        "programme_run",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("programme", sa.String(length=8), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("team_min", sa.SmallInteger(), nullable=False),
        sa.Column("team_max", sa.SmallInteger(), nullable=False),
        sa.Column("team_preferred", sa.SmallInteger(), nullable=True),
        sa.Column("penalty_project_on", sa.Boolean(), nullable=False),
        sa.Column("penalty_members_on", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=8), server_default=sa.text("'planned'"), nullable=False),
        *timestamps(),
        sa.CheckConstraint("programme IN ('mini', 'major')", name=op.f("ck_programme_run_programme")),
        sa.CheckConstraint("status IN ('planned', 'active', 'closed')", name=op.f("ck_programme_run_status")),
        sa.CheckConstraint("team_min >= 1 AND team_max >= team_min", name=op.f("ck_programme_run_team_size")),
        sa.CheckConstraint(
            "team_preferred IS NULL OR team_preferred BETWEEN team_min AND team_max", name=op.f("ck_programme_run_team_preferred")
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["batch.id"], name=op.f("fk_programme_run_batch_id_batch")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_programme_run")),
        sa.UniqueConstraint("programme", "batch_id", name=op.f("uq_programme_run_programme_batch")),
    )

    # People and roles ---------------------------------------------------------------------------------------------------
    op.create_table(
        "person",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("phone", sa.String(length=13), nullable=True),
        sa.Column("department_id", sa.SmallInteger(), nullable=True),
        sa.Column("roll_no", sa.String(length=32), nullable=True),
        sa.Column("employee_no", sa.String(length=32), nullable=True),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("section_id", sa.Uuid(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_version", sa.String(length=32), nullable=True),
        sa.Column("session_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("import_batch_id", sa.Uuid(), nullable=True),
        *timestamps(),
        # Compared as text: citext would make "A" = "a" true and let mixed case through.
        sa.CheckConstraint("email::text = lower(email::text) AND email::text LIKE '%%_@_%%'", name=op.f("ck_person_email")),
        sa.CheckConstraint("kind IN ('student', 'faculty', 'external')", name=op.f("ck_person_kind")),
        sa.CheckConstraint("phone IS NULL OR phone ~ '^\\+91[0-9]{10}$'", name=op.f("ck_person_phone")),
        sa.ForeignKeyConstraint(["batch_id"], ["batch.id"], name=op.f("fk_person_batch_id_batch")),
        sa.ForeignKeyConstraint(["department_id"], ["department.id"], name=op.f("fk_person_department_id_department")),
        sa.ForeignKeyConstraint(["section_id"], ["section.id"], name=op.f("fk_person_section_id_section")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_person")),
        sa.UniqueConstraint("email", name=op.f("uq_person_email")),
        sa.UniqueConstraint("employee_no", name=op.f("uq_person_employee_no")),
        sa.UniqueConstraint("roll_no", name=op.f("uq_person_roll_no")),
    )
    op.create_table(
        "role_assignment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=24), nullable=False),
        sa.Column("scope_type", sa.String(length=12), nullable=False),
        sa.Column("scope_id", sa.String(length=40), nullable=True),
        sa.Column("programme", sa.String(length=8), nullable=True),
        sa.Column("granted_by", sa.Uuid(), nullable=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoke_reason", sa.Text(), nullable=True),
        sa.CheckConstraint("(scope_type = 'university') = (scope_id IS NULL)", name=op.f("ck_role_assignment_scope_id")),
        sa.CheckConstraint("programme IS NULL OR programme IN ('mini', 'major')", name=op.f("ck_role_assignment_programme")),
        sa.CheckConstraint(
            "role IN ('super_admin', 'dean', 'dept_admin', 'project_coordinator', 'class_coordinator', 'mentor', "
            "'committee_member', 'judge', 'external_examiner')",
            name=op.f("ck_role_assignment_role"),
        ),
        sa.CheckConstraint(
            "scope_type IN ('university', 'department', 'section', 'committee', 'panel', 'team')",
            name=op.f("ck_role_assignment_scope_type"),
        ),
        sa.CheckConstraint("revoked_at IS NULL OR revoke_reason IS NOT NULL", name=op.f("ck_role_assignment_revoke_reason")),
        sa.ForeignKeyConstraint(["granted_by"], ["person.id"], name=op.f("fk_role_assignment_granted_by_person")),
        sa.ForeignKeyConstraint(["person_id"], ["person.id"], name=op.f("fk_role_assignment_person_id_person")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_role_assignment")),
    )
    op.create_index(op.f("ix_role_assignment_person_id"), "role_assignment", ["person_id"], unique=False)
    op.create_index(
        op.f("ix_role_assignment_scope"),
        "role_assignment",
        ["scope_type", "scope_id"],
        unique=False,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_index(
        op.f("uq_role_assignment_active"),
        "role_assignment",
        ["person_id", "role", "scope_type", sa.literal_column("coalesce(scope_id, '')"), sa.literal_column("coalesce(programme, '')")],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    # Files, imports, jobs, limits, settings ------------------------------------------------------------------------------
    op.create_table(
        "file",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sha256", sa.CHAR(length=64), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("mime", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["uploaded_by"], ["person.id"], name=op.f("fk_file_uploaded_by_person")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_file")),
    )
    op.create_index(op.f("ix_file_sha256"), "file", ["sha256"], unique=False)
    op.create_table(
        "import_batch",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default=sa.text("'previewed'"), nullable=False),
        sa.Column("rows_total", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("rows_ok", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("rows_error", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("errors", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('previewed', 'committed', 'undone', 'failed')", name=op.f("ck_import_batch_status")),
        sa.ForeignKeyConstraint(["created_by"], ["person.id"], name=op.f("fk_import_batch_created_by_person")),
        sa.ForeignKeyConstraint(["file_id"], ["file.id"], name=op.f("fk_import_batch_file_id_file")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_batch")),
    )
    # person and import_batch point at each other, so this key is added once both tables exist.
    op.create_foreign_key(op.f("fk_person_import_batch_id_import_batch"), "person", "import_batch", ["import_batch_id"], ["id"])
    op.create_table(
        "job",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("kind", sa.String(length=64), nullable=False),
        sa.Column("payload", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("dedupe_key", sa.Text(), nullable=True),
        sa.Column("run_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("status", sa.String(length=8), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        *timestamps(),
        sa.CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name=op.f("ck_job_status")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_job_dedupe_key")),
    )
    op.create_index(op.f("ix_job_due"), "job", ["run_at"], unique=False, postgresql_where=sa.text("status = 'queued'"))
    op.create_table(
        "rate_limit",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("key", "window_start", name=op.f("pk_rate_limit")),
    )
    op.create_table(
        "app_setting",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value", JSONB, nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["person.id"], name=op.f("fk_app_setting_updated_by_person")),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_app_setting")),
    )
    op.create_table(
        "feature_flag",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("note", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["person.id"], name=op.f("fk_feature_flag_updated_by_person")),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_feature_flag")),
    )

    # The activity log (architecture §4) ----------------------------------------------------------------------------------
    # No default on id: the chain trigger draws it from this sequence inside the lock (one number per entry, in chain order).
    op.execute("CREATE SEQUENCE audit_log_id_seq AS bigint")
    op.create_table(
        "audit_log",
        # No default (autoincrement=False stops SQLAlchemy making it a BIGSERIAL): the chain trigger sets the id.
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("actor_label", sa.Text(), nullable=False),
        sa.Column("actor_role", sa.String(length=32), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.String(length=40), nullable=True),
        sa.Column("team_id", sa.Uuid(), nullable=True),
        sa.Column("department_id", sa.SmallInteger(), nullable=True),
        sa.Column("before", JSONB, nullable=True),
        sa.Column("after", JSONB, nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("prev_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("hash", sa.CHAR(length=64), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["person.id"], name=op.f("fk_audit_log_actor_id_person")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
        sa.UniqueConstraint("hash", name=op.f("uq_audit_log_hash")),
    )
    op.create_index(op.f("ix_audit_log_actor_id"), "audit_log", ["actor_id"], unique=False)
    op.create_index(op.f("ix_audit_log_at"), "audit_log", ["at"], unique=False)
    op.create_index(op.f("ix_audit_log_department_id"), "audit_log", ["department_id"], unique=False)
    op.create_index(op.f("ix_audit_log_entity"), "audit_log", ["entity_type", "entity_id"], unique=False)
    op.create_index(op.f("ix_audit_log_team_id"), "audit_log", ["team_id"], unique=False)
    op.create_table(
        "log_anchor",
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("last_id", sa.BigInteger(), nullable=False),
        sa.Column("last_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("sent_to", sa.Text(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("date", name=op.f("pk_log_anchor")),
    )

    # The hash chain is built by the database itself, so no writer (the API, the worker, the developer console) can store
    # a wrong hash. Canonical form: PostgreSQL's jsonb text, whose key order and number format do not depend on the client.
    op.execute(
        """
        CREATE FUNCTION audit_row_hash(r audit_log) RETURNS char(64) LANGUAGE sql STABLE AS $$
            SELECT encode(sha256(convert_to(r.prev_hash || jsonb_build_object(
                'at', r.at AT TIME ZONE 'UTC',
                'actor_id', r.actor_id, 'actor_label', r.actor_label, 'actor_role', r.actor_role,
                'action', r.action, 'entity_type', r.entity_type, 'entity_id', r.entity_id,
                'team_id', r.team_id, 'department_id', r.department_id,
                'before', r.before, 'after', r.after, 'reason', r.reason,
                'ip', r.ip, 'request_id', r.request_id
            )::text, 'UTF8')), 'hex')
        $$
        """
    )
    # One writer at a time: the advisory lock is held until the inserting transaction ends, so the id, the time and the
    # previous hash are all taken in commit order. The id is drawn here, inside the lock, and any id a writer sends is
    # replaced, so ids follow the chain. Call services.audit.record as the last write of a transaction to keep the lock short.
    op.execute(
        """
        CREATE FUNCTION audit_log_chain() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_advisory_xact_lock(7366756);
            NEW.id := nextval('audit_log_id_seq');
            NEW.at := clock_timestamp();
            SELECT hash INTO NEW.prev_hash FROM audit_log ORDER BY id DESC LIMIT 1;
            NEW.prev_hash := coalesce(NEW.prev_hash, repeat('0', 64));
            NEW.hash := audit_row_hash(NEW);
            RETURN NEW;
        END
        $$
        """
    )
    op.execute("CREATE TRIGGER audit_log_chain BEFORE INSERT ON audit_log FOR EACH ROW EXECUTE FUNCTION audit_log_chain()")

    # Refuses changes for every role, the owner and superusers included. Row triggers do not fire on TRUNCATE, so a
    # statement trigger covers it.
    op.execute(
        """
        CREATE FUNCTION append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only: % is not allowed', TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END
        $$
        """
    )
    for table in ("audit_log", "log_anchor"):
        op.execute(f"CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION append_only()")
        op.execute(f"CREATE TRIGGER {table}_no_truncate BEFORE TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION append_only()")

    grant_schema()
    grant_tables(
        (
            "department",
            "academic_term",
            "batch",
            "section",
            "committee",
            "programme_run",
            "person",
            "role_assignment",
            "file",
            "import_batch",
            "job",
            "rate_limit",
            "app_setting",
            "feature_flag",
        ),
        append_only=("audit_log", "log_anchor"),
        # /api/health compares the applied migration with the one the image ships.
        read_only=("alembic_version",),
    )


def downgrade() -> None:
    # The foundation holds the activity log, which is never removed. A development database is rebuilt instead.
    raise RuntimeError("0001_foundation cannot be downgraded. Drop and recreate the development database instead.")

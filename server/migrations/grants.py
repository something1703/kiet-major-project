"""Grants for the tables a migration creates (architecture.md §5). Every migration that adds a table calls grant_tables().

The roles are created by `kpp` at install and by the test fixtures; a role that does not exist is skipped, so migrations
also run on a bare development database.
  kpp_app, kpp_console_rw  read/write on app tables; only SELECT and INSERT on append-only tables (audit_log, log_anchor)
  kpp_console_ro           SELECT only (secret columns are excluded when such tables arrive)
"""

from alembic import op

WRITE_ROLES = ("kpp_app", "kpp_console_rw")
READ_ROLES = ("kpp_console_ro",)


def _if_role_exists(role: str, statement: str) -> None:
    # Role and table names are constants from the migrations, never input.
    op.execute(f"DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN {statement}; END IF; END $$")  # noqa: S608


def grant_schema() -> None:
    for role in WRITE_ROLES + READ_ROLES:
        _if_role_exists(role, f"GRANT USAGE ON SCHEMA public TO {role}")


def grant_tables(tables: tuple[str, ...], append_only: tuple[str, ...] = (), read_only: tuple[str, ...] = ()) -> None:
    for role in WRITE_ROLES:
        if tables:
            _if_role_exists(role, f"GRANT SELECT, INSERT, UPDATE, DELETE ON {', '.join(tables)} TO {role}")
        if append_only:
            _if_role_exists(role, f"GRANT SELECT, INSERT ON {', '.join(append_only)} TO {role}")
        if read_only:
            _if_role_exists(role, f"GRANT SELECT ON {', '.join(read_only)} TO {role}")
        # Identity columns draw from sequences; USAGE allows nextval, never setval.
        _if_role_exists(role, f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}")
    for role in READ_ROLES:
        _if_role_exists(role, f"GRANT SELECT ON {', '.join(tables + append_only + read_only)} TO {role}")

# Working rules for this repository

Read `README.md` and `docs/plan/00-overview.md` before changing anything. The plan in `docs/plan/` is the source of truth;
if code and plan disagree, fix one of them in the same change and say which.

## Never break production
- Production holds four or more years of academic records. Take a backup before any change to production data, and test
  every change locally and on staging first.
- Database migrations only add: new tables, new nullable columns, new indexes. Never drop or rename in the same release
  that stops using something; remove it in a later release. CI rejects drops and renames (`deploy/check-migrations.sh`).
- Alembic: one migration per change, named `NNNN_short_name.py`, using `op.f()` for constraint names.
- No release while the scoring freeze is on (`kpp freeze status`).

## Every change is logged
- Every endpoint that changes data writes an activity-log entry in the same database transaction (`services/audit.record`).
- The activity log is append-only. Never write code that updates or deletes `audit_log` rows; the database refuses it anyway.
- Changing a team, a title, a mentor or a phase state after its first save requires a reason, stored in the log. A mark
  needs a reason once its assessor has submitted the team's sheet (before that, judges correct freely while scoring).

## Permissions
- Every check goes through `app/permissions.py` (`can(actor, action, resource)`). No role checks scattered in routers.
- A new action means a new row in `docs/plan/roles-and-permissions.md` and a new case in `tests/test_permissions.py`.
- Students see contact details only for their own team and mentor. Judges see only teams assigned to them in an open phase.

## Marks are real
- Never invent, estimate, fill in or "average in" marks for anyone. A missing mark stays missing and shows as missing.
- Marks are stored per student, per criterion, per assessor. Totals are computed, never stored by hand.
- Policy numbers (maximum marks, bands, penalties, team sizes) are settings in the database (see `policy-rules.md`), not
  constants in code.

## Code style
- Server: Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2. `ruff check .` and `ruff format --check .` must pass
  (line length 140). Tests with pytest against PostgreSQL, not SQLite, for anything touching locks, triggers or roles.
- Web: Next.js 16 static export, React 19, Tailwind v4, TypeScript strict. This Next.js has breaking changes from older
  versions: read `web/node_modules/next/dist/docs/` before using an API you have not used here. Static export means
  no dynamic route segments without `generateStaticParams`; pages take IDs from the query string (`?team=...`).
- UI copy: plain English, sentence case, say what happened and what to do next. Follow `docs/plan/ui-ux.md`.

## Secrets
- Never commit secrets, tokens, `.env` files, database dumps or student data. Test data is generated, never copied from
  production.

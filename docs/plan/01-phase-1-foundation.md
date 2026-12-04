# Phase 1 · Foundation and infrastructure

**Goal:** a live, safe base that every later phase ships on. At the end, anyone on the imported lists can sign in with
their KIET Google account at `projects.kiet.edu`, sees a home page for their role, and every change is in a
tamper-evident log. The lab server runs production and staging, updates itself from releases, and backs itself up
off-site with a tested restore.

**Estimate:** 3–4 weeks for two developers (infrastructure in parallel with the app).
**Blocked by:** I1 (DNS on Cloudflare), I2 (hostnames), I3 (outbound ports), I4 (static IP), I5 (OAuth client),
I7 (account ownership), I8 (off-site store), L1–L4 (UPS, disk, reimaging, on-site contact), C16 (student data source).
Work that does not need them starts on day 1; the server steps wait for the answers.

---

## Step 1 — Repository skeleton

Create the layout from [00-overview §5](00-overview.md#5-repository-layout). Copy these from the InnoTech26 repository
(`~/Desktop/kiet-innotech`) and adapt; do **not** copy event code (finale, meals, desk, certificates, invitations,
join codes, octonorms, schedule content).

| From InnoTech26 | To | Change |
|---|---|---|
| `server/pyproject.toml` (ruff settings) | `server/pyproject.toml` | rename project; keep ruff rules and line length 140 |
| `server/requirements.txt`, `requirements-dev.txt` | `server/` | drop `boto3`, `pymupdf`; add `openpyxl`, `pillow` (pin) |
| `server/Dockerfile` | `server/Dockerfile` | same base; non-root user; `HEALTHCHECK` |
| `server/app/db.py`, `errors.py` | `server/app/` | rename settings |
| `server/app/config.py` | `server/app/config.py` | settings from [architecture §10](architecture.md#10-configuration) |
| `server/app/auth.py` | `server/app/auth.py` | keep Google verification and `hd` check; remove outside-college and desk logins; keep the password login for external examiners behind a flag; person lookup instead of auto-creating users |
| `server/app/services/audit.py` | `server/app/services/audit.py` | extend: before/after, reason, request id, hash chain (Step 6) |
| `server/app/services/limits.py` | same | unchanged |
| `server/app/services/judge_accounts.py` | `server/app/services/external_accounts.py` | for invited external examiners (Phase 4) |
| `server/app/emails.py` | `server/app/emails/` | SMTP backend instead of SES; `log` backend for dev/staging |
| `server/app/routers/dev.py` | same | development-only sign-in, unchanged rule: registered only when `ENVIRONMENT=development` and `DEV_SIGN_IN=true` |
| `server/tests/conftest.py` | `server/tests/` | Postgres fixtures, factories for person/role/team |
| `admin-panel/components/ui/*` | `web/components/ui/` | rename tokens to the new palette ([ui-ux §2](ui-ux.md#2-visual-design)) |
| `admin-panel/lib/api/` (contract/live pattern), `lib/auth/`, `lib/use-query.ts`, `lib/use-url-params.ts`, `lib/format.ts`, `lib/excel.ts`, `lib/csv.ts` | `web/lib/` | keep patterns; drop mock/demo data |
| `deploy/check-migrations.sh` | `deploy/` | add: refuse migrations touching `audit_log` rows/trigger |
| `deploy/remote/update.sh`, `backup.sh` | `deploy/bin/kpp` | rewrite for the lab server: no SSM/S3; same steps (backup → rehearse → migrate → switch → check → rollback) |
| `deploy/compose.yml`, `deploy/Caddyfile` | `deploy/` | new services (blue/green, worker), ports on 127.0.0.1 |
| `.github/workflows/deploy.yml` (CI parts) | `.github/workflows/ci.yml` | lint/test/build jobs; no AWS |

First commit: skeleton + docs. Second: CI green on an empty app (`/api/health` and a placeholder page).

## Step 2 — Local development
- `deploy/compose.dev.yml`: Postgres 16 (`kpp_dev` for the app, `kpp_test` for pytest), API with reload, Mailpit
  (catches emails); the worker joins in step 9. The web dev server runs on the host (`make web`), where Next.js reloads
  much faster than through a Docker volume on macOS.
- `server/app/dev_seed.py`: generates departments, batches, sections, ~300 students, ~40 faculty, roles for each kind of
  user (seed is fake data only).
- Dev sign-in page lists seeded people by role, so a developer can become a student, mentor or judge in one click.
- `make dev`, `make test`, `make lint`, `make seed` in a top-level `Makefile`.

## Step 3 — Database foundation
Migration `0001_foundation`:
- Extensions `citext`, `pg_trgm`.
- Tables: `department`, `academic_term`, `batch`, `section`, `person`, `role_assignment`, `committee`, `programme_run`
  (all its columns, so Phase 2 adds none), `file`, `import_batch`, `job`, `rate_limit`, `app_setting`, `feature_flag`,
  `audit_log`, `log_anchor` (columns in [data-model](data-model.md)).
- DB roles and grants: `kpp_owner`, `kpp_app`, `kpp_console_ro`, `kpp_console_rw`, `kpp_backup`
  ([architecture §5](architecture.md#5-data-access-roles-in-postgresql)). Created by `kpp` on install; the migration
  only grants (idempotent).
- Trigger `audit_log_immutable` (raises on UPDATE/DELETE/TRUNCATE).
- Seed: departments (from C16), current academic term.

## Step 4 — Sign-in and sessions
Endpoints:
| Method | Path | Does |
|---|---|---|
| POST | `/api/auth/google` | verify ID token, `hd`, find person, issue session |
| POST | `/api/auth/refresh` | new token if `session_version` unchanged |
| POST | `/api/auth/logout` | client-side + log |
| GET | `/api/me` | person, roles with scopes, active role, consent status |
| POST | `/api/me/consent` | record DPDP consent (text versioned in `app_setting`) |

The active role is remembered in the browser (`localStorage`), not on the server: every action is checked against all
of the person's roles, so the server needs no active-role state.

Screens: sign-in page (one Google button, KIET branding, help text), "not on the list" page with the coordinator's
contact, first-sign-in consent notice, role switcher, profile page (name, roll/employee no, department, section, email,
phone — read-only, with "Something wrong? Contact your class coordinator").

## Step 5 — Permissions
- `app/permissions.py` with `can()`, `require()`, `scope_filter()`.
- Actions for Phase 1: `people.view`, `people.contacts`, `people.import`, `roles.assign`, `log.view`, `settings.edit`.
- `tests/test_permissions.py` generated from the matrix: every role × action × in-scope/out-of-scope.

## Step 6 — Activity log
- `services/audit.record(db, actor, action, entity, before=None, after=None, reason=None, team=None)`: adds the row
  in the caller's transaction, computes the hash under `pg_advisory_xact_lock`.
- FastAPI middleware sets `request_id` and client IP (`CF-Connecting-IP`).
- `GET /api/log` with filters (actor, action, entity, team, department, date range), scoped; export to Excel.
- Staff screen "Activity log": table, filters, `DiffView` for before/after, reason column.
- Nightly job `log_anchor`; command `kpp verify-log` and `GET /api/devconsole/log/verify` (Phase 5 UI).
- Tests: concurrent inserts keep a valid chain; UPDATE/DELETE as `kpp_app` fail; a tampered row is detected by verify.

## Step 7 — Imports (people)
- `ImportWizard` + `POST /api/imports/{kind}/preview` (file → parsed rows, errors per row, summary) and
  `POST /api/imports/{id}/commit`, `POST /api/imports/{id}/undo` (only if nothing references the rows yet).
- Kinds in Phase 1: `departments`, `sections`, `faculty`, `students`, `roles`.
- Excel templates generated by the API (`GET /api/imports/{kind}/template`) from the same column definitions the importer
  reads, so they cannot drift: an Instructions sheet (rules, every column with an example) and a data sheet with headers
  only (an example row there would be imported by mistake), columns formatted as text so roll numbers keep their digits.
- Rules: emails must end `@kiet.edu`; roll numbers unique; phone normalised to `+91XXXXXXXXXX` (or blank); names trimmed
  and title-cased only if all caps; duplicates inside the file and against the database reported; re-importing the same
  person **updates** (shown as "will update 12 people" in the preview), never duplicates.
- Every commit writes one `import.commit` log entry plus one entry per changed person (batched).
- Commit reads the stored file and plans again against the database as it is then: a stale preview is never applied
  blindly (409 `stale_preview`). All rows are applied in one transaction; the log entries are written after the data, so
  the log lock is held briefly.
- Undo is all or nothing: updated fields go back only if nobody changed them since; created people are removed only if
  they never signed in, acted or got a role; created sections and departments only if no role points at them. The one
  place people are removed rather than deactivated.
- Roles import covers roles given on a department or section (super admin, dean, department admin, project coordinator,
  class coordinator, judge). Mentors, committee members and panel judges get their roles with their teams, committees and
  panels in later phases.
- Measured: 3,000 students preview, commit, re-import (all "no change") and undo in about 4 seconds in total.

## Step 8 — App shells and first screens
- `web/`: `AppShell`, sign-in, consent, profile, student home (placeholder `NextActions`: "Your project details will
  appear here"), staff home per role, People (list, filters, person page with roles), Roles (assign/revoke with reason),
  Imports, Activity log, Settings (departments, terms, flags).
- As built, Settings (super admins, `settings.edit`): the release freeze (the same switch `kpp freeze` reads),
  departments (add, rename or deactivate with a reason; never deleted), academic terms (add, make current; one at a time),
  and named switches only (`bank.student_preferences`, `judging.outside_room` for C20, `geocam.student_capture` for C15),
  each changed with a note that is kept in the log.
- Design tokens and components set up as in [ui-ux](ui-ux.md); Storybook-style `/staff/_ui` page (dev only) showing every
  component and state.

## Step 9 — Jobs and email
- Worker container, `job` table processing, retries, failed-job alert.
- `EMAIL_BACKEND=smtp|log`; templates base layout; test email command (`kpp email test <address>`).
- Jobs in Phase 1: `email.send`, `log.anchor`, `cleanup` (old rate-limit windows and finished jobs; there is no session
  table to clean, sessions are tokens), `heartbeat`.
- As built: `python -m app.jobs.worker`; claims with `FOR UPDATE SKIP LOCKED`; retries after 1 min, 5 min, 30 min, 2 h, then
  `failed` and an alert email to `ALERT_EMAILS`; jobs left `running` over 15 minutes are queued again; periodic jobs carry a
  dedupe key (heartbeat per minute, nightly jobs per IST date after 00:10). The anchor is emailed inside its job (it only
  counts once it has left the server) and recorded in the log. `/api/health` reports jobs due, failed and the last
  worker heartbeat. `kpp email test` = `python -m app.cli email-test <address>`.

## Step 10 — Infrastructure (in parallel from week 1)
1. CI: `ci.yml`, `build.yml`, `promote.yml` ([deployment §5](deployment.md#5-cicd)), branch protection, `production`
   environment with reviewers, GHCR packages private, bot account + read token.
2. `deploy/compose.yml`, `compose.staging.yml`, Caddyfile(s), `bin/kpp`, systemd units/timers, `bootstrap.sh`.
3. Rehearse the whole install on a local VM (Multipass/UTM) with a test Cloudflare tunnel on a throwaway domain.
4. Install the lab server ([deployment §3](deployment.md#3-first-installation-runbook-half-a-day)), tunnel, Access
   apps, staging, production.
5. Backups (local + off-site), heartbeats, restore drill run once by hand, uptime monitor, alerts to email/Telegram.
6. Write `docs/runbook/install.md`, `update.md`, `rollback.md`, `backup-restore.md`, `rebuild.md` from what was actually
   done.

## Step 11 — Release 1.0
- Promote to production; first super admin via `kpp admin add`.
- Import departments, sections, faculty and students for the pilot department (or all, per C18).
- Coordinators sign in on staging first (training), then production.

---

## Phase 1 acceptance checklist
- [ ] A seeded student, mentor, judge, class coordinator, department admin and super admin can each sign in locally and
      see their own home.
- [ ] A non-KIET Google account and a KIET account not on the list are both refused with the right message, and logged.
- [ ] `kpp_app` cannot update or delete `audit_log` (test passes on CI against real Postgres); `kpp verify-log` passes.
- [ ] Student import of 3,000 rows previews in < 10 s, commits, re-imports as updates, and undoes.
- [ ] Permission matrix tests pass for every Phase 1 action.
- [ ] CI blocks a migration that drops a column; blocks a failing test; builds images on `main`.
- [ ] Merge to `main` reaches staging by itself within 5 minutes; promote reaches production; a deliberately broken
      release (failing health check) rolls back automatically on staging.
- [ ] Freeze switch blocks a production release.
- [ ] Backup runs nightly, off-site copy exists, restore drill into staging passes and is emailed.
- [ ] Server: only SSH open on the LAN, nothing on the internet; `kpp status` all green; reboot test (pull the plug on the
      VM rehearsal): everything comes back.
- [ ] Runbooks written and followed once by someone who did not write them.

## Risks in this phase
| Risk | Mitigation |
|---|---|
| ITSS answers late | rehearse on VM + throwaway domain; app work continues locally and on staging (staging can run on a laptop meanwhile) |
| Lab proxy blocks the tunnel | ask I3 early; cloudflared can fall back to HTTP/2 over 443 (`--protocol http2`) |
| No off-site store approved | temporary: encrypted restic to a KIET Google Drive via rclone; never run without off-site |

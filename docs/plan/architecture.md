# Architecture

## 1. Big picture

```
Browser (phone/laptop)
   │ HTTPS
   ▼
Cloudflare  ── TLS, caching of static files, DDoS, Access (staging/dev/SSH)
   │ Cloudflare Tunnel (outbound from the server, no open ports)
   ▼
KIET lab server · Ubuntu 24.04 · Docker
   cloudflared ──► caddy:8080 (prod)   ──► /            static web (student + /staff)
                                       └─► /api/*       api-blue | api-green (FastAPI, 3–4 workers)
               ──► caddy:8081 (staging) ──► same, staging stack
               ──► caddy:8082 (dev)     ──► devconsole static + /api/devconsole/*
   worker (jobs, emails, reminders)      postgres 16 (+ files volume)
   systemd timers: kpp-updater, kpp-backup, kpp-alerts, kpp-restore-drill, kpp-reboot-window
```

One public hostname (`projects.kiet.edu`) carries the student area, the staff area and the API. No CORS, one certificate,
one cookie scope. The developer console has its own hostname behind Cloudflare Access.

## 2. Authentication

Copied from InnoTech26 `server/app/auth.py` and trimmed.

1. The browser gets a Google ID token from Google Identity Services.
2. `POST /api/auth/google` verifies signature, audience (our OAuth client), expiry, `email_verified`, and **`hd == kiet.edu`**.
   A personal Gmail account that happens to use a kiet.edu address is refused (the `hd` claim proves Workspace).
3. The email must match a **person** row (imported student or faculty). Unknown KIET accounts get a friendly
   "You are not on the list yet; contact your project coordinator" page, and the attempt is logged.
4. The API issues its own HS256 session JWT (8 h for staff, 30 days for students, refreshed on use), audience `web` or
   `devconsole`. The token carries `person_id` only; roles are read from the database on each request (so a removed
   role takes effect immediately).
5. External examiners / industry mentors (if C12 says they log in): invite by email → one-time link → password set →
   session marked `amr: pwd`, limited to the assignment they were invited for and expiring at the end of the phase. Reuse
   InnoTech26 `services/judge_accounts.py` (password hashing, sealed passwords).
6. "View as" (developer and super admin): a read-only session for another person; every mutating request is refused with
   403 and the session shows a banner. Start and end are logged.

Sessions are stored in `localStorage` as in InnoTech26 and sent as `Authorization: Bearer`. Rate limits per IP
(`CF-Connecting-IP`) and per person use the `rate_limit` table (copied `services/limits.py`).

## 3. Permissions (`server/app/permissions.py`)

- A **role assignment** = (person, role, scope). Scopes: `university`, `department:<id>`, `section:<id>`,
  `team:<id>`, `panel:<id>`, `committee:<id>`. A person may hold many.
- One function decides everything: `can(actor, action, resource) -> bool`, plus `scope_filter(actor, query)` for lists,
  so a department admin's list queries are filtered at the database level.
- Routers call `require(actor, "marks.edit", mark)`; a refusal raises 403 and is **not** logged (noise), but refusals on
  sensitive actions (`devconsole.*`, `settings.*`, `marks.*` outside scope) are logged as `denied`.
- The matrix in `roles-and-permissions.md` is the specification; `tests/test_permissions.py` loops over it.

## 4. Activity log (tamper-evident)

Table `audit_log` (see data model). Written by `services/audit.record(...)` **inside the same transaction** as the
change, exactly as InnoTech26 does, extended with:

- `before` / `after` JSON for field changes (only changed fields), `reason`, `actor_role`, `ip`, `request_id`.
- **Hash chain, built by the database**: a `BEFORE INSERT` trigger (`audit_log_chain`) takes
  `pg_advisory_xact_lock(7366756)`, then sets the row's `id` (drawn inside the lock, so ids follow the chain), `at`
  (`clock_timestamp()`), `prev_hash` (the last row's hash, or 64 zeros) and
  `hash = sha256(prev_hash || jsonb_build_object(<every other column, at in UTC>)::text)` (function `audit_row_hash`).
  PostgreSQL's `jsonb` text is the canonical form, so the hash never depends on the client's JSON library, and no writer
  (API, worker, developer console) can store a wrong hash, time or id. The lock is held until the writing transaction
  ends, so `record()` is called as the **last write** of a transaction to keep that wait short. Transactions run at
  READ COMMITTED (the default), so the last hash read inside the lock is the last committed one.
- **Database enforcement**:
  - The app connects as `kpp_app`, which has `INSERT, SELECT` on `audit_log` and nothing else on it.
  - Triggers `audit_log_immutable` (row) and `audit_log_no_truncate` (statement) raise on `UPDATE`, `DELETE` and
    `TRUNCATE`, for every role. `log_anchor` is protected the same way.
  - Migrations run as `kpp_owner`; the migration check in CI refuses any migration that touches `audit_log` or
    `log_anchor` rows, or drops or disables their triggers.
  - A superuser can still switch triggers off; that is what the chain and the off-site anchors are for. `verify` finds an
    edited row, a removed row (except at the very end) and a broken link; rows removed from the end are caught by the
    anchors.
- **Anchor**: a nightly job writes `{date, last_id, last_hash}` to (a) the off-site backup store with object lock if
  available, and (b) an email to a KIET mailbox chosen by the client. `kpp verify-log` recomputes the chain and compares
  with the anchors.
- Reading: super admins see everything; department admins see their department; mentors see their teams' entries; students
  see a filtered "team timeline" (no internal notes, no IPs).

## 5. Data access roles in PostgreSQL

| Role | Used by | Rights |
|---|---|---|
| `kpp_owner` | migrations only | owns schema |
| `kpp_app` | API and worker | read/write on app tables; insert/select only on `audit_log` |
| `kpp_console_ro` | developer console, read mode | `SELECT` on all tables except `session`/secret columns; `default_transaction_read_only = on`; `statement_timeout = 10s` |
| `kpp_console_rw` | developer console, write mode | like `kpp_app`; same `audit_log` limits |
| `kpp_backup` | backups | `pg_read_all_data` |

## 6. Files (uploads)

- Stored on the server under `/srv/kpp/prod/files/<first 2 hex digits>/<sha256>`: the path depends only on the content,
  so duplicates cost nothing and a file row always finds its bytes. Written to a temporary name and renamed into place.
- `file` table holds name, size, type, sha256, uploader, created_at. Nothing is served directly by Caddy: downloads go
  through `GET /api/files/{id}` which checks permission, then streams with the right headers (`Content-Disposition`,
  `X-Content-Type-Options: nosniff`).
- Limits: 25 MB per file (Cloudflare free plan caps a request at 100 MB); allowed types per slot (PDF, PPTX, DOCX, ZIP,
  JPEG/PNG). Files are checked by magic bytes, not just extension.
- Geocam photos: original kept privately; a stamped copy (overlay with team, room, time, coordinates) shown in the UI.
  EXIF stripped from the stamped copy.
- Backed up nightly with restic (only changes are sent).

## 7. Background jobs (`server/app/jobs/`)

- `job` table: `kind, payload, run_at, attempts, status, last_error`. The worker loops: `SELECT ... FOR UPDATE SKIP
  LOCKED LIMIT 10`, runs handlers, retries with backoff (1 min, 5 min, 30 min, 2 h), then marks `failed` and alerts.
- Scheduled kinds (inserted by a tiny scheduler in the worker each minute): deadline reminders, scoring-window reminders,
  progress-sheet nudges, KPI snapshot nightly, log anchor nightly, cleanup of expired sessions.
- Event kinds (inserted by the API in the same transaction as the change, the "outbox" pattern): send email for a
  notification, generate a stamped geocam image, run an import commit.

## 8. Notifications

- `notification` rows per person (in-app bell, unread count). Email is a job created with the notification.
- Email via SMTP (Workspace SMTP relay or another provider, I6); `EMAIL_BACKEND=log` in development and staging.
- Templates in `server/app/emails/` (plain text + simple HTML), always with a link to the exact page.
- Daily digest option for mentors and admins (default on) so they do not get 40 emails a day.

## 9. Frontend

- `web/` Next.js static export served by Caddy. Two areas: `/` (students) and `/staff` (everyone else, one layout with
  a role switcher when a person holds several roles).
- Data: a typed API client (`lib/api/`) generated from the FastAPI OpenAPI schema (`openapi-typescript`), plus
  `use-query` from InnoTech26 for loading/error/reload.
- IDs in the query string (`/staff/team?id=...`) because of static export.
- Exports (Excel/PDF) in the browser as in InnoTech26 (`lib/excel.ts`, jsPDF).
- `devconsole/` is a second static app with only: SQL, data fix (write mode), view-as, flags, jobs, health, releases.

## 10. Configuration

`server/app/config.py` (pydantic-settings) reads environment variables:
`ENVIRONMENT` (development|staging|production), `APP_VERSION` (baked into the image, shown by `/api/health`),
`DATABASE_URL` (as `kpp_app`), `DATABASE_URL_OWNER` (as `kpp_owner`, read only by Alembic; falls back to `DATABASE_URL` in
development), `DATABASE_URL_CONSOLE_RO`, `DATABASE_URL_CONSOLE_RW`,
`SESSION_SECRET`, `GOOGLE_CLIENT_IDS`, `KIET_GOOGLE_DOMAIN=kiet.edu`, `PUBLIC_URL`, `FILES_DIR`, `MAX_UPLOAD_MB=25`,
`EMAIL_BACKEND`, `SMTP_*`, `DEVELOPER_EMAILS` (the developer list lives here, not in the database), `GEOFENCE_DEFAULT_*`,
`LOG_ANCHOR_EMAIL`, `ALERT_EMAILS` (failed jobs), `STUDENT_SESSION_DAYS` (30), `STAFF_SESSION_HOURS` (8), `SENTRY_DSN`
(optional), `DEV_SIGN_IN` and `CORS_ORIGINS` (development only; refused elsewhere).

## 11. Observability

- Structured JSON logs from the API (request id, person id, route, status, duration), rotated by Docker.
- `/api/health` (DB reachable, migrations at head, disk free, last backup age, job queue depth, version).
- Optional error tracking (self-hosted GlitchTip or Sentry) — decided in Phase 5.

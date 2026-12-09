# Phase 5 · Dashboards, developer console, hardening, launch

**Goal:** the University can see the KPIs the policy asks for; the technical team has a safe developer console; the
system is proven under load, secure, accessible and documented; people are trained; it goes live for everyone and is
handed over cleanly.

**Estimate:** 3 weeks, then 2 weeks of hypercare after go-live.
**Blocked by:** C17 (retention), C18 (go-live batches and date), I7 (account ownership for handover).

---

## Step 1 — KPI dashboards and reports
- Nightly job `kpi.snapshot` writes `kpi_snapshot` rows per department and batch (so trends exist and dashboards are
  fast).
- KPI tiles ([policy-rules §1.11](policy-rules.md#111-kpis-12)): projects in bank, repeated projects, interdisciplinary
  % vs 30%, progress sheets, defined outcomes, SDG mapped, assessment compliance, final documentation; plus counts of
  industry-sponsored projects, industry mentors, publications, IPR, prototypes/products, technology transfer, start-ups.
- Each tile: number, target, status (icon + word), trend line; click → the list of teams behind it (e.g. the teams
  without a progress review in 2 weeks).
- Views: University (super admin), department (department admin), section (class coordinator).
- Reports (PDF + Excel): department project report per semester; University annual review pack (§13): bank quality,
  allocation, duplication, interdisciplinary participation, industry engagement, progress, assessment effectiveness,
  outcomes, feedback summary.
- SDG chart (projects per SDG), outcomes by kind, interdisciplinary by department — charts follow the dataviz rules
  (one axis, fixed category colours, labels, table view).

## Step 2 — Feedback (policy §13)
- Feedback form for students, mentors, judges, coordinators (rating 1–5, what worked, what to improve), opened at the end
  of each phase; industry feedback by link for invited externals.
- Super admin feedback page with filters and export (pattern from InnoTech26 `FeedbackView`).

## Step 3 — Developer console (`devconsole/`, `projects-dev.kiet.edu`)
Access: Cloudflare Access (developer emails) **and** `DEVELOPER_EMAILS` in config **and** KIET Google sign-in. Session
expires after 1 hour.

| Tool | Behaviour |
|---|---|
| SQL (read) | runs as `kpp_console_ro` in a read-only transaction, `statement_timeout 10s`, 5,000-row cap, results grid, export CSV/Excel, history, saved snippets; queries logged in `devconsole_query` |
| Data fix (write) | runs as `kpp_console_rw`; reason required; the statement runs in a transaction, the console shows affected row count and up to 50 changed rows (via `RETURNING *` or a before/after select), then **Commit** or **Cancel**; on commit one `audit_log` entry with the SQL, reason, row count; `audit_log` cannot be touched (grants + trigger); statements touching `audit_log`, `role_assignment` for super admins, or DDL are refused by a parser check |
| View as | read-only session as any person (banner, all writes refused), start/end logged |
| Jobs | queue depth, failed jobs with errors, retry/cancel (logged) |
| Flags | feature flags on/off with note (logged) |
| Health | versions (prod/staging), colours, container health, disk, DB size per table, last backups, restore-drill result, tunnel state, token expiry |
| Releases | release history from the log, current/previous, freeze state (read only; actions stay on `kpp` and GitHub) |
| Log verification | runs the hash-chain verify, shows anchors and any mismatch |

### As built (steps 1–3)
- **KPIs** (`services/kpis.py`, `/staff/kpi`): seven tiles (approved bank, repeated, interdisciplinary, progress up to
  date, outcome defined, SDG mapped, final documentation) with target, status and a 30-day trend from `kpi_snapshot`
  (nightly `kpi.snapshot` job); engagement counts beside them; each tile drills down to the teams behind it. University
  and department views through `kpi.view`. **Not built yet:** section view, PDF/Excel reports, the annual review pack,
  SDG/outcome charts, "assessment compliance" tile.
- **Insights** (`services/insights.py`, `GET /api/insights`, `/staff/insights`; added 2026-12-07 at the project owner's
  request for graphs and charts): the same reach as KPIs (`kpi.view`; University view for super admins, otherwise the
  reader's department). Stat tiles (students in a team, teams working, teams without a supervisor, events in the next 30
  days) and charts: teams by status per department (University) or programme (department); share of active students in a
  forming or active team per department or batch; Project Bank ideas by status; each working team's latest proposal by
  status; mentor load (working teams per current mentor); published events per month with attendance; activity-log
  entries per day over 30 days (only for readers who also have `log.view` in that scope); and, in the University view,
  every KPI for every department as a shaded grid. All counts are of the records as they are when the page loads; nothing
  is stored, estimated or filled in. Charts are plain HTML (`components/charts/Charts.tsx`) in a validated colour-blind-
  safe order, each with hover/focus readouts and a "Show table" view. Test: `tests/test_insights.py`.
- **Home dashboard** (`GET /api/insights/overview`, `components/insights/Overview.tsx`; added 2026-12-09 at the project
  owner's request): the staff home page shows the University (super admin) or the reader's department (Dean, department
  admin, project coordinator with a department role) at a glance, below "Waiting for you", with the same reach as
  Insights (`kpi.view`). Tiles: students (share in a team), faculty, teams working (Major and Mini), departments or
  batches (with sections and runs), mentors, judges, registration waiting, events in the next 30 days; each opens its
  page. Charts: assessment progress per opened phase (teams with a submitted sheet, with marks started, not started;
  judges, panels, marks entered, present and absent), people by department, placement, teams by department and by
  programme, staff by role, team projects (from a Project Bank idea, the team's own title, no title yet), Project Bank
  ideas by status with drafts counted (an empty bank says so and points to the bank and Imports), proposals, mentor
  load, events by month; then the next published events. The activity log is not on the home page (owner's request,
  same day); it stays on Insights and Activity log. The assessment figures are counts of rows, never
  marks, and appear only for phases whose unpublished marks the reader may see (`marks.view_unpublished`). Read only.
  Test: `tests/test_insights.py`.
- **Feedback** (`services/feedback.py`): one answer per person per phase (rating, what worked, what to improve), student
  and staff forms, super-admin page with filters and CSV. **Not built yet:** industry feedback by link.
- **Developer console** (`services/console.py`, `/console`): a one-hour console session (audience `devconsole`) exchanged
  from a developer's web session; `DEVELOPER_EMAILS` and, in production, the Cloudflare Access email header must match.
  Read runs as `kpp_console_ro` (read-only transaction, 10 s, 5,000 rows); data fix runs as `kpp_console_rw` with a
  reason, preview (rolled back, row count, 50 rows), then commit with a token bound to the exact SQL, reason and count;
  the commit is refused if the row count changed, and its log entry is in the same transaction. Several statements, DDL,
  anything naming the activity log, its anchors or system catalogues, and any write naming `role_assignment` are refused
  before running. Jobs (counts, failed jobs, retry/give up with reason), table sizes, log-chain verification. Queries
  are logged in `audit_log` (`console.query`), not a separate `devconsole_query` table. **Not built yet:** view-as,
  CSV/Excel export, history and snippets, flag editing in the console, releases view, versions/backup/tunnel health.

## Step 4 — Performance and load
- k6 scripts: (a) 2,000 students opening results within 10 minutes of publish; (b) 300 judges saving a mark every 10 s
  for 30 minutes; (c) 500 uploads of 10 MB over an hour; (d) admin lists of 10,000 people.
- Run on staging on the lab server (same hardware). Targets: p95 < 500 ms, no errors, CPU < 70%, memory within limits.
- Fixes as needed: indexes (check `pg_stat_statements`), query shapes, Cloudflare caching for static assets, worker
  count, Postgres settings.

### As built (step 4)
`load/` holds the four k6 scenarios and how to run them; `python -m app.load_fixture` builds the data on staging (never
production) through the running API, so teams, panels, phases and publishing go through the real checks and the log.
Each scenario's requests were replayed once against a local API. **Not done yet:** the runs themselves on the lab server
(waits on ITSS) and any fixes they show.

## Step 5 — Security review
- Checklist based on OWASP ASVS level 2: authentication (Google `hd`, session expiry, refresh, logout), access control
  (matrix tests + fuzzing student endpoints for other teams' IDs), input validation, file uploads (type by magic bytes,
  size, no execution, downloads with `nosniff` and attachment disposition), SQL (ORM only; console isolated), secrets,
  logging (no tokens or phone numbers in app logs), rate limits, error messages.
- Headers via Caddy: HSTS, CSP (self + Google Identity Services), `X-Frame-Options DENY`, `Referrer-Policy`,
  `Permissions-Policy` (camera and geolocation only on the scoring/capture pages).
- Dependency audit (`pip-audit`, `npm audit`), Dependabot weekly PRs, container image scanning in CI (Trivy).
- Optional malware scan of uploads (ClamAV container) if the client wants it.
- Server: SSH keys only, ufw check, nothing listening publicly (`ss -tulpn` review), automatic security updates verified.
- Privacy (DPDP): consent text approved by KIET, contact-view logging, data retention per C17, export/delete process for a
  person's data on request (with academic-record exceptions per KIET).

### As built (step 5)
The review and its status per item are in [`docs/security-review.md`](../security-review.md). Fixed during it: geocam was
blocked by `Permissions-Policy` in production; sign-out did not end the session; non-Latin file names broke downloads;
Next.js upgraded to 16.5.0 for its advisories. Added: HSTS, `pip-audit` and `npm audit` in CI, Dependabot, an
access-control sweep test. Deviation: `Permissions-Policy` allows camera and location for the whole origin, not only
the scoring page, because in-app navigation keeps the first page's policy. **Not done yet:** Trivy image scan, CSP
without `'unsafe-inline'` scripts, rate limits beyond sign-in, ClamAV (optional), and the KIET items (consent text,
retention, server checks).

## Step 6 — Accessibility and UX polish
- axe checks in Playwright on every page (no serious violations), manual keyboard and screen-reader pass (NVDA/VoiceOver)
  on student home, team, results, judge scoring.
- Test on low-end Android phones on campus Wi-Fi; fix layout and speed issues.
- Dark mode for the staff area if time allows. Help pages per role (short, with screenshots) at `/help`.

### As built (step 6, part)
Help pages at `/help/` (students, linked from the header) and `/staff/help/` (staff menu): short numbered steps per
topic from `web/lib/help.ts`, the acting role's topics first. Written from what the code does; a rule change updates
them in the same commit. **Not done yet:** screenshots in the help pages, the axe checks in Playwright, the manual
screen-reader pass, low-end phone testing, staff dark mode.

## Step 7 — Disaster-recovery rehearsal
- On a spare machine: fresh Ubuntu → `bootstrap.sh` → `kpp restore-prod --from <latest off-site>` on a test tunnel →
  verify counts, sign-in, results. Time it; target ≈ 2 hours. Record it for the handover.

## Step 8 — Training and rollout
- Training sessions (on staging with realistic fake data): super admins and department admins (settings, imports,
  allocation, phases, publishing); coordinators and class coordinators; mentors (proposal review, progress sheet, notes,
  marking); judges (10-minute phone scoring walkthrough + printed one-pager); students (2-minute video + help page).
- Pilot: one department and one batch for the first real cycle (per C18), daily check-ins with coordinators.
- Full rollout: remaining departments imported; announcement email from KIET.
- Hypercare (2 weeks): daily review of errors, slow queries, support requests; fixes through the normal release path.

## Step 9 — Handover
- Repository, GHCR packages, Cloudflare account and tunnel, Google OAuth client, SMTP, off-site store — all KIET-owned
  with the development team as members (I7).
- `docs/runbook/` final: install, update, rollback, freeze, backup/restore, rebuild, rotate secrets, add a department,
  start a new academic year, archive a graduated batch.
- Secrets in KIET's password manager; bot token expiry recorded; recorded DR rehearsal; list of scheduled jobs and
  timers; support contacts.
- New academic year procedure: create term, import new batch, create programme runs, phases from templates.
- Archive procedure (per C17): graduated batches read-only; exports to PDF/Excel for KIET records.

---

## Phase 5 acceptance checklist
- [ ] KPI dashboards at University, department and section level match hand-counted samples.
- [ ] Annual review pack generated from real data.
- [ ] Developer console: read queries work and are logged; write mode needs a reason, previews, commits with a log entry;
      any attempt to change `audit_log` fails; `kpp verify-log` clean.
- [ ] Load targets met on the lab server.
- [ ] Security checklist complete, no high findings open; headers in place; scans clean.
- [ ] Accessibility: no serious axe violations; manual pass done.
- [ ] DR rehearsal done within target, recorded.
- [ ] Training delivered; pilot cycle completed; go-live announced.
- [ ] Handover list signed off by KIET.

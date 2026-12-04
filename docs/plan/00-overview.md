# 00 · Overview

## 1. What we are building

A web portal that runs KIET's B.Tech project work from idea to final marks, exactly as the two policies describe:

- **Mini Project** (Semester 6, 3 credits, 150 marks): teams of 2–3, guided by a domain **steering committee**, assessed
  in CA1 (75) and CA2 (75), marks given to each student individually.
- **Major / Capstone Project** (Semesters 5–8, 9 credits): a central **Project Bank**, allocation in Semester 5,
  proposal, continuous monitoring by a supervisor, assessments of 50 + 50 + 150 (Phase I, 250) and 100 in Semester 8
  (Phase II, outcome-based), penalties for changing project, KPIs reviewed by the University.

Plus the client's own requirements (the list they sent):

- KIET Google sign-in only; name, department, roll number and allocation shown everywhere
- team members, title, mentor and judge on one page, with emails and phones of every student and the mentor
- in-house project notes; notifications for upcoming scoring; class coordinators
- scores shown to students with the mentor's and judges' reasons; reject remarks shown to every member
- no team changes from the student side, admins can; changes to members or title deduct marks (switch for super admin)
- geocam snapshot during the presentation
- total score, time of scoring, admin and mentor assignment, room allocation, activity logs
- role dashboards for super admin, admins, mentors, judges, class coordinators and students; data import
- a developer dashboard with full query access that cannot damage the logs

## 2. Who uses it

| Person | How many (estimate, confirm with C16 and C18) | Main device | What they come for |
|---|---|---|---|
| Student | thousands per batch | Phone | My team, my deadlines, my marks and remarks |
| Mentor (supervisor, co-supervisor, steering committee) | hundreds | Laptop, phone | My teams' progress, notes, proposals, my marks to give |
| Judge (panel member, external examiner) | hundreds per assessment | Phone or tablet in the room | Score the teams in my room |
| Class coordinator | one per section | Laptop | Who in my section is behind |
| Department admin / project coordinator | a few per department | Laptop | Bank, allocation, rooms, panels, change requests, imports |
| Super admin | a few | Laptop | Everything, settings, publishing |
| Developer | 2–3 | Laptop | Data fixes, health, releases |

## 3. Decisions already made

| Decision | Choice | Why |
|---|---|---|
| Codebase | New repository, copying InnoTech26's foundation (auth, activity log, scoped admins, judging, imports, release scripts, UI kit) | Tested code; but InnoTech was a 3-day event and this runs for 4+ years per batch, so the domain model is new |
| Marks | Per student, per criterion, per assessor | Mini policy: "marks awarded individually"; Major assesses individual contribution every phase |
| Teams | One team per programme; a student can be in one Mini and one Major team at once | Both run in Semesters 5–6 |
| Policy numbers | Settings in the database (rubrics, phases, penalties, team sizes) | Policies change; the Mini policy already has gaps the client must fill |
| Student team changes | Students can only request; the change is applied after approvals | Matches both the client list and Major §7.3 |
| Frontends | One Next.js static-export app (`web/`) with student and staff areas; a separate small app for the developer console (`devconsole/`) | One hostname, no CORS; the developer console stays on its own protected hostname |
| Hosting | KIET lab server, Ubuntu 24.04, Docker, Cloudflare Tunnel, Caddy | Client condition |
| Updates | Pull-based: CI publishes images to GitHub's registry; the server pulls with a read-only token | No inbound ports, no write credential on the server |
| Activity log | Append-only, enforced by the database, hash-chained, fingerprint copied off the box daily | "Logs cannot be harmed", even by developers |

## 4. Stack

| Part | Technology | Version (pin, same as InnoTech26 unless noted) |
|---|---|---|
| API | Python, FastAPI, Uvicorn | Python 3.12, fastapi 0.141.1, uvicorn 0.54.0 |
| Data | PostgreSQL, SQLAlchemy, Alembic, psycopg | postgres 16, sqlalchemy 2.1.1, alembic 1.20.0, psycopg 3.3.6 |
| Validation | Pydantic, pydantic-settings | 2.13.5, 2.15.0 |
| Auth | Google Identity Services ID token → our own HS256 session JWT | pyjwt 2.15.1, cryptography 50.0.1 |
| Excel import | openpyxl (new) | latest stable at start, then pinned |
| Images | Pillow (new) for the geocam overlay and stripping EXIF | latest stable at start, then pinned |
| Jobs | Worker container polling a `jobs` table with `FOR UPDATE SKIP LOCKED` (no Redis) | — |
| Web | Next.js static export, React, Tailwind CSS, TypeScript, lucide-react | next 16.3.6, react 19.2.8, tailwind 4 |
| Exports | jsPDF + jspdf-autotable (PDF), write-excel-file (Excel) in the browser | as in InnoTech26 |
| Web server | Caddy 2 (serves static sites, proxies `/api`) | pinned |
| Tunnel | cloudflared (Cloudflare Tunnel) | pinned |
| Backups | pg_dump + restic (encrypted, deduplicated) + rclone for off-site | pinned |
| CI/CD | GitHub Actions → GitHub Container Registry (GHCR) | — |
| Tests | pytest (API), Playwright (end to end), k6 (load) | — |

## 5. Repository layout

```
kiet-project-portal/
├─ README.md, CLAUDE.md
├─ docs/
│  ├─ plan/                  this plan
│  ├─ reference/             the policies and the client PDF
│  └─ runbook/               written in Phase 1 and 5: install, update, rollback, restore, rebuild
├─ server/                   FastAPI
│  ├─ app/
│  │  ├─ main.py, config.py, db.py, errors.py, auth.py, permissions.py
│  │  ├─ models/             one file per area: people.py, academics.py, bank.py, teams.py, assessment.py, ...
│  │  ├─ schemas/            request and response models per area
│  │  ├─ routers/            auth, me, students, staff, bank, teams, proposals, progress, submissions,
│  │  │                      assessment, judge, results, notifications, imports, settings, devconsole, health
│  │  ├─ services/           the logic; routers stay thin
│  │  ├─ policy/             marks maths, penalties, bands, outcome scoring (pure functions, heavily tested)
│  │  ├─ jobs/               worker loop and job handlers (emails, reminders, backups heartbeat, KPI snapshots)
│  │  └─ emails/             templates
│  ├─ migrations/            Alembic
│  └─ tests/
├─ web/                      Next.js: student area at /, staff area at /staff
│  ├─ app/(student)/ ...     home, team, submissions, scores, requests, notifications, profile
│  ├─ app/staff/ ...         dashboards per role, bank, teams, allocation, rooms, assessment, imports, settings, log
│  ├─ components/ui/         design system (copied from InnoTech26, extended)
│  └─ lib/                   api client, auth, formatting, excel/pdf exports
├─ devconsole/               small Next.js app for projects-dev host
├─ deploy/
│  ├─ compose.yml            production stack (db, api-blue, api-green, worker, caddy)
│  ├─ compose.staging.yml    staging stack
│  ├─ caddy/Caddyfile
│  ├─ bin/kpp                the server command (status, update, rollback, freeze, backup, restore-staging)
│  ├─ systemd/               timers: updater, backups, alerts, restore drill, reboot window
│  ├─ bootstrap.sh           first-time server setup
│  └─ check-migrations.sh    copied from InnoTech26
└─ .github/workflows/        ci.yml, build.yml, promote.yml
```

## 6. How the phases fit together

Each phase is a vertical slice: database, API, screens, tests, and a release to production. Phase 1 puts the server,
staging, backups and the release pipeline in place first, so every later phase ships through the same safe path.

```
Phase 1 ─ Foundation & infrastructure ─────────────► live: sign-in, people, roles, log, imports
Phase 2 ─ Bank, teams, allocation, change requests ─► live: departments allocate projects
Phase 3 ─ Proposals, progress, notes, submissions ──► live: mentoring runs in the portal
Phase 4 ─ Assessment and results ──────────────────► live: first assessment window
Phase 5 ─ KPIs, developer console, hardening, launch ► handover
```

Order matters for the academic calendar: the first real use is whatever comes first for the starting batch (Mini topic
submission before Semester 5 end-semester exams, or Major allocation in Semester 5). Confirm with C18 and, if needed,
pull the matching part of Phase 2 or 3 forward.

## 7. Glossary

| Term | Meaning here |
|---|---|
| Programme | Mini or Major |
| Batch | Students admitted in one year, in one department |
| Phase | One assessment window: Major Sem 5, Sem 6, Sem 7, Sem 8; Mini CA1, CA2 |
| Component | Part of a phase marked by one kind of assessor: presentation (panel) or supervisor |
| Criterion | One line of a rubric, e.g. "Technology stack and justification, 15" |
| Assessor | A judge, mentor or external examiner who gives marks |
| Mentor | Supervisor or co-supervisor (Major); steering committee member (Mini) |
| Bank entry | One approved project in the Project Bank |
| Change request | A student request to change project, title or members, with its approvals |
| Freeze | A switch that blocks releases (and planned reboots) during scoring |

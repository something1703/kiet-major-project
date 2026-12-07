# KIET Major & Mini Project Portal

One portal for KIET Deemed to be University's B.Tech **Mini Projects** (Semester 6) and **Major / Capstone Projects**
(Semesters 5 to 8), built to the two policies in `docs/reference/`. KIET Google accounts only. Hosted on a 24×7 Ubuntu
server in a KIET lab, published on a KIET subdomain through a Cloudflare Tunnel.

The code follows the plan in `docs/plan/`: Phases 1 to 4 are built, Phase 5 is in progress (KPIs, feedback, developer
console, load-test scripts, security review and help pages are done), department events and the schedule
([06](docs/plan/06-events-and-schedule.md)) and student registration, team requests and messages
([07](docs/plan/07-registration-and-messages.md)) were added on top. Each plan file ends with an "As built" note saying what
exists and what does not yet.

Run it locally: `make install`, `make dev` (database, API, worker, Mailpit in Docker), `make seed`, then `make web`.
`make check` runs what CI runs.

## Read in this order

| # | File | What it gives you |
|---|---|---|
| 1 | [docs/plan/00-overview.md](docs/plan/00-overview.md) | What we are building, for whom, the decisions already made, the stack, the repo layout |
| 2 | [docs/plan/policy-rules.md](docs/plan/policy-rules.md) | Every rule from both policies turned into numbers and settings the code must follow |
| 3 | [docs/plan/architecture.md](docs/plan/architecture.md) | How the system fits together: auth, permissions, activity log, files, jobs, notifications |
| 4 | [docs/plan/data-model.md](docs/plan/data-model.md) | Every table, its columns and constraints |
| 5 | [docs/plan/roles-and-permissions.md](docs/plan/roles-and-permissions.md) | Who can see and do what, as a matrix the tests check |
| 6 | [docs/plan/ui-ux.md](docs/plan/ui-ux.md) | Design system, screens for every role, wireframes, states, accessibility |
| 7 | [docs/plan/deployment.md](docs/plan/deployment.md) | Lab server setup, Cloudflare Tunnel, CI/CD, updates, rollback, backups, recovery |
| 8 | [docs/plan/01-phase-1-foundation.md](docs/plan/01-phase-1-foundation.md) | Phase 1: repo, sign-in, roles, activity log, imports, server live with staging and backups |
| 9 | [docs/plan/02-phase-2-bank-teams-allocation.md](docs/plan/02-phase-2-bank-teams-allocation.md) | Phase 2: Project Bank, teams, allocation, change requests and penalties |
| 10 | [docs/plan/03-phase-3-mentoring-monitoring.md](docs/plan/03-phase-3-mentoring-monitoring.md) | Phase 3: proposals, progress sheet, notes, submissions, notifications |
| 11 | [docs/plan/04-phase-4-assessment-results.md](docs/plan/04-phase-4-assessment-results.md) | Phase 4: rubrics, rooms and panels, scoring, geocam, rejection, publishing, Sem 8 outcomes |
| 12 | [docs/plan/05-phase-5-dashboards-devconsole-launch.md](docs/plan/05-phase-5-dashboards-devconsole-launch.md) | Phase 5: KPIs, reports, developer console, hardening, load test, training, go-live, handover |
| 13 | [docs/plan/06-events-and-schedule.md](docs/plan/06-events-and-schedule.md) | Department events: presentations, reviews, workshops; who is told, and the student schedule |
| 14 | [docs/plan/07-registration-and-messages.md](docs/plan/07-registration-and-messages.md) | Student self-registration, team requests, registration windows and tracking, messages, result downloads |
| 14 | [docs/plan/open-questions.md](docs/plan/open-questions.md) | What KIET, ITSS and the lab must answer, and which phase each answer blocks |

`CLAUDE.md` holds the working rules for anyone (or any AI assistant) writing code here.

## Reference documents

- `docs/reference/Major-Project-Policy-BTech-Final-Year.pdf`: the Major Project Policy (19 pages)
- `docs/reference/Mini-Project-Policy-2026-27.pdf`: the Mini Project guidelines, Session 2026-27 onwards (7 pages)
- `docs/reference/KIET-Project-Portal-Plan-v1.0.pdf`: the plan as sent to the client, with the questions for KIET, ITSS and the lab

## The five phases at a glance

| Phase | Name | Ends with |
|---|---|---|
| 1 | Foundation and infrastructure | Anyone with a KIET account can sign in on `projects.kiet.edu`; people and roles are imported; every change is in a tamper-evident log; updates, staging and backups run on the lab server |
| 2 | Project Bank, teams, allocation | Departments fill and review the bank; teams are formed and allocated; change requests run through their approvals with penalties |
| 3 | Mentoring and monitoring | Proposals approved; mentors keep progress sheets and notes; students submit work; notifications go out |
| 4 | Assessment and results | Phases open and close; judges and mentors score each student; geocam photos; rejections; marks published to students |
| 5 | Dashboards, developer console, launch | KPI dashboards and reports; developer console; load and security tests; training; go-live; handover |

Each phase ships to production. Nothing waits for the end.

## Starting to code (day 1)

1. Create a private GitHub repository under a KIET-owned organisation (see open question I7), named `kiet-project-portal`.
2. Move this folder into it (`git init`, first commit with the docs).
3. Follow [Phase 1, step 1](docs/plan/01-phase-1-foundation.md#step-1--repository-skeleton): it lists exactly which files to copy
   from the InnoTech26 repository (`~/Desktop/kiet-innotech`) and what to change in each.
4. Send the questions in [open-questions.md](docs/plan/open-questions.md) to KIET, ITSS and the lab on the same day:
   question I1 (is kiet.edu's DNS on Cloudflare?) decides how the site is published.

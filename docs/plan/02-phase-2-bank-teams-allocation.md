# Phase 2 · Project Bank, teams, allocation, change requests

**Goal:** departments run the start of the project cycle in the portal. The Project Bank is filled and reviewed,
Mini committees publish their problem pools, teams are formed and allocated with mentors, students see their team with
contacts, and any change after allocation goes through the four-step approval with automatic penalties. Notifications
(in-app and email) start here.

**Estimate:** 3 weeks.
**Blocked by:** C1 (Mini and Major both), C3 (Major team size), C7 (penalty base and member changes), C8 (competent
authority), C11 (Mini → Major extension), C12 (external mentors), C16 (data source).

---

## Step 1 — Programme runs and settings
- Settings screens (super admin): Programme runs per batch (Mini/Major, team min/max/preferred, penalty switches),
  Penalty rules (seeded 5/10/15), Committees (Mini: department, domain, members).
- Migrations, one per change (CLAUDE.md): `0002_project_bank` (`bank_entry`, `bank_tag`, `similarity_override`, and the
  setting `bank.similarity_threshold` = 0.6), then the teams, preferences, change-request, penalty and notification
  tables in their own migrations as their steps arrive. (`programme_run` and `committee` already exist from
  `0001_foundation`.)

As built (step 1):
- Migration `0003_penalty_rules`: `penalty_rule` seeded 5/10/15 for project, title and members in Semesters 5-7 (no
  row = no penalty, e.g. Semester 8). Programme runs and committees already existed.
- `/staff/programmes/`: programme runs per batch (team sizes, penalty switches, status; changes need a reason) and the
  penalty table, both read by staff and changed by super admins (`settings.rubrics`, `penalties.switch`). The semester a
  batch is in follows the academic year (July starts an odd semester).
- `/staff/committees/` and `/staff/committee/?id=`: committees (`committees.edit`: super admin, Dean, department admin),
  members as `committee_member` roles on the committee, and a steering committee's problem pool.
- Policy values (Settings → Policy numbers and dates): `bank.similarity_threshold`, `mini.topic_deadline`; later phases
  add theirs to `services/settings.VALUES`.

## Step 2 — Project Bank
API:
| Method | Path | Does |
|---|---|---|
| GET | `/api/bank` | list with filters (programme, department, status, source, category, domain, SDG, tag, interdisciplinary, free text) |
| POST | `/api/bank` | create draft (faculty, coordinator, admin; student for student-proposed) |
| PATCH | `/api/bank/{id}` | edit draft / returned entry |
| POST | `/api/bank/{id}/submit` | to review; runs similarity check |
| POST | `/api/bank/{id}/review` | approve / return / reject with remark (department reviewer; Mini student topics → Dean approval step) |
| POST | `/api/bank/{id}/retire` | no longer offered (kept for history and repeat checks) |
| GET | `/api/bank/similar?title=` | trigram matches across all entries and team titles of earlier batches |
| POST | `/api/imports/bank/preview` + commit | bulk import (TBI/CRPC lists, existing department lists) |

Rules:
- All 14 policy fields; required: title, department, source, category, problem statement, domain, expected outcome,
  SDGs or "Not applicable".
- Outside sources (TBI, CRPC, alumni, consultancy) start in `in_review` and must be technically reviewed by the
  department (§6).
- Similarity ≥ 0.6 shows the matches; submitting anyway needs a reason → `similarity_override`.
- `max_teams` per entry (default 1).

As built (step 2):
- Codes are `BANK-<department code>-<nnnn>`, numbered per department under a lock on the department row.
- Tags (§6.10 identification) are derived from source, category, interdisciplinary and SDGs on every save.
- The repeat check compares the title with every earlier entry that is not a draft (pg_trgm `%` with the setting
  `bank.similarity_threshold`). The proposer sends a similar title with a justification of at least 30 characters
  (`similarity_reason`); approving it needs `bank.override_similarity` and records one `similarity_override` row per
  match. Committee members review but do not override.
- Returning or rejecting needs a remark of at least 10 characters. A change by anyone but the proposer of a draft or
  returned entry needs a reason (logged). Rejected and retired entries are not edited.
- Mini student topics: recommended first, then approved by the Dean (roles-and-permissions §3).
- Screens: staff `/staff/bank/` (all entries, "waiting for your review", yours), `/staff/bank/entry/?id=`,
  `/staff/bank/edit/[?id=]`; students `/bank/` ("Project ideas": their proposals, and the catalogue behind the switch),
  with the same entry and form pages. The form warns about similar titles as the proposer types; sending asks for the
  justification only when the server finds a match. Expert faculty are chosen with `GET /api/bank/faculty?q=` (names and
  departments only). Only the proposer sends an entry for review.
- Bank import (`/api/imports/bank/preview` + commit, Staff → Imports): reviewers in the department (`bank.review`)
  import; each import kind now names its own permission. Rows enter review (outside sources to technical review) or,
  marked Approved, as approved by the importer. A title already in the department's bank is skipped, so lists can be
  re-imported. Similar titles, in the bank or higher up in the file (pg_trgm's measure, computed the same way in Python),
  need a justification; approved repeats need `bank.override_similarity` and record their exceptions. Undo removes the
  ideas nobody has reviewed or changed.
- Still to do: team titles of earlier batches in the repeat check, once teams exist (step 4).

Screens: Bank list (cards on phone, table on desktop), entry page, create/edit form in sections, review queue for
reviewers, similarity panel, import wizard. Students see approved entries of their programme as a catalogue (if the
department lets teams state preferences).

## Step 3 — Mini: committees, problem pool, student topics
As built: a Mini entry names its steering committee before it is sent; students list their own department's committees
in the form. Student topics are refused after `mini.topic_deadline`. The committee recommends, the Dean approves (step
2). The outcome notification arrives with step 8.
- Committee pages: members, domains, their pool (bank entries with `programme = mini`, `committee`).
- Student topic proposal (Mini): a team or student submits a topic before the deadline (setting: "before Semester 5
  end-semester exams"); goes to the committee, then **Dean approval** step; outcome notified.
- Committee members see their teams later as "mentor" in every mentor screen.

## Step 4 — Teams and formation
- Teams are created by admins/coordinators (form or **import teams sheet**: roll numbers per team, title, bank code,
  mentor email). Students cannot create or change teams themselves: they may *ask* for a team in a team-registration
  window, and a coordinator's approval creates it through the same checks ([07 §3](07-registration-and-messages.md)).
- Checks: each student in one active team per programme; size within limits; Mini team of 3 requires
  `size_exception_reason`; members from the same admission year. Students from other departments may join (the
  interdepartmental type of §6.7): the team belongs to its **owning department** (`team.department`, whose run, phases,
  team code and KPI credit it uses). The owning department is the **team leader's** (C25, answered 2026-12-07): the
  leader is a student of the team's department. Without a chosen leader, the first student of the department leads; if
  the leader leaves, the next leader is from the department; if a member change leaves no student of the department for
  a moment, the next one added leads.
- Team code format: `MJ<yy>-<DEPT>-<nnn>` / `MN<yy>-<DEPT>-<nnn>`.
- Interdisciplinary: type derived automatically for multi-department teams; claimed for co-supervisor/adoption types;
  confirmed by the coordinator with a remark.

API: `GET/POST /api/teams`, `GET/PATCH /api/teams/{id}` (admin), `POST /api/teams/{id}/members` (admin, reason after
allocation), `POST /api/teams/{id}/mentors`, `POST /api/teams/{id}/interdisciplinary/confirm`.

Added 12 Dec 2026, once every student of a batch was in a team and "Add a student" found nobody:
- `POST /api/teams/{id}/members` with `move: true` takes a student out of their current team of the same run and into
  this one, with one reason logged on both. A team's only student is not moved; withdraw that team first.
  `GET /api/teams/eligible?include_teamed=true` lists those students with their `team_code`.
- `POST /api/people/students` (`people.import`, so super admin and department admin) adds one student missing from the
  imported sheets: name, KIET email, section, optional roll number and phone, reason. The same checks as an import row.
- A full team says so instead of hiding "Add a student".

## Step 5 — Allocation
- Allocation board ([ui-ux §5.6](ui-ux.md#56-department-admin-allocation-board)): assign approved bank entries to teams;
  capacity, similarity, size and department checks inline.
- Optional preferences: teams rank up to N entries (`bank_preference`); "suggest allocation" proposes a matching by rank
  then first-come, the coordinator confirms (nothing is applied automatically).
- Bulk allocation import (team code → bank code → supervisor email).
- On allocation: team status `active`, notification to members and mentor, log entry.
- Mentor assignment: supervisor required for Major; co-supervisor optional (contribution text for the interdisciplinary
  rule); Mini teams map to a committee.

## Step 6 — Team page v1 and contacts
- Student "My team": project, code, status, members and mentor `ContactCard`s (email, phone, tap to call/mail), bank
  entry details, interdisciplinary and SDG badges, room (empty until Phase 4).
- Staff team page: same plus admin actions (edit, members, mentors, allocation, change history).
- Contact views logged (`contact_viewed`, once per viewer per team per day).
- Class coordinator "My section" grid v1: students × (Mini team, Major team, mentor, status).

## Step 7 — Change requests and penalties
Student flow ([ui-ux §5.7](ui-ux.md#57-change-request-student-and-approvers)):
| Method | Path | Does |
|---|---|---|
| POST | `/api/teams/{id}/change-requests` | student of the team: kind (`project`·`title`·`members`·`mentor`), new values, reason ≥ 30 characters |
| POST | `/api/change-requests/{id}/withdraw` | requester, while pending |
| POST | `/api/change-requests/{id}/steps/{n}` | approver of step n: recommend/approve/reject + remark |
| POST | `/api/change-requests/{id}/apply` | admin after final approval: applies the change in one transaction |
| POST | `/api/penalties/{id}/waive` | super admin / competent authority, reason |

Rules:
- Steps (Major, §7.3): 1 student justification (the request itself) → 2 supervisor recommendation → 3 project
  coordinator/HOD recommendation → 4 competent authority approval. Mini: committee → coordinator (setting).
- Penalty computed at final approval from the semester of the batch at that date and `penalty_rule`; shown to the student
  **before** they submit and to every approver.
- Penalty created only if the switch for that kind is on; exemption possible at step 4 with a reason.
- Apply = the actual change (new title, new bank entry, member swap, mentor swap) + `penalty` row + log entries + team
  timeline entry + notifications to all members (old and new) and mentors.
- Admins can also change teams directly (no request) with a reason, recorded as "admin-initiated". Policy §7.3 penalises
  only changes **requested by students**, so a direct change carries no penalty unless the admin marks it as made at the
  students' request (then the same rule applies when the switch is on). Default until C22 is answered.

## Step 8 — Notifications (foundation)
- `notification` table, bell with unread count, list page, mark read; email via the job queue.
- Phase 2 events: allocated, team changed, change request needs your decision / decided, bank entry reviewed, topic
  approved/returned.
- Admin daily digest (one email per day with pending decisions) instead of an email per item.

---

As built (steps 4-6, 8):
- Migrations `0004_teams` (team, team_member with one live team per student per programme, team_mentor with one
  supervisor at a time; similarity_override's team key) and `0005_notifications` (the job id is kept without a foreign
  key: the worker clears finished jobs after 30 days).
- Mentors get a `mentor` role on the team; ending or replacing them revokes it. Class coordinators see their sections'
  teams; mentors and committee members their own (`teams.view`). Contacts on the team page: the team itself, and staff
  with `people.contacts` on it; views logged once per viewer per team per day.
- Teams import (form, allocate, assign in one sheet; re-import skips exact teams; undo while untouched).
- Notifications: team formed, member added or removed, mentor assigned, project allocated, bank decisions to the
  proposer, recommended Mini topics to the department's Deans. Each also queues an email. The person who made the change
  is not notified. Change requests (step 7) add theirs.
- Students can read the bank idea allocated to their own team.
- Change requests (step 7): migration `0006_change_requests`; the chain is Major supervisor → coordinator or HOD →
  `change_request.final_approver_role` (default Dean), Mini committee → `change_request.mini_final_role` (default
  coordinator), both policy values. Only the supervisor (not a co-supervisor) decides step 2; requesters never decide.
  One open request per kind per team. Students may name a new project by its bank code. The penalty is fixed at the
  final approval from the semester that day; the final approver may exempt it (`penalties.waive`). The coordinator
  applies the change through the team service in one transaction, creating the penalty row. Team page section
  "Change requests" (ask, steps, decide, apply, withdraw, penalties and waiving); `/staff/change-requests/` lists what
  waits for the reader. Direct admin changes stay penalty-free (C22 default).
- Preferences (migration `0007_bank_preferences`, setting `bank.max_preferences` = 5, action `teams.preferences`): while
  `bank.student_preferences` is on, a team ranks approved ideas of its department and programme on its page; the
  allocation board suggests, first come first served, each team's best-ranked idea with room; the coordinator accepts each.

## Tests
- Bank: required fields, similarity warning and override, outside-source review gate, retire.
- Teams: one team per programme per student (DB constraint), size limits, Mini size exception.
- Allocation: capacity, conflicts, notifications created in the same transaction.
- Change requests: full four-step path; reject at each step; withdraw; penalty per semester; switch off → no penalty;
  exemption; apply is atomic (failure leaves nothing half-done); member swap respects one-team rule.
- Permissions for every new action (matrix).
- Playwright: coordinator creates bank entry → reviewer approves → allocation → student sees team and contacts →
  student requests title change → four approvals → applied → penalty line visible to the team.

## Phase 2 acceptance checklist
- [ ] A department fills its bank (form and import), reviews outside-source entries, and sees similarity warnings.
- [ ] Mini committees and pools exist; a student topic goes through committee and Dean approval.
- [ ] Teams are imported and allocated; every student sees their team, mentor and contacts on a phone.
- [ ] A change request runs end to end with the right penalty (and none when switched off).
- [ ] Notifications arrive in-app and by email (digest for admins).
- [ ] All changes appear in the activity log with reasons; matrix tests pass; released to production through staging.

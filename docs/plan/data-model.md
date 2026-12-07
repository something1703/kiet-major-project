# Data model

PostgreSQL 16. Primary keys are UUID v7 (time-ordered) unless noted. Every table has `created_at timestamptz default now()`;
tables that change also have `updated_at`. Emails are stored lower-case with a `citext` column. Extensions: `citext`,
`pg_trgm`. **Phase** = the phase in which the table is first created.

Conventions: `→` foreign key; `?` nullable; `[]` Postgres array; `{}` JSONB.

## 1. Academic structure and people (Phase 1)

| Table | Columns | Notes |
|---|---|---|
| `department` | id (smallint), code (unique, e.g. `IT`, `CSE-CS`), name, active | seeded; renames are logged |
| `academic_term` | id, name (`2026-27 Odd`), starts_on, ends_on, current (bool) | one `current` at a time |
| `batch` | id, department → department, admission_year, name | e.g. `IT 2024` |
| `section` | id, batch → batch, name | class coordinator = role on this scope |
| `person` | id, kind (`student`·`faculty`·`external`), email (citext unique), name, phone?, department → department?, roll_no? (unique), employee_no? (unique), batch → batch?, section → section?, active, consent_at?, consent_version? (the consent text version accepted), session_version (int), import_batch → import_batch? | one row per human |
| `role_assignment` | id, person → person, role, scope_type (`university`·`department`·`section`·`committee`·`panel`·`team`), scope_id? (text: department ids are smallint, the rest UUIDs; no FK because the target table depends on scope_type), programme? (`mini`·`major`; null = both), granted_by → person?, granted_at, revoked_at?, revoke_reason? | active = `revoked_at is null`; one active row per (person, role, scope, programme); `scope_id` null only for `university`; `granted_by` null = `system` (first super admin) |
| `external_account` | person → person (pk), password_hash, invited_by → person, invite_token_hash?, invite_expires_at?, access_expires_at, last_login_at? | only if C12 needs external logins |
| `committee` | id, department → department, programme (`mini`·`major`), kind (`steering`·`department_project`), domain?, name | Mini domain steering committees, and the Major Department Project Committee that approves student-proposed bank entries (§6.6); members via `role_assignment` |

Roles: `super_admin`, `dean`, `dept_admin`, `project_coordinator`, `class_coordinator`, `mentor`, `committee_member`,
`judge`, `external_examiner`, `student` (implicit from `person.kind`). Developers come from config, not this table.
`dean` is department-scoped: Major §11.2 "Deans of Departments", the Mini "Dean's approval" of student topics and Dean
nomination of assessors, and the default competent authority for change requests (C8).

## 2. Programmes, phases and rubrics (`programme_run` in Phase 1, `phase` in Phase 3, the rest in Phase 4)

| Table | Columns | Notes |
|---|---|---|
| `programme_run` | id, programme (`mini`·`major`), batch → batch, name, team_min, team_max, team_preferred?, penalty_project_on, penalty_members_on, status (`planned`·`active`·`closed`) | one per programme per batch; created whole in Phase 1 so Phase 2 adds no columns to it |
| `phase_template` | id, programme, code, name, version, definition {} (components, criteria, max marks, bands), active | seeded from policy-rules; a phase is created from a template, then edited (Phase 4) |
| `phase` | id, programme_run → programme_run, code (`major_s5`·`major_s6`·`major_s7`·`major_s8`·`mini_ca1`·`mini_ca2`), name, opens_at?, closes_at?, state (`draft`·`open`·`closed`·`published`), aggregation (`average`·`median`·`sum_scaled`), published_at?, published_by? | state changes logged with reason; created in Phase 3 because submission slots belong to a phase |
| `component` | id, phase → phase, name, assessor_kind (`panel`·`supervisor`·`external`), max_marks, sort | e.g. Presentation 30, Supervisor 20 |
| `criterion` | id, component → component, title, description?, max_marks (numeric 5,2), sort, per_student (bool, default true) | |
| `band` | id, criterion → criterion, level (`excellent`·`good`·`average`·`poor`), min, max, description | guidance shown to assessors |
| `penalty_rule` | id, programme (`major`), semester, percent, applies_to (`project`·`title`·`members`) | seeded 5/10/15; created in Phase 2 |
| `outcome_rule` | id, kind, status, marks?, max_marks?, judged (bool) | seeded from the Sem 8 table |

## 3. Project Bank (Phase 2)

| Table | Columns | Notes |
|---|---|---|
| `bank_entry` | id, code (unique, `BANK-IT-0012`), programme (`major`·`mini`), title, department → department, source, category, problem_statement, domain, required_skills text[], expert_faculty uuid[], industry_mentor {name, org, email, phone}?, interdisciplinary (bool), participating_departments smallint[], sdgs smallint[], sdg_not_applicable (bool), expected_outcomes text[], committee → committee? (Mini pool), status (`draft`·`submitted`·`in_review`·`returned`·`approved`·`rejected`·`retired`), proposed_by → person?, external_source?, recommended_by → person?, recommended_at? (Mini student topics: the committee's step before the Dean's), review_remark?, reviewed_by?, reviewed_at?, similarity_reason? (the proposer's §15.2 justification), max_teams (default 1) | GIN trigram index on `title` |
| `bank_tag` | bank_entry → bank_entry, tag | pk (entry, tag) |
| `similarity_override` | id, bank_entry → bank_entry? / team → team?, matched_title, matched_ref, score, reason, approved_by | the "no repeats" exceptions |

## 4. Teams, allocation, change requests (Phase 2)

| Table | Columns | Notes |
|---|---|---|
| `team` | id, code (unique, `MJ26-IT-014`), programme_run → programme_run (the owning department's run), department → department (owning department: code, phases, events, KPI credit; always the leader's department, C25), programme (copy, for indexes), title, bank_entry → bank_entry?, committee → committee?, status (`forming`·`active`·`withdrawn`·`completed`), size_exception_reason?, interdisciplinary_type?, interdisciplinary_confirmed_by?, interdisciplinary_confirmed_at? | |
| `team_member` | id, team → team, person → person, programme (copy), role (`leader`·`member`; the one leader is a student of the team's department, checked by `services/teams.choose_leader`), joined_at, left_at?, left_reason? | partial unique index: one active row per (person, programme) |
| `team_mentor` | id, team → team, person → person, kind (`supervisor`·`co_supervisor`), from_at, to_at?, contribution? | co-supervisor contribution for §6.7 |
| `bank_preference` | team → team, bank_entry → bank_entry, rank | if the department lets teams choose |
| `change_request` | id, team → team, kind (`project`·`title`·`members`·`mentor`), payload {}, reason, requested_by → person, status (`pending`·`approved`·`rejected`·`applied`·`withdrawn`), semester_at_decision?, penalty_percent?, exempted (bool), exemption_reason?, applied_by?, applied_at? | students create, admins apply |
| `change_request_step` | id, request → change_request, step_no, required_role, decided_by?, decision? (`recommend`·`approve`·`reject`), remark?, decided_at? | the four-step chain |
| `penalty` | id, team → team, person → person? (null = whole team), change_request → change_request?, percent, base (`major_phase1`), active, waived_by?, waived_reason? | shown as its own line in results |

## 5. Mentoring and monitoring (Phase 3)

| Table | Columns | Notes |
|---|---|---|
| `proposal` | id, team → team, version, sections {}, status (`draft`·`submitted`·`returned`·`supervisor_approved`·`approved`·`rejected`), submitted_by?, submitted_at? | `sections` validated against `proposal_template` |
| `proposal_template` | id, programme, version, schema {} | from Annexure I (C4) |
| `proposal_review` | id, proposal → proposal, step (`supervisor`·`department`), decided_by, decision (`approve`·`return`·`reject`), remark, decided_at | return/reject need a remark |
| `progress_entry` | id, team → team, review_date, present uuid[], work_reviewed, progress, guidance, targets, action_on_previous, remarks, next_review_date?, author → person | edits keep history in `audit_log` |
| `note` | id, team → team, author → person, body, visibility (`staff`·`team`), pinned, deleted_at? | soft delete only |
| `file` | id, sha256, name, mime, size_bytes, uploaded_by → person | content on disk; created in Phase 1 (imports) |
| `submission_slot` | id, phase → phase, kind (`report`·`presentation`·`code`·`demo_video`·`moodle_link`·`outcome_evidence`·`other`), title, required, accepts (`file`·`url`·`both`), allowed_types text[], due_at?, late_allowed | per phase |
| `submission` | id, slot → submission_slot, team → team, version, file → file?, url?, note?, submitted_by → person, submitted_at, late (bool), status (`submitted`·`accepted`·`returned`·`rejected`), review_remark?, reviewed_by?, reviewed_at? | new version = new row |

## 6. Assessment and results (Phase 4)

| Table | Columns | Notes |
|---|---|---|
| `room` | id, building, name, capacity?, geofence → geofence? | |
| `geofence` | id, name, lat, lng, radius_m, active | campus or building |
| `panel` | id, phase → phase, room → room, name, starts_at? | |
| `panel_judge` | panel → panel, person → person, is_chair | also creates a `judge` role on `panel:<id>` |
| `panel_slot` | id, panel → panel, team → team, starts_at?, sort | |
| `attendance` | phase → phase, person → person, team → team, status (`present`·`absent`·`unmarked`), marked_by, marked_at | three-state as InnoTech26 |
| `mark` | id, criterion → criterion, team → team, student → person, assessor → person, value numeric(5,2), created_at, updated_at, version | unique (criterion, student, assessor); check 0 ≤ value ≤ max (trigger) |
| `mark_revision` | id, mark → mark, old_value, new_value, reason, changed_by → person, entered_for → person? (paper sheet keyed in for a judge), changed_at | every change after the assessor submitted the team's sheet |
| `assessor_remark` | id, phase → phase, component → component, team → team, student → person?, assessor → person, remark | required before an assessor submits |
| `assessor_sheet` | phase → phase, team → team, assessor → person, submitted_at?, locked (bool) | judge "submits" a team; later edits need a reason |
| `rejection` | id, team → team, target_kind (`phase`·`proposal`·`submission`·`change_request`·`outcome`), target_id, remark, rejected_by → person, rejected_at, resubmit_until? | shown to every member, permanent |
| `outcome` | id, team → team, kind, status, title, venue_or_number?, url?, evidence → file?, claimed_by → person, verified_by?, verified_at?, marks? | Sem 8 |
| `geo_snapshot` | id, team → team, phase → phase, panel → panel?, taken_by → person, client_time, server_time, lat?, lng?, accuracy_m?, distance_m?, inside (bool?), original → file, stamped → file?, flags text[] | `flags`: `outside_fence`, `low_accuracy`, `no_location`, `clock_skew` |
| `published_result` | id, phase → phase, student → person, team → team, breakdown {}, total, complete, published_at, version | frozen copy shown to students; republish = new version |

## 7. Platform (Phase 1, some in 2 and 5)

| Table | Columns | Phase |
|---|---|---|
| `audit_log` | id (bigint, drawn by the chain trigger from `audit_log_id_seq`: one per entry, in chain order), at, actor → person?, actor_label, actor_role?, action, entity_type, entity_id? (text), team_id? (no FK: `team` comes in Phase 2 and the log never changes shape for it), department_id?, before {}?, after {}?, reason?, ip?, request_id?, prev_hash, hash (unique) | 1 |
| `log_anchor` | date (pk), last_id, last_hash, sent_to, sent_at | 1 |
| `rate_limit` | key, window_start, count | 1 |
| `import_batch` | id, kind, file → file, status (`previewed`·`committed`·`undone`·`failed`), rows_total, rows_ok, rows_error, errors {}, created_by, committed_at?, undone_at? | 1 |
| `job` | id (bigint), kind, payload {}, dedupe_key? (unique: a retried or repeated event never queues the same job twice), run_at, attempts, status (`queued`·`running`·`done`·`failed`), last_error?, locked_at? | 1 |
| `app_setting` | key (pk), value {}, updated_by, updated_at | 1 |
| `feature_flag` | key (pk), enabled, note, updated_by, updated_at | 1 |
| `notification` | id, person → person, kind, title, body, link, idempotency_key (unique: no duplicate on job retry), created_at, read_at?, email_job → job? | 2 |
| `kpi_snapshot` | date, department_id, batch_id, data {} | 5 |
| `feedback` | id, person → person?, role, rating (1–5), liked, improve, created_at | 5 |
| `event` | id, department → department? (empty: University-wide), programme?, batch → batch?, phase → phase? (a presentation's phase), kind (`presentation`·`review`·`submission`·`workshop`·`orientation`·`meeting`·`other`), title, description, starts_at, ends_at? (after starts_at), room → room?, venue, link? (https), notify_staff, status (`draft`·`published`·`cancelled`), version (raised by each change people are told about), published_at?, published_by?, cancelled_at?, cancel_reason?, created_by?, created_at, updated_at; max_marks? (a marked event's total), marks_released_at?, marks_released_by? | [06](06-events-and-schedule.md), migrations `0014_events`, `0015_event_assessment` |
| `event_criterion` | id, event → event, title, max_marks (> 0), sort. A marked event's criteria add up to its max_marks | [06 §7](06-events-and-schedule.md), `0015_event_assessment` |
| `event_assessor` | event → event, person → person (key: both), added_by?, added_at | [06 §7](06-events-and-schedule.md), `0015_event_assessment` |
| `event_attendance` | event → event, person → person (key: both), status (`present`·`absent`), marked_by?, marked_at | [06 §7](06-events-and-schedule.md), `0015_event_assessment` |
| `event_mark` | id, event → event, criterion → event_criterion, student → person, assessor → person, value (0 to the criterion's max, checked by trigger `event_mark_guard`), created_at, updated_at; unique (criterion, student, assessor) | [06 §7](06-events-and-schedule.md), `0015_event_assessment` |
| `event_remark` | event → event, student → person, assessor → person (key: all three), text | [06 §7](06-events-and-schedule.md), `0015_event_assessment` |
| `registration_window` | id, programme_run → programme_run, kind (`account`·`team`), opens_at, closes_at (after opens_at), note, created_by?, created_at; unique (run, kind) | [07 §1](07-registration-and-messages.md), `0016_registration` |
| `student_registration` | id, email (citext, unique, lower case), google_name, name, roll_no, phone? (+91 and 10 digits), department → department, batch → batch, section → section?, status (`pending`·`approved`·`rejected`), submitted_at, decided_by?, decided_at?, decision_reason?, person → person? (set on approval) | [07 §2](07-registration-and-messages.md), `0016_registration` |
| `team_request` | id, programme_run → programme_run, leader → person, title, size_exception_reason?, status (`open`·`submitted`·`approved`·`rejected`·`withdrawn`), submitted_at?, decided_by?, decided_at?, decision_reason?, team → team? (set on approval), created_at; one live (open or submitted) request per leader per run (partial unique index) | [07 §3](07-registration-and-messages.md), `0017_team_requests` |
| `team_request_member` | request → team_request, person → person (key: both), status (`invited`·`accepted`·`declined`; the leader is `accepted`), responded_at? | [07 §3](07-registration-and-messages.md), `0017_team_requests` |
| `broadcast` | id, sent_by → person, department → department?, audience {}, audience_label, title, body, link?, recipients, created_at | [07 §5](07-registration-and-messages.md), `0018_broadcasts` |
| `devconsole_query` | id, person → person, mode (`read`·`write`), sql, reason?, rows, duration_ms, status, at | 5 |

## 8. Integrity rules enforced by the database

- One active team per person per programme (partial unique index on `team_member`).
- Team size within `programme_run.team_min..team_max` (checked in the service; a team of 3 in Mini needs
  `size_exception_reason`).
- `mark.value` between 0 and the criterion's max (trigger, because the max lives in another table).
- Marks only while the phase is `open`, or by a super admin with a reason (service check plus trigger on `phase.state`).
- `audit_log` immutable (trigger + grants), see architecture §4.
- Deleting is rare: people, teams and bank entries are deactivated or retired, never deleted, so history stays whole.
  The one exception is undoing an import, which removes the people it added while they are still unused (Phase 1 step 7).

# Phase 4 · Assessment and results

**Goal:** every assessment in both policies runs in the portal: Major Sem 5, Sem 6, Sem 7 (Phase I) and Sem 8
(Phase II, outcome-based); Mini CA1 and CA2. Rooms, panels and slots are planned; judges and mentors mark each student
per criterion with remarks; a geocam photo proves the presentation; rejections are recorded; marks are locked and
published; students see their marks with reasons; penalties apply. Nothing is ever filled in for a missing mark.

**Estimate:** 4 weeks.
**Blocked by:** C2 (per-student for every criterion), C5 (students see per-judge or averaged), C6 (mentor editing
judges' marks), C9 (Sem 8 outcome rules), C10 (missing bands / criterion split), C12 (external examiners), C15 (geocam
who/where). Defaults in [policy-rules](policy-rules.md) let the work start.

---

## Step 1 — Rubric and phase settings
- Migrations `0009_rubrics`, `0010_marking`, `0011_results` (numbered per change; planned as one `0004_assessment`): `phase_template`, `component`, `criterion`, `band`, `outcome_rule`, `room`, `geofence`,
  `panel`, `panel_judge`, `panel_slot`, `attendance`, `mark`, `mark_revision`, `assessor_remark`, `assessor_sheet`,
  `outcome`, `geo_snapshot`, `published_result` (`phase` exists since `0003_mentoring`); trigger for `mark.value` range; trigger blocking marks unless the phase is `open` (super admin path
  passes a session flag with a logged reason).
- Seed phase templates from [policy-rules](policy-rules.md): `major_s5` (30 + 20), `major_s6` (30 + 20), `major_s7`
  (100 + 50), `major_s8` (report 20, presentation 20, outcome 60), `mini_ca1` (5 × 15), `mini_ca2` (20, 10, 10, 5, 5, 25),
  bands for Mini, outcome rules for Sem 8.
- Super admin settings UI: create a phase for a programme run from a template; edit criteria, max marks, bands;
  aggregation (average/median/sum-scaled); a check that components add up to the phase total; **locked once any mark
  exists** (changing a rubric after marking needs a new version and a reason).

## Step 2 — Rooms, panels, slots, judges
- Rooms (building, name, capacity, geofence) — import or form.
- Panels per phase: room, judges (KIET faculty via role; external examiners via invite), chair.
- Slots: teams in order with times; "auto-fill" splits teams of a department/section across panels evenly (reuse the
  InnoTech26 `split_evenly` idea), never mixing programmes in one slot list unless chosen.
- Conflicts flagged: a judge in two rooms at the same time; a judge who is the team's supervisor (excluded from that
  team's panel marks by default, setting); a student with two presentations at the same time (Mini and Major).
- Notifications: slot set/changed → team and judges; "scoring opens tomorrow" → judges.
- External examiner invite (if C12 says yes): email with one-time link → set password → access to assigned teams in that
  phase only, expiring at phase close (reuse InnoTech26 sealed-password approach for printed logins if needed).

## Step 3 — Phase state machine
```
draft ──open──► open ──close──► closed ──publish──► published
  ▲               │ ▲              │                   │
  └──(super admin, reason)─────────┴──reopen (reason)──┘ (republish = new version)
```
- Open: judges and mentors can mark; students see "Presentation on <date>, Room …".
- Close: marking stops; incomplete marks listed; super admin can still edit with a reason.
- Publish: snapshot into `published_result` (frozen breakdown per student) → students notified.
- Freeze for releases is switched on automatically while any phase is `open` (setting; lifting it needs a reason).

## Step 4 — Judge and mentor marking
- Judge home: today's panels, teams in slot order, status chips, progress "7 of 12 teams submitted".
- Team scoring screen ([ui-ux §5.3](ui-ux.md#53-judge-scoring-phone-or-tablet)): attendance per student (three-state),
  `RubricSheet` (criteria × students, "apply to all members", band hints, running totals), team remark required, optional
  per-student remark, photo status, **Submit team**.
- Mentor marking: supervisor component for their teams in the same `RubricSheet`, with access to the progress sheet and
  submissions side by side.
- Saving: each cell `PUT /api/marks` (criterion, student, value) → upsert with optimistic version; unsaved values kept in
  `localStorage`; conflict (another tab) shows both values.
- After **Submit team**, edits need a reason (`mark_revision` history + log).
- Absent student: no marks entered, shown as "Absent" (never zero unless the rubric says so; client decides) — marks are
  not invented.
- Offline/paper fallback: printable judging sheet per panel (copy the InnoTech26 `judging-sheets.ts` layout, adapted to
  per-student columns) and a coordinator screen to key in paper marks on behalf of a judge, recorded as "entered by X for
  judge Y" with a reason.

API: `GET /api/judge/panels`, `GET /api/judge/teams/{id}?phase=`, `PUT /api/marks`, `PUT /api/remarks`,
`PUT /api/attendance`, `POST /api/sheets/{phase}/{team}/submit`, `POST /api/marks/{id}/revise` (reason).

## Step 5 — Geocam
- `CameraCapture` ([ui-ux §5.4](ui-ux.md#54-geocam-capture)): `getUserMedia({ video: { facingMode: "environment" } })`,
  capture to canvas → JPEG (max 1600 px, quality 0.8); `navigator.geolocation.getCurrentPosition` with
  `enableHighAccuracy`, 15 s timeout; client time sent.
- Server (`POST /api/snapshots`): stores the original; records server time, lat/lng, accuracy, distance to the room's
  geofence (haversine), `inside`, flags (`outside_fence`, `low_accuracy` > 100 m, `no_location`, `clock_skew` > 5 min);
  job `snapshot.stamp` creates the stamped copy with Pillow (bar at the bottom: team code, room, phase, IST time,
  coordinates ± accuracy, taker), EXIF stripped.
- Required per team per phase (setting); "Submit team" warns if missing. Coordinators see a gallery per panel with
  flags; flags never block marks, they are for review.
- Who takes it: judge by default; student-team capture behind a setting (C15).

## Step 6 — Rejection at assessment
- A judge/mentor/coordinator can reject a team's phase attempt (e.g. no working demo, plagiarism suspected) with a
  required remark → `rejection` (target `phase`) → every member notified and bannered; result shows "Rejected — remark".
- Re-presentation: coordinator can schedule a new slot (marks from the new attempt replace; old marks kept in history).

## Step 7 — Results
- Calculation in `app/policy/marks.py` ([policy-rules §4](policy-rules.md#4-how-marks-are-calculated-apppolicymarkspy)):
  per criterion aggregation across assessors, components, phase totals, Phase I total minus penalties, Phase II with
  outcome capped at 60. Pure functions, tested against hand-made cases from both policies.
- Marking progress dashboard (coordinator/super admin): per phase, panel, judge — complete / partial / missing; one
  click to the gaps; export.
- Publish review screen ([ui-ux §5.8](ui-ux.md#58-super-admin-phase-control)): counts, incomplete students (resolve or
  confirm "publish as incomplete" — shown to them as "awaiting marks"), sample student view, type the phase name.
- Student results ([ui-ux §5.9](ui-ux.md#59-results-student)): per phase total, each component and criterion, assessor
  role and time, remarks, penalties, "how calculated"; per-judge vs averaged per C5. Downloadable result PDF.
- Staff results: per team / section / department tables, sort and filter, Excel export (one row per student, columns
  per criterion), PDF score sheets.
- Republish after corrections: new `published_result` version; students see "updated on <date>" and the change is
  logged with reason.

## Step 8 — Semester 8 outcomes (Phase II)
- Team claims outcomes: kind, status, title, venue/patent number/URL, evidence file.
- Mentor/coordinator verifies (or returns with remark); outcome marks from `outcome_rule`, or assessor judgement 0–60
  for product/start-up with a remark.
- Highest single outcome counts (cap 60) per C9; others listed for KPIs.
- Report 20 and presentation 20 marked like other components; external examiner component if C12.

## Step 9 — Mini specifics
- CA1 by MSE-1 and CA2 near MSE-2 as phases with the exact rubrics; committee members as assessors; live demo required
  (checkbox "working demo shown" on the sheet — if unticked, a remark is required).
- Source code link and report must be submitted before CA2 marking opens for that team (warning, setting to enforce).

---

## Tests
- Marks maths: every policy table reproduced; average/median; absent students; incomplete; penalties 5/10/15; Sem 8 cap
  and multi-outcome rule; rounding to 2 decimals consistently.
- Gates: no marks outside open phase; judge outside panel → 403; students cannot see unpublished marks via any endpoint
  (fuzz every student-visible endpoint).
- Concurrency: two judges on the same team; one judge in two tabs; 300 judges saving at once (Phase 5 load test).
- Geocam: flags computed correctly; stamped image produced; EXIF removed; large/invalid images rejected.
- Publish: snapshot stable after later edits; republish versioning; notifications once.
- Playwright: full assessment day — coordinator sets panels → phase open → judge marks on a phone with photo → submits →
  mentor marks → close → publish → student sees marks and remarks.

## Phase 4 acceptance checklist
- [ ] All six phase templates exist and add up to the policy totals; Mini bands shown to assessors.
- [ ] Rooms, panels, slots planned with conflict checks; judges and externals notified.
- [ ] A mock assessment day on staging with real coordinators: 3 panels, 30 teams, phone marking, photos, a rejection,
      a paper-sheet entry, close, publish.
- [ ] Students see published marks with component, remark, assessor role and time; never before publishing.
- [ ] Penalties and Sem 8 outcomes computed per the rules; every number reproducible ("how calculated").
- [ ] Every mark change after submit has a reason in the log.
- [ ] Freeze on during the open phase; released to production through staging.

---

## As built
- Rubric templates (`0009_rubrics`) add up to the policy totals: 50, 50, 150, Sem 8 40 + outcome 60, Mini 75 and 75;
  Mini bands from §2.2, proportional where missing. A phase takes its rubric from the template; criteria are editable
  (title, maximum, with a reason) until the first mark exists.
- `mark_guard` (database trigger, `0010_marking`): a mark outside 0 to the criterion's maximum, or any mark while the
  phase is not open, is refused unless a super admin's correction sets `kpp.mark_override` (with a logged reason).
- Phase states: open and close by the department admin (`phase.open_close`), reopen by a super admin with a reason,
  publish by a super admin typing the phase name. The automatic release freeze while a phase is open is not built yet.
- Panels: judges get a `judge` role on the panel (that is what lets them mark and photograph its teams); slots are
  ordered; auto-fill spreads unplaced teams evenly; a judge who mentors a team on their panel was reported as a conflict (until 11 Dec 2026: now they mark it as judge and guide)
  and gives no panel marks for it (their marks are left out of the required count). Clash checks between rooms, judges
  and times are warnings on the plan ([07 §6](07-registration-and-messages.md)).
- Marking: `/staff/judge/` and `/staff/score/?phase=&team=` (attendance, per-cell saves with versions, apply to all
  members, band hints, team remark, Mini demo question, geocam, Submit team); supervisors open the same screen from the
  team page. After submitting, every change needs a reason (mark_revision + log). The paper-sheet entry screen for
  coordinators is not built yet.
- A super admin marks where nobody else has (12 Dec 2026), from the same sheet: an absent student or the guide's part
  when the guide gave none (the guide's mark counts first, never averaged with theirs), and a judges' part where not
  every panel judge has marked (their one mark stands in for the judges who gave none, averaged with the judges' marks
  that exist, and is set aside once every judge has marked). Where a mark already counts, saving changes it with a
  reason (`marks.correct`); where every judge has marked, they change one judge's mark on the team's marks page.
- The team's own guide marks it only as its guide (12 Dec 2026, owner's request: guide and judge marks were colliding).
  Their sheet holds the guide's part for the students who presented and every part for those absent or on leave, and
  nothing of the judges' part, even when the guide is a super admin or a judge on another panel; only a guide who sits
  on the team's own panel also gives the judges' part, kept apart. A judges'-part mark a guide gave their own team
  before this (a super admin guide had to, to submit) is kept but never stands in for a judge. The guide's own part is
  logged with their mentor role. The sheet says at the top which hat the reader wears ("as its guide", "as a judge",
  or both), each part is labelled Guide's part, Judges' part or Absent students only; Marking (formerly Judging)
  opens on a count per job, and the staff home lists "teams to mark as guide" and "teams to mark as judge".
- The guide reads the panel's side (12 Dec 2026, coordinator's request): `marks.view_each` lets the team's guide, and the
  dean, department admin and project coordinators, open each judge's marks and remarks for a team, with every change
  made after marking (the team page's Marks tab, and "See the panel's marks and remarks" under As guide in Marking).
  Reading only: correcting another assessor's mark stays a super admin's (`marks.revise_other`). Remarks are shown as a
  table (by, part, about whom, remark) there and in the Marks tab, for super admins too.
- A guide's change to a mark on their own team is told to the project coordinators (12 Dec 2026): when the team's
  guide changes a mark after submitting their sheet (or after marking closed), or corrects a judge's mark as a super
  admin, the department's project coordinators for the programme (its dean and department admin when it has none) get
  a notification and email with the student, criterion, old and new mark and the reason. Marks saved while still
  scoring, before submitting, are not changes and send nothing.
- A guide whose part a super admin gave in full is done (17 Dec 2026, Group 56: the coordinator gave the dean's guide
  marks and he still showed as pending). When every mark of the guide's part is in (and every mark of an absent
  student) and the guide gave none of them, Progress shows "Every mark given by <name>" (`given_for_guide`), the guide
  is left out of reminders and the staff home, Marking counts the team as done, and the guide's sheet says there is
  nothing left to do. A guide who gave any of the marks still submits their own sheet.
- Results: `app/policy/marks.py`; live results for staff with `marks.view_unpublished`; marking progress per phase;
  publishing freezes `published_result` per student (new version on republish, with a reason); `/results/` for students
  shows published phases only, each part with remarks, and the Phase I and Phase II totals, with a PDF download; staff
  download a phase's results as Excel ([07 §6](07-registration-and-messages.md)).
- Geocam: `POST /api/snapshots`; flags `outside_fence`, `low_accuracy`, `no_location`, `clock_skew`; job `snapshot.stamp`
  writes a stamped copy without EXIF. The coordinators' gallery per panel is not built yet.
- Semester 8 outcomes: claimed by the team (`outcome.claim`), verified with the rule's marks or a judged 0-60 with a
  remark; the best single outcome counts, capped at 60.
- Assessment day (9 December 2026, `0019_marking_time`): a panel's marking can close at a set time
  (`panel.marks_close_at`) and a judge can be given extra time (`panel_judge.marks_until`), both by planners with a
  reason; after it a judge's marks, attendance and remarks are refused (`marking_time_over`). A super admin can correct
  a mark a judge gave (`PUT /api/marks/correction`, reason, mark_revision and log; never a mark nobody gave), from
  `/staff/assessment/marks/?phase=&team=`. Reopening a published phase hides its results from students until the next
  publish. Every staff page shows a judge a "Marking is open" bar for their open panels, with their deadline.
  Phones: fields are 16px on touch screens (no iOS zoom), text size does not change on turning, and on short screens
  (a phone sideways) the top bar, the marking bar and the Submit bar do not stay fixed.
- Marking guidance (`0020_marking_guidance`, action `marking.guide`: super admin, dean, department admin, project
  coordinator): instructions to everyone marking a phase (judges and supervisors are notified), instructions for one
  panel only (its judges are notified), and an advised lowest and highest mark per criterion, set per part on the
  Assessment page. Advice only: a mark outside it is saved; the judge sees "Advised 2–5" on the criterion, paler buttons
  outside it and a reminder to explain in the remark. Judges see the instructions on their panel page and at the top of
  every team. A super admin may also correct a mark after publishing (reason, logged); students see the change when the
  phase is published again.
- 9 Dec 2026 (client requests): attendance has a third value, **leave** (migration 0021): like absent, no marks and
  never a zero, but shown as "On leave" on sheets, results, PDFs and Excel. Semester 5 rubric version 2 (migration
  0022, see policy-rules §1.9): panel 40 = Synopsis, Innovation and novelty, Background study and feasibility,
  Presentation (10 each); supervisor 10 = Guide marks. Guides find their teams to mark under **Judging › Your teams as
  guide** (`GET /api/judge/guide-teams`, same `marks.supervisor` check as the sheet), and the "Marking is open" banner
  counts their submitted teams; Judging is in the menu for mentors too.
- 9 Dec 2026 (client request): the marking page no longer asks for the presentation photo (ui-ux §5.4); the department
  does not want judges to post one. The rest followed the same day: `POST /api/snapshots`, `GET .../snapshots`, the
  `geocam.capture` permission, the `geocam.student_capture` switch, the `snapshot.stamp` job and `services/geocam.py`
  are gone. The `geo_snapshot` table and model stay (additive-only migrations); nothing writes to them. Submit team now checks the sheet first: a pop-up lists what is missing (unmarked students, marks that
  did not save, the team remark, Mini's demo question), each with a Fix button that scrolls to it, and outlines those
  parts in red. A submitted sheet pops up a confirmation with each student's total from this assessor and a button to the
  next unsubmitted team (same panel in slot order, then the guide's own teams). The team remark saves when its box loses
  focus, not only on Submit.
- 9 Dec 2026 (client request): absences are made visible. A guide (supervisor or co-supervisor, current) sees a red bar
  on every staff page naming their students marked absent or on leave at a review that is open or closed, with "See who"
  (each student, who marked them, when) and a notice on the team page (`GET /api/me/team-absences`). A student sees a red
  notice on their home and team pages (amber for on leave) for such a review, and "Your attendance at reviews" on the
  Results page lists every review's attendance before any marks are published (`GET /api/me/attendance`). New read-only
  action `attendance.view` (roles-and-permissions §2). Worked out from the attendance table on every load, so a
  correction to present removes the alert at once; nothing is stored and no email is sent.
- Assessment page, 10 Dec 2026 (owner's request): a review has two views, **Set up** (rubric, guidance, panels, judges,
  marking time) and **Marking and results** (teams complete / in progress / not started, downloads, the progress table,
  publish); `?run=&phase=&view=marking` opens the second (Events links there). Progress names, per team, the counted
  judges who have not submitted yet (`waiting_for`). The Excel and PDF downloads have the option **Each judge's
  marks** (`?judges=true` on `results.xlsx` and `results-table`, on by default): for each student, every panel judge's
  name and own total over the panel criteria (blank unless that judge marked every criterion for the student; a judge who
  mentors the team was named "not counted" until 11 Dec 2026, see below), then "Not marked yet by" (with "2 of 4 criteria" when partly marked). Real
  marks only: nothing is averaged in or filled. Test: `tests/test_assessment.py`.
- **A team absent as a whole** (11 Dec 2026, Group 35): with every student absent or on leave the judges have nothing
  to mark, so the team's state follows its guide alone: "Not started" until the guide's first mark, "In progress", then
  "Complete" once every absent student has every part. The guide's count (`guide_marks`) is their own (supervisor) part
  for students who presented plus every part for students who were absent, and `guide_state` is "submitted" only when
  all of those are in and the guide has submitted. A team remark is required only when someone presented, so the guide
  can submit an all-absent sheet. The team's marks page (`all-marks`, now with each student's `attendance` and the
  team's `guides`) lists the absent students, who gives their marks and what is still missing, and says to reopen
  marking when the phase is no longer open (the database refuses marks outside an open phase). The guide's Judging
  list shows "N absent: you give their marks". Test: `test_a_team_absent_as_a_whole_waits_for_its_guide`.
- **Absent students** (11 Dec 2026), on the Messages page's "Absent students" tab (`/staff/messages/?tab=absent&run=&phase=`;
  the Marking and results view links there) for `attendance.notify` (super admin; department admin and project
  coordinator in their department), after choosing a run and an opened review: the students marked absent or on leave, by team, with their
  guides, the dean and who has been emailed (`GET /api/phases/{id}/absences`). One button
  (`POST /api/phases/{id}/absences/email`, optional note and "also students on leave") emails each student, each guide
  one list of their teams' students, and the department's deans one list of all; every email is also a notification.
  A student is emailed once per review (the notification key `absence:{phase}:{student}`), so pressing it again tells
  only students marked absent since. Each send is a `broadcast` row (listed under Sent in Messages as "Absence emails", `kind: "absence"`) and an `attendance.notify` log
  entry. Attendance and marks are only read. No migration. Email leaves the server only with `EMAIL_BACKEND=smtp`; the
  panel says when it is off. Service `services/absence_mail.py`; test `tests/test_assessment.py`.
- **11 Dec 2026 (client requests), replacing earlier rules:**
  - A judge who also guides a team on their panel is no longer left out. They give their judge marks, which count like
    every panel judge's, and separately the supervisor part as the guide (`marking.mark_route`). Their judging stays
    outstanding until their judge marks are in ("Waiting for" names them). The plan's conflict warning is gone. A first
    mark in a part they had not marked when they submitted needs no reason; changing a given mark still does.
  - Students absent or on leave are not marked by the judges. Their guide (the team's supervisor; for a Mini team
    without one, whoever marks its supervisor part) gives every mark for them (`marks.absent`). An absent student's
    result is complete once the guide has marked every criterion (one mark each); the export says "Absent, marked by
    guide" or "Absent, awaiting guide's marks". Nothing is filled in.
  - Marking progress is about the students who presented: a team is Complete when every present student is marked,
    with the absent ones counted apart ("2 absent", "Guide marked 1 of 2").
  - Students see their assessors' remarks only, never a mark or a total: `GET /api/me/results` returns the parts and
    remarks of published reviews, and released event results carry remarks and attendance only. Staff see every mark.
  - **Attendance (Excel)** on Download results (`GET /api/phases/{id}/attendance.xlsx`, `attendance.view`): every
    student with present, absent, on leave or not marked, team, guide and who marked it; a second sheet lists only the
    absent and on leave.
  - The absence emails ask each guide to give their absent students' marks, linking to the team's marking sheet; the
    dean gets the same list as a report.
  - The project title is changed only by the team's guide or a super admin (`teams.title`, with a reason); students
    no longer ask for a title change. A student's name, roll number and phone are edited by their guide or a super
    admin (`people.edit`, `PATCH /api/people/{id}`, with a reason); only a super admin changes their sign-in email.
  - The Assessment page keeps the run, review and tab in the address, so Back from a team returns to the same view.
  - Judges and the guide are kept apart everywhere. Marking progress has a **Judges** column (who the team waits for,
    who submitted; panel judges only) and a **Guide** column (the guide and their part: waiting, marked n of m,
    submitted, no guide). The team's marks page shows each part in its own table with the people who mark it (judges
    for the judges' parts, the guide for the guide's part), and labels each person Judge, Guide, or Judge and guide.
  - "Teams without a supervisor" leaves out Mini teams guided by their steering committee and names the teams.
  Tests: `tests/test_assessment.py`, `tests/test_change_requests.py`, `tests/test_event_marks.py`, the matrix rows.

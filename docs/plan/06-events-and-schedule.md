# 06 · Events and the schedule

**Goal:** a department tells its students, in one place, what happens when: presentations, reviews, submission days,
workshops (IPR awareness, prior-art search; Major §6.9.2), orientations and meetings. Publishing an event notifies
everyone it concerns; a change or a cancellation tells them again, with the reason; a reminder arrives the day before.
Students see their own presentation slot and deadlines on their home page ("To do").

Asked for by the project owner on 2026-12-07, with C25 (a team belongs to its leader's department). Built after Phase 5
steps 1–6.

---

## 1. What an event is

| Field | Meaning |
|---|---|
| Department | Whose event. Empty = University-wide (super admins only). |
| Programme | Major, Mini, or both. |
| Batch | One admission year of the department, or every batch. |
| Phase | Optional. A **presentation** linked to an assessment phase also shows each team its own slot (panel, room, time). |
| Kind | `presentation` · `review` · `submission` · `workshop` · `orientation` · `meeting` · `other` |
| Title, description | Plain text. |
| Starts, ends | Ends is optional; it must be after the start. |
| Venue / room | A room from the room list, or free text ("Seminar hall, Block C"); an optional online link (https). |
| Notify staff | Also tell the mentors of the teams concerned and the judges of the linked phase's panels. |
| Status | `draft` → `published` → `cancelled`. A draft is seen only by those who may manage it. |

## 2. Who it concerns (the audience)

The students of the event's department, narrowed by batch and programme, **plus** the members of the department's live
teams from other departments (a team belongs to its leader's department, C25, so a CSE student in an IT-led team goes
to IT's presentation). A presentation linked to a phase concerns exactly the members of that phase's teams.

- Students see published (and cancelled) events that concern them, nothing else.
- Staff see published events of their own department and University-wide ones; managers also see drafts in their scope.
- A person told about an event (a mentor of another department, say) can always open it.

## 3. Rules

- `events.manage` (roles-and-permissions): super admin everywhere; Dean, department admin and project coordinator
  within their department (a coordinator limited to one programme: that programme's events).
- Drafts change freely (each save logged). A published event's change needs a reason; a change of time, place or link
  raises its version and notifies everyone again ("Changed: …", with the reason). Cancelling needs a reason and notifies.
- Publishing a presentation linked to a phase tells each team its own slot when it has one.
- Notifications are keyed by event and version, so a retry never notifies twice.
- The worker's morning job (`reminders.daily`) reminds the audience of events starting the next day (IST).
- Room clash: saving an event in a room that another live event uses at an overlapping time is allowed, but the event
  page shows the clash (events without an end count as one hour).
- Every change is in the activity log, in the same transaction as the change and its notifications.

## 4. Screens

- Student: **Schedule** tab (`/schedule/`): upcoming events, own presentation slots, submission deadlines; past events
  below; "Add to calendar" (.ics made in the browser). Home "To do" shows the next items of the same agenda.
- Staff: **Events** (`/staff/events/`): upcoming and past events in scope; managers create, edit, publish and cancel
  (`/staff/event/?id=`), see how many people an event reaches before publishing, and see room clashes.
- Staff: the event page holds the **attendance and marks sheet** for its assessors and managers (§7), and managers'
  panels for the marking scheme, assessors and release. **Overview** (super admin: **All departments**) lists every event
  in scope from the last 120 days and ahead with students, present, absent, assessors, marked and released.
- Staff **Events**, as rebuilt on 9 Dec 2026 (owner's request, after looking at common calendar patterns: a date-grouped
  "Upcoming" list showing only days with something on, plus a month grid capped per day with "+N more"):
  - "Being judged": one card per review (phase) name and state across the reader's live runs, open or closed and not
    published, with a link per department that opens it under Assessment (`/staff/assessment/?run=&phase=`); managers only.
  - At a glance: next 7 days, coming up, drafts with "Show drafts" (others: still to come this month), cancelled.
  - Views: **Upcoming** (grouped by day: Today, Tomorrow, then the date; time, kind with icon and word, title, audience,
    place, Draft/Cancelled/Marks), **Month** (Monday first; two titles a day on wide screens and dots on phones, "+N
    more", choosing a day lists it below; reviews placed on the day marking opened), **Past**, and the managers'
    **Attendance and marks** table (super admin: **All departments**). Search and a kind filter work in the first three.
  - No server change: it reads `/api/events` (upcoming and past) and each live run's phases.
- Student: an event's page shows the student's attendance and, once released, marks and remarks; **Results** has an
  **Event marks** section with every released event.

## 5. Data

Migration `0014_events`: table `event` (see data-model). No change to existing tables.

Migration `0015_event_assessment`: tables `event_criterion`, `event_assessor`, `event_attendance`, `event_mark`,
`event_remark`; nullable columns `event.max_marks`, `event.marks_released_at`, `event.marks_released_by`; trigger
`event_mark_guard` (a mark's criterion belongs to the mark's event and its value is 0 to the criterion's maximum).

## 6. Tests

`tests/test_events.py`: audience (department, batch, programme, other-department members of the department's teams,
phase teams), visibility of drafts, publish/change/cancel notifications once per version, reason rules, permission
scope, the day-before reminder, the student agenda (events, own slot, deadlines), room clashes.

`tests/test_event_marks.py`: marking-scheme rules, the attendance → marks → release flow (absent students refused, out
of range refused, reasons after release, students see nothing before release), assessors told and able to open their
events, the database trigger, the super admin's overview across departments.

## 7. Attendance and marks

Answers the project owner's request of 2026-12-07: whoever takes a presentation marks attendance, attendance downloads
as a PDF, the event's creator chooses the total marks (50, 80, 100 or any number), students see their marks once
released, and the super admin sees every department's events.

- **Marking scheme.** When creating an event that is not linked to a phase, the manager may choose "Assessors give
  marks" and a total (any number above 0, two decimals). Criteria are optional; they must add up to the total, and
  without them there is one criterion, "Marks". The scheme can change until the first mark is given, never after.
  A presentation linked to a phase is marked with the phase's rubric on the judging screen (Phase 4), not here.
- **Assessors** are faculty or external examiners a manager adds to the event (each is told "You take: …"). An assessor
  is not a role: `events.attendance` and `events.mark` reach faculty and externals as OWN, meaning only events they are
  an assessor of. An assessor who has given marks can't be removed, because marks are never removed.
- **The sheet** opens an hour before the start of a published event. It lists every student the event concerns (§2)
  with roll number, section and team, a search, Present/Absent per student and "Mark the rest present". Assessors and
  managers in scope (`events.attendance`) mark attendance; each change records who and when.
- **Marks.** Each assessor gives each present student a value per criterion and an optional remark. Marking a student
  marks them present. An absent student can't be marked, and a marked student can't be made absent. A student's
  criterion score is the average of the assessors who marked it (2 decimals); the total exists only when every
  criterion has a score. Nothing is filled in for a missing assessor or a missing mark: it shows as "not marked".
- **Release.** A manager (`events.release`) releases the marks once anything is in. Every student the event concerns is
  told "Marks released: …". From then on a change to attendance or marks needs a reason, is logged with it, and
  students see the change. Before release students see only their attendance.
- **PDFs** are made in the browser (`lib/pdf.ts`): the attendance sheet (signature line for the assessor), the marks
  sheet for managers, and an assessor's own marks. Each has the KIET header, the event details, the time downloaded
  (IST) and page numbers.
- **Who sees what** (`events.marks_view`): managers see every assessor's marks for events in their scope; an assessor
  sees their own; a student sees their own once released, with remarks labelled "Assessor 1", "Assessor 2".
- Every attendance change, mark, scheme change, assessor change and release is in the activity log, in the same
  transaction.

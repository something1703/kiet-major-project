# 07 · Student registration, team requests and messages

**Goal:** a department can start a new batch without typing anyone in. Students register their own accounts and ask
for their own teams, inside dates the department sets; staff check and approve; the department sees who is still
missing and can message them. Results can be downloaded (students: PDF; staff: Excel) and panel clashes are flagged.

Asked for by the project owner on 2026-12-07 ("make the system ready to start student registration"), choosing:
students self-register and staff approve; students request teams and the coordinator approves. Excel imports
([01 step 9](01-phase-1-foundation.md)) keep working for whole batches.

---

## 1. Registration windows

| Field | Meaning |
|---|---|
| Programme run | Whose window. One window of each kind per run. |
| Kind | `account` (students register an account) or `team` (students ask for a team). |
| Opens, closes | Closes after opens. Shown and entered in IST. |
| Note | Optional text for students. |

- `registration.windows`: super admin everywhere; Dean, department admin and project coordinator in their department.
- An account window open on **any** run of a batch lets that whole batch register (an account is per student, not
  per programme). A team window is per run.
- "Close now" ends a window at once; an upcoming one is closed before it opens. Every change is logged.
- Without an open window students cannot register or ask for teams; staff can still import and form teams.

## 2. Accounts

1. A student signs in with Google. If their KIET email is not on the list, the refusal screen offers **Register for an
   account**. Only `@kiet.edu` (Workspace `hd`) emails get this far, as for sign-in.
2. The same Google credential is exchanged for a **registration token** (JWT, audience `register`, 2 hours). It is
   not a session: it opens only the registration form. It is kept in the tab's session storage.
3. The form asks for full name, university roll number, department and batch (from the batches open now), section
   (optional) and mobile (optional, normalised to +91). Roll numbers are upper-cased and must be unused, by an account
   or by another request.
4. The request waits as `pending`. The student can correct it while the window is open.
5. `registration.decide`: super admin; department admin and project coordinator in their department; class coordinator
   for their own section. They approve in bulk or reject with a reason (at least 10 characters).
6. Approving creates the student person (kind `student`, department, batch, section, roll number, phone). Nobody is
   created at sign-in, and a rejected request creates nobody. The student is emailed either way, and signs in as usual
   (accepting the consent text on first sign-in).

## 3. Team requests

1. While the run's team window is open, a student of the run's batch opens **My team** (no team chosen) and starts a
   request: the other members' roll numbers, an optional working title, and, for a Mini team larger than the preferred
   size, the reason. The starter is the **leader**, and must be a student of the run's department (C25: a team belongs
   to its leader's department). Members of other departments may be listed.
2. Each member is notified and **accepts** or **declines**. A student is in at most one live request per run and is
   not already in a live team of that programme.
3. When everyone has accepted, the leader **sends** the request (refused while anyone is waiting or has declined, or if
   the team is too small). The project coordinators are notified.
4. `team_request.decide`: super admin; department admin and project coordinator in their department. **Approve** runs
   the normal team creation (`teams.create`, with all its checks: sizes, batches, one team per programme) and sets the
   working title; for a Mini team the approver may also choose one of the department's Mini steering committees (left
   empty, the team gets the committee of the project idea it is allocated). **Reject** needs a reason. The leader and
   members are notified either way.
5. The leader may change members (new members are invited again) or withdraw while the request is open; withdraw also
   while it waits for the coordinator.

This keeps the rule "students cannot create or change teams" (policy-rules §3): a student only *asks*; the team is
created by staff, and once it exists it changes only through change requests.

## 4. Tracking

Per programme run (`registration.track`: super admin; Dean, department admin, project coordinator in their department;
class coordinator for their section): the batch's students with an account, each **in a team**, **in a request**
(forming, invited, or waiting for approval) or **neither**; whether they have signed in; account requests and team
requests waiting. Download as Excel. Students who have not registered at all are not listed: compare with the class
lists.

## 5. Messages

`messages.send` (super admin; Dean, department admin, project coordinator in their department; class coordinator for
their section; a guide for the teams they guide, since 11 Dec 2026): one notice to many students, in their notifications
and by email.

| Audience | Who |
|---|---|
| `run_no_team` | Students of a run's batch not in a live team of its programme |
| `run_all` | Every student of a run's batch |
| `section`, `batch`, `department` | Active students of that section, batch or department |
| `teams` | Members of chosen teams (found by code, title, or a member's name or roll number) |

- The count is shown before sending. Title 5–120 characters, body up to 2000, optional portal link (starting with `/`).
- At most 20 messages per sender per hour. Each is stored (`broadcast`) and logged.
- All email the portal sends on a person's behalf starts on this page. Its second tab, "Absent students" (roles of
  `attendance.notify`), emails the students absent at a chosen review, their guides and the dean (see
  [04 As built](04-phase-4-assessment-results.md#as-built)); those sends are kept in the same history, where
  `GET /api/messages` marks them `kind: "absence"` (others `kind: "message"`).
- **Pending marking** (added 12 Dec 2026, owner's request; roles of `marking.remind`: super admin, dean, department
  admin, project coordinator). For a chosen review it lists every judge and guide whose marks are not all in, worked
  out exactly as the review's marking progress (`results.progress`: a judge who has not submitted or not given every
  panel mark of the students who presented; a guide whose part, or the marks of an absent student, are missing), with
  the students each still has to mark (`GET /api/phases/{id}/pending-marks`). One button
  (`POST …/pending-marks/email`, optionally `people`: whom) emails each chosen person one list of their teams and
  students, and the department's deans and the sender one list of everyone, including teams with no guide. It can be
  sent again (each send has its own key); the list shows when each person was last reminded. Kept in the history as
  `kind: "marking"` and logged as `marking.remind`. Marks are only read.
- The page opens on three cards (Message students, Pending marking, Absent students), and the same emails are linked
  from the staff home page (Emails and reminders) and the review's Marking and results view (Send reminders), so they
  are easy to find. With one programme run or one opened review, the review is chosen automatically.

**Writing, preview and replies (as built, 11 Dec 2026; owner's request):**
- **Formatting.** The message box has a toolbar (Bold, Italic, bulleted list, numbered list, link; Ctrl/⌘+B and +I)
  that writes a few marks into the text: `**bold**`, `*italic*`, `- ` bullets, `1. ` numbered items and
  `[words](https://… or /portal/page/)`. The email (`emails/rich.py`) and the bell (`web/lib/rich-text.tsx`) show them
  as formatting; anything else is shown exactly as typed. The text is escaped before any mark is read, so a message
  cannot carry its own HTML, and links go only to http(s), mailto or a portal page. Only staff messages use the marks;
  other notifications are unchanged.
- **Preview email** shows the email exactly as it is sent (`POST /api/messages/email-preview`, the same template),
  greeting the first chosen student, in a frame that runs nothing. It sends nothing and is not logged.
- **Send a test to me** (`POST /api/messages/test`) emails the same message, subject "[Test] …", to the sender alone. It
  is logged (`message.test`), is not in the Sent history, and is limited to 20 an hour.
- **Replies reach the sender.** Each message email carries the sender's address as Reply-To, and its footer says
  "Reply to this email to reach {sender}" instead of "do not reply". The form says where replies will go. Other
  notifications still say "do not reply".
- **Guides.** A guide without a coordinator or admin role sees only "Send to the teams you guide": a checklist of their
  teams with Choose all. Their grant's scope is the team, so a department, batch, section, run or another team is
  refused (403). The log records them as `mentor`.
- No migration: the Reply-To travels in the email job's payload. Tests: `tests/test_registration.py`
  (`test_message_marks_are_formatting_and_nothing_else`, `test_a_guide_messages_their_teams_sees_the_email_first_and_replies_reach_them`).

## 6. Results downloads and clash checks

- Students (changed 11 Dec 2026): **Download PDF** of their remarks only; students never see a mark or a total. Before that:
  **Download PDF** on Results, made in the browser from the published results only. A mark not yet given
  reads "Awaiting"; nothing is estimated.
- Staff with `marks.view_unpublished`: **Excel** and **PDF** on the assessment page (`results.xlsx`, and
  `results-table` for the PDF, both from `results.results_table`, so they always agree): one row per student with the
  team, panel and room, attendance (present, absent or not marked), a column per part, the total and its state. An
  incomplete part or total is left empty and the row says "Awaiting marks". The PDF can be for one panel, with a line
  for the panel chair's signature.
- Assessment plans list **clashes in time**: two panels in the same room or with the same judge whose times overlap,
  and events in the same room or assessed by the same judge. A panel's length is estimated from its slots (median gap
  between slots, or one hour without slots), so clashes are warnings only.

## 7. Data

Migrations `0016_registration` (`registration_window`, `student_registration`), `0017_team_requests` (`team_request`,
`team_request_member`), `0018_broadcasts` (`broadcast`). All add-only. See [data-model §7](data-model.md).

## As built (2026-12-07)

- API: `app/routers/registration.py`; services `registration.py`, `team_requests.py`, `broadcasts.py`; results Excel in
  `services/results.py`; clashes in `services/assessment.py` (`clashes`, returned by the plan). Tests:
  `tests/test_registration.py`, plus the permission matrix rows.
- Web: `/register/`, the register button on `/sign-in/`, `/team/` without an id (team requests), `/staff/registration/`
  (Windows, Account requests, Team requests, Tracking), `/staff/messages/`, the PDF button on `/results/`, the Excel
  button and clash list on `/staff/assessment/`. The "Waiting for you" list links to account and team requests.
- Development: `POST /api/dev/registration-start` and "Register as a new student" on the developer sign-in list open
  the form without Google (development only).
- Messages to chosen teams use a search-and-pick list; approving a Mini team request offers the department's steering
  committees (`tests/test_registration.py` covers both).

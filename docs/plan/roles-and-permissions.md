# Roles and permissions

`✔` allowed · `S` within the role's scope only · `own` only their own team/record · `R` read only · blank = refused.
Every allowed write is logged. "Reason" = the action needs a written reason (see CLAUDE.md for when).
The **Key** column is the action name used in code (`can(actor, "<key>", resource)`) and in `tests/test_permissions.py`.

## 1. Roles and their scopes

| Role | Scope | Assigned by |
|---|---|---|
| Super admin | University | super admin (first one with `kpp admin add` at install) |
| Dean | Department | super admin |
| Department admin (HOD's office) | Department | super admin |
| Project coordinator | Department, optionally one programme (Major or Mini) | super admin, department admin |
| Class coordinator | Section | department admin |
| Mentor (supervisor / co-supervisor) | Teams they are assigned to | department admin, project coordinator |
| Committee member | Mini steering committee: teams mapped to it. Department Project Committee: student-proposed bank entries | department admin, dean |
| Judge | Panel(s), only while the phase is open | project coordinator, dean (Mini: "nominated by the Dean") |
| External examiner | Assigned teams in one phase, until access expires | project coordinator (invite) |
| Student | Own team(s) | import |
| Developer | System (developer console) | server configuration only |

A person can hold several roles; the staff area shows a role switcher and each page uses the active role.

The **competent authority** for the last step of a change request (Major §7.3) is a setting,
`change_request.final_approver_role`, default `dean` (open question C8). Whoever holds that role decides step 4 and may
exempt the change from its penalty.

## 2. Matrix

| Action | Key | Super admin | Dean | Dept admin | Proj. coord. | Class coord. | Mentor / committee | Judge | External | Student |
|---|---|---|---|---|---|---|---|---|---|---|
| Sign in | `auth.sign_in` | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | invite | ✔ |
| View people list | `people.view` | ✔ | S | S | S | S | S (their teams) | | | |
| See student phone/email | `people.contacts` | ✔ | S | S | S | S | S | | | own team + mentor |
| Import people, sections; add one student by hand (added 12 Dec 2026) | `people.import` | ✔ | | S | | | | | | |
| Assign roles | `roles.assign` | ✔ | S (judges, committee members) | S (not super admin, not dean) | S (mentors, judges) | | | | | |
| Settings: departments, terms, flags | `settings.edit` | ✔ | | | | | | | | |
| Edit programme runs, phases, rubrics, bands | `settings.rubrics` | ✔ | | | | | | | | |
| Penalty switches | `penalties.switch` | ✔ | | | | | | | | |
| Create / edit committees | `committees.edit` | ✔ | S | S | | | | | | |
| Waive / exempt a penalty | `penalties.waive` | ✔ (reason) | S as competent authority (reason) | | | | | | | |
| Create bank entry | `bank.create` | ✔ | S | S | S | | S (faculty idea) | | | Mini/Major proposal (draft) |
| Review / approve bank entry | `bank.review` | ✔ | S (Mini student topics: Dean step) | S | S | | Dept Project Committee (student-proposed, §6.6) | | | |
| Override similarity warning | `bank.override_similarity` | ✔ | S (reason) | S (reason) | S (reason) | | | | | |
| View teams | `teams.view` | ✔ | S | S | S | S (their sections) | S (own teams) | | | own team |
| Create / edit team (not its title) | `teams.edit` | ✔ | | S | S | | | | | |
| Change the project title (added 11 Dec 2026: the guide only; students no longer ask for it) | `teams.title` | ✔ (reason) | | | | | own teams (reason) | | | |
| Rank bank entries (preferences) | `teams.preferences` | | | | | | | | | own team |
| Allocate bank entry to team | `teams.allocate` | ✔ | | S | S | | | | | |
| Assign mentor / committee | `teams.assign_mentor` | ✔ | | S | S | | | | | |
| Confirm interdisciplinary type | `teams.confirm_interdisciplinary` | ✔ | S | S | S | | | | | |
| Raise change request (project, members or mentor; not the title since 11 Dec 2026) | `change_request.raise` | | | | | | | | | own team |
| Decide change-request step | `change_request.decide` | ✔ | S (competent-authority step) | S (coordinator/HOD step) | S (coordinator/HOD step) | | own team (supervisor step) | | | |
| Apply approved change | `change_request.apply` | ✔ | | S | S | | | | | |
| Write / submit proposal | `proposal.write` | | | | | | | | | own (write, submit) |
| Approve / return / reject proposal | `proposal.review` | ✔ | R | S (dept step) | S (dept step) | R | own (supervisor step) | | | |
| Progress sheet: write | `progress.write` | ✔ | | | | | own teams | | | |
| Progress sheet: read | `progress.read` | ✔ | S | S | S | S | own teams | | | own team |
| Notes: staff-only | `notes.staff` | ✔ | | S | S | | own teams | | | |
| Notes: shared with team | `notes.shared` | ✔ | | S | S | | own teams (write) | | | own team (read) |
| Upload submission | `submission.upload` | ✔ (reason) | | | | | | | | own team |
| Define submission slots | `submission.slots` | ✔ | | S | S | | | | | |
| Accept / return / reject submission | `submission.review` | ✔ | | S | S | | own teams | | | |
| Rooms, panels, slots | `assessment.plan` | ✔ | | S | S | | | | | |
| Marking instructions and advised marks (advice, never a limit) | `marking.guide` | ✔ | S | S | S | | | | | |
| Open / close phase | `phase.open_close` | ✔ | | S (open/close only) | | | | | | |
| Publish results | `phase.publish` | ✔ | | | | | | | | |
| Mark attendance at presentation | `attendance.mark` | ✔ | | S | S | | | panel teams | assigned teams | |
| See who was absent or on leave at a review (added 9 Dec 2026) | `attendance.view` | ✔ | S | S | S | S | own teams | | | own |
| Email the students marked absent at a review, their guides and the dean (added 11 Dec 2026) | `attendance.notify` | ✔ | | S | S | | | | | |
| Remind the judges and guides who still have marks to give at a review, with the list to the dean and the sender (added 12 Dec 2026) | `marking.remind` | ✔ | S | S | S | | | | | |
| Enter marks: panel component (a super admin's mark stands in for panel judges who gave none, 12 Dec 2026) | `marks.panel` | ✔ (reason) | | | | | | panel teams, phase open | assigned teams | |
| Enter marks: supervisor component (a super admin's counts where the guide gave none, 12 Dec 2026) | `marks.supervisor` | ✔ (reason) | | | | | own teams, phase open | | | |
| Enter every mark of a student absent or on leave at the review (their guide, added 11 Dec 2026; a super admin too, added 12 Dec 2026: the guide's mark counts first, theirs only where the guide gave none, never averaged; saving over a mark the guide already gave changes that mark, with a reason) | `marks.absent` | ✔ (reason) | | | | | own teams (guide), phase open | | | |
| Edit own mark after submitting the team's sheet | `marks.revise_own` | ✔ (reason) | | | | | own marks (reason) | own marks (reason) | own marks (reason) | |
| Edit someone else's mark, a judge's or a guide's, including the guide's marks for students absent at the review or a team absent as a whole (any time once marking has started; only marks that exist, never entered for them; after publishing, students see it on the next publish) | `marks.revise_other` | ✔ (reason) | | | | | **[C6] default: no** | | | |
| Reject (phase/proposal/submission) | `reject.create` | ✔ | | S | S | | own teams | panel teams (phase) **[C23]** | | |
| ~~Geocam snapshot~~ (removed 9 Dec 2026: the department takes no presentation photo) | ~~`geocam.capture`~~ | | | | | | | | | |
| See each judge's marks and remarks for a team, with each mark's history (added 12 Dec 2026; correcting one stays `marks.revise_other`) | `marks.view_each` | ✔ | S | S | S | | own teams (guide) | | | |
| View marks before publishing | `marks.view_unpublished` | ✔ | R | S | S | | own marks + own teams' panel marks **[C6]** | own marks | own marks | |
| View published results | `results.view` | ✔ | S | S | S | S | own teams | | | own (remarks only, never a mark: 11 Dec 2026) |
| Claim Sem 8 outcome | `outcome.claim` | | | | | | | | | own team |
| Verify Sem 8 outcome | `outcome.verify` | ✔ | | S | S | | own teams | | assigned | claim own |
| Activity log | `log.view` | ✔ | S | S | S | | own teams (timeline) | | | own team timeline (filtered) |
| KPI dashboard and Insights charts | `kpi.view` | ✔ | S | S | S | S (section) | | | | |
| Exports (Excel/PDF) | `export` | ✔ | S | S | S | S | own teams | own panel sheet | own sheet | own result PDF |
| Feedback form | `feedback.submit` | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Read feedback | `feedback.view` | ✔ | | | | | | | | |
| Create, edit, publish, cancel events | `events.manage` | ✔ | S | S | S | | | | | |
| Take attendance at an event | `events.attendance` | ✔ | S | S | S | | | assigned events (any staff named on the event) | assigned events | |
| Give marks at a marked event | `events.mark` | | | | | | | assigned events (any staff named on the event) | assigned events | |
| See an event's marks before release | `events.marks_view` | ✔ | S | S | S | | | own marks (assessor) | own marks | own, after release |
| Release an event's marks to students | `events.release` | ✔ | S | S | S | | | | | |
| Open / close registration windows | `registration.windows` | ✔ | S | S | S | | | | | |
| Approve / reject a student's account registration | `registration.decide` | ✔ | | S | S | S | | | | |
| Registration tracking and export | `registration.track` | ✔ | S | S | S | S | | | | |
| Ask for a team, accept or decline an invitation | `team_request.create` | | | | | | | | | own (leader asks; invited members answer) |
| Approve / reject a team request | `team_request.decide` | ✔ | | S | S | | | | | |
| Edit a student's details: name, roll number, phone; sign-in email by a super admin only (added 11 Dec 2026) | `people.edit` | ✔ (reason) | | | | | own teams' students (reason) | | | |
| Send a message to a group of students (guides: the teams they guide, added 11 Dec 2026) | `messages.send` | ✔ | S | S | S | S | own teams (guide) | | | |
| View-as another person | `view_as` | ✔ (read-only) | | | | | | | | |
| Developer console | `devconsole` | developers only (config list + Cloudflare Access) |

## 3. Rules that sit above the matrix

- **Events** ([06-events-and-schedule](06-events-and-schedule.md)): who sees an event follows from its audience, not a
  role. Students see published and cancelled events that concern them (their department, batch and programme, or the
  department of a team they are in). Staff see published events of their department and University-wide ones, and
  can open any published event they are told about. Drafts are seen only by those with `events.manage` on them.
- **Phase gates**: judges and external examiners have no access outside an `open` phase, except reading their own past
  marks.
- **Publish gate**: students never see marks of a phase that is not `published`, including through exports or the API.
- **Contacts**: student phone numbers appear only on pages listed above; each team-contact view is logged once per
  viewer per team per day (`contact_viewed`).
- **Super admin is not silent**: every super-admin override (marks, unlocks, team changes, penalty waivers) requires a
  reason and is highlighted in the log.
- **Project Bank**: any faculty member may create a draft for their own department ("faculty idea"), and a student a
  student-proposed draft for theirs; these come from the person's kind, not a role (`permissions.py`, reach
  `OWN_DEPARTMENT`). Approved and retired entries form the University's bank and are visible to all staff. A draft is
  visible only to its proposer; once submitted, also to those who may review it (an entry outside a reviewer's scope
  answers "not found", not "refused"). Nobody but a super admin reviews an entry they proposed. Students see their own
  proposals, and approved entries of their department for the programmes their batch is running, only while the switch
  `bank.student_preferences` is on.
- **Mini student topics** take two steps: the first approval (committee, coordinator) is a recommendation; then the Dean
  approves, and not the person who recommended. A super admin may do both.
- **Programme scope**: a role assignment may name a programme (Major or Mini); then it applies only to that programme's
  runs, teams and phases.
- **Developer console** is not a role in the database; it is the `DEVELOPER_EMAILS` setting plus Cloudflare Access. Read
  mode needs nothing more; write mode needs a reason per statement.

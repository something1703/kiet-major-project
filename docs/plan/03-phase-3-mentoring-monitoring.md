# Phase 3 · Mentoring and monitoring

**Goal:** the day-to-day work between allocation and assessment lives in the portal. Teams write and submit the
15-section proposal; supervisors and departments approve it; supervisors keep the progress sheet after every review and
write notes; students upload their work into submission slots; rejections are visible to every member; reminders keep
everyone on time; class coordinators see who is behind.

**Estimate:** 3 weeks.
**Blocked by:** C4 (Annexures I–VI for the proposal and progress formats), C13 (Google Sheets), C14 (Moodle).
If the Annexures are late, build with the policy's section list (§8) and the progress fields in
[policy-rules §1.8](policy-rules.md#18-progress-monitoring-9); switch the templates later (they are data).

---

## Step 1 — Files and storage
- Migration `0008_mentoring` (numbered per change; planned as 0003): `phase` (submission slots belong to a phase; its rubric parts come in Phase 4),
  `proposal_template`, `proposal`, `proposal_review`, `progress_entry`, `note`,
  `submission_slot`, `submission`, `rejection`.
- The `file` table exists since Phase 1 (imports). Upload endpoint `POST /api/files` (multipart, 25 MB, magic-byte type check, sha256, stored content-addressed),
  `GET /api/files/{id}` (permission-checked streaming). Per-team storage counter.
- `FileDrop` component with progress, type/size errors before upload, version list.

## Step 2 — Proposal
- Template-driven form: the 15 sections ([policy-rules §1.7](policy-rules.md#17-proposal-8-15-required-sections)), each
  with guidance text, word counters, and structured parts where needed:
  - SDG mapping: pick SDGs (or Not applicable) + the chain SDG → Problem → Solution → Impact.
  - Course Outcome mapping: CO list per programme (setting) with a mapping strength (1–3).
  - Expected tangible outcome: kind (research, IP, product/technology, entrepreneurship) + description.
  - Plan and milestones: table of milestones with target dates (used later for "progress against milestones").
  - Roles: one row per member (pre-filled from the team).
  - Co-supervisor contribution (if any) for the interdisciplinary rule.
- Autosave drafts (every 10 s and on blur); any member edits; last editor shown; submit by any member (confirm dialog).
- Review: supervisor step → department step; each can approve, return (with remark, team edits and resubmits, new
  version), or reject (remark, shown to every member as a rejection).
- Versions kept; reviewers see a diff between versions.
- Mini: a shorter "topic and tech stack" form (domain, problem statement, stack with justification, design outline) for
  the first week of Semester 6, approved by the committee.

API: `GET/PUT /api/teams/{id}/proposal` (draft), `POST .../proposal/submit`, `POST /api/proposals/{id}/review`,
`GET /api/proposals/{id}/versions`, `GET /api/proposals?status=&department=` (review queue).

## Step 3 — Progress sheet
- `progress_entry` CRUD for the team's supervisor/committee (and admins); students read only.
- "Add review" pre-fills "action on previous targets" with the last entry's targets; members-present checkboxes.
- Edits after 24 h need a reason (log keeps old values).
- Export: Excel per team or per mentor (Google-Sheets-friendly columns); **Print for file**: A4 PDF per team with KIET
  header, all entries, signature lines for supervisor and coordinator (the policy's hard copy).
- Overdue rule: no entry in N weeks (setting, default 2) → mentor nudge in the weekly digest; KPI later.

## Step 4 — Notes
- Notes on the team page; visibility `staff` (mentors/admins) or `team` (students see them, read-only); pin; edit
  history logged; delete = soft delete with reason.

## Step 5 — Submissions
- Super admin / coordinator defines **submission slots** per phase (report, presentation, code repository link, demo
  video link, Moodle link, outcome evidence, other) with due dates, file/URL, allowed types, late allowed.
- Students upload into slots; each upload is a new version; late uploads marked `late`.
- Mentors accept, return (remark, resubmission allowed until a date) or reject (remark → `rejection`).
- Code links: validate URL format; optional GitHub/GitLab link check (reachable, public or shared with the mentor).
- Moodle: store the Moodle link per slot (and optionally the file too, per C14).

API: `GET /api/teams/{id}/submissions`, `POST /api/slots/{id}/submissions`, `POST /api/submissions/{id}/review`,
`GET /api/slots?phase=`, `POST /api/slots` (admin).

## Step 6 — Rejections and the team timeline
- Any rejection (proposal, submission, later phase or outcome) creates a `rejection` row with a required remark.
- Every member: notification + email + red banner on home and team page until opened ("Your report was rejected —
  Dr. Sharma: …"), then permanent in the Timeline.
- Team timeline merges: allocation, changes, proposal versions and decisions, submissions and reviews, rejections,
  progress reviews (date only for students), and later published results.

## Step 7 — Reminders and digests
- Scheduled jobs: submission due in 3 days / 1 day (only to teams that have not submitted), proposal not submitted by
  date, progress sheet overdue (mentor weekly digest), pending reviews (mentor and admin daily digest).
- Notification preferences: email on/off per kind for staff (students always get rejections and results).

## Step 8 — Dashboards v2
- Mentor home: my teams with traffic lights (proposal state, last review date, overdue submissions), decisions waiting.
- Class coordinator: section grid with columns proposal / last review / submissions / rejections; export; "send
  reminder" to selected teams (logged).
- Department admin home: pending proposals, overdue progress sheets, missing submissions per section.

---

## Tests
- Proposal: autosave, submit, return → resubmit (new version), two-step approval, reject → rejection for every member.
- Progress: only mentor writes; students read; 24 h edit reason; export and print render.
- Files: type/size limits, permission checks on download (another team's file → 403), versioning, late flag.
- Reminders: only teams that have not submitted; no duplicate emails on job retry (idempotency key per notification).
- Permission matrix for every new action.
- Playwright: student writes proposal on phone → supervisor returns → resubmits → approved by department; mentor adds
  progress review; student uploads report; mentor rejects with remark; all members see the banner.

## Phase 3 acceptance checklist
- [ ] Proposal with all 15 sections (or Annexure I) written, reviewed, versioned and approved in the portal.
- [ ] Progress sheet kept by mentors, viewable by students, printable for the hard-copy file, exportable to Excel.
- [ ] Notes with staff/team visibility.
- [ ] Submissions with slots, versions, deadlines, reviews; Moodle links stored.
- [ ] Rejections visible to every member and in the timeline.
- [ ] Reminders and digests sent correctly; class coordinators can see and chase their sections.
- [ ] Released to production through staging; logs complete.

---

## As built
- `0008_mentoring` holds every Phase 3 table and seeds the two proposal templates (Major's 15 sections of §8, Mini's
  topic and tech stack) and `progress.overdue_weeks` = 2. Templates are data: Annexure I becomes a new version (C4).
- Files: uploads only through submission slots (`POST /api/slots/{id}/submissions`, multipart), checked by size and by
  the first bytes of the file; downloads `GET /api/files/{id}` for whoever can see the team (others get "not found").
- Proposal: any member edits (autosave every few seconds; each save is logged with the sections it changed), submits when
  every required section is filled. Major: supervisor (not a co-supervisor) → coordinator or HOD; Mini: committee.
  Return = new version on the next edit; reject = a rejection. Review queue `GET /api/proposals/queue`.
- Progress: supervisor or committee writes, students read; edits after 24 h need a reason; Excel export; the printable
  sheet is a web page (`/staff/progress-print/?id=`) the browser prints or saves as PDF.
- Submissions: phases are added per run by a super admin; slots by the department (`submission.slots`, new matrix row);
  changing a slot needs a reason. Code links must be GitHub, GitLab or Bitbucket. The live reachability check is not
  built (it would make the server call outside sites).
- Rejections: row + notification + red banner per member until opened (`/api/me/rejections`), then on the timeline.
- Reminders: worker job `reminders.daily` at 08:00 IST (due in 3 days / 1 day to teams that have not submitted; a daily
  review digest per reviewer; Monday progress-overdue digest). Per-kind email preferences for staff are not built yet.
- Dashboards: staff home "Waiting for you" (`/api/me/waiting`), "Teams you mentor", the section grid with proposal, last
  review and rejections. The "send reminder to selected teams" button is not built yet.
- Team page tabs: Overview, Proposal, Progress, Submissions, Notes, Timeline (opened by `#hash` from notifications).
- 9 Dec 2026 (client request): a **synopsis** slot kind (migration 0023) takes PDF or Word only (pdf, doc, docx; a
  legacy .doc is checked by its OLE signature), never images or links. Each upload emails the team's supervisor and the
  department's project coordinators and department admins ("Group N uploaded its synopsis", or "changed" from version
  2), and tells the other members. Students see a highlighted "Upload your synopsis" card on My team and Proposal while
  the department has a synopsis slot and the team has not uploaded (or it came back returned or rejected).

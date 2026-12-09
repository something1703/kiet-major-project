# UI and UX

## 1. Principles

1. **"What do I need to do now?" first.** Every home screen opens with the person's next actions (due dates, marks to
   give, requests waiting), not with navigation.
2. **Phones for students and judges, laptops for admins.** Student and judge screens are designed at 360 px wide first.
   Admin screens are designed for 1280 px and dense tables, and still work on a tablet.
3. **Nothing important happens silently.** Changing a mark, a team, a title or a phase asks for a reason in a dialog;
   publishing shows exactly what students will see before it happens.
4. **Show what students see.** Staff pages that affect students have a "Preview as student" view.
5. **Plain words.** No internal terms on student screens ("Phase I", "component" are explained or avoided).
6. **Same patterns everywhere.** One way to filter, one way to export, one way to confirm, one empty state style.
7. **Fast on campus Wi-Fi.** Static pages from Cloudflare's cache; API responses under 300 ms; skeletons while loading.

## 2. Visual design

The look follows **InnoTech26** (`~/Desktop/kiet-innotech`: its student portal and admin panel), the KIET site the
client liked, in **KIET's own colours** sampled from the official KIET logo. Only KIET assets are reused (the KIET logo
and campus photos); none of InnoTech's event branding.

### 2.1 Tokens (Tailwind v4 `@theme`, `web/app/globals.css`)
| Token | Value | Use |
|---|---|---|
| `--color-navy-900` | `#00304C` | KIET logo navy: headings, dark buttons, icon tiles |
| `--color-navy-950` | `#001A2B` | staff sidebar, sign-in brand panel |
| `--color-navy-800` / `-700` | `#0F4366` / `#2A5A80` | hover, secondary text on light |
| `--color-brand-500` | `#F06420` | KIET logo orange: accents, active nav icon, focus ring (3:1 is enough for UI) |
| `--color-brand-600` / `-700` | `#BF4A0E` / `#9C3C0B` | orange **buttons and text**: white on `#F06420` is only 3.2:1 (fails AA 4.5:1), on `#BF4A0E` 5:1; 700 is the hover |
| `--color-brand-50` … `-400` | tints | icon tiles, highlights on dark |
| `--color-ink` / `--color-muted` | `#1C2433` / `#5B6475` | body / secondary text |
| `--color-line` / `--color-surface` | `#E5E8EE` / `#F6F7F9` | borders / page background |
| Status: good / warning / critical | `#2F8F55` / `#B7791F` / `#B91C1C` | **only** for status, always with an icon and a word |
| Radius | panels 24 px (`rounded-3xl`), inputs and notices 12–16 px, buttons and pills full | |
| Shadow | none on panels (1 px ring instead); soft coloured shadow on primary buttons; large on dialogs | |

Dark mode: not in Phase 1; revisit for the student area in Phase 5.

### 2.2 Type
- **Plus Jakarta Sans** (body) and **Space Grotesk** (headings, `font-display`), as InnoTech26; served from our host by
  `next/font`, no request to Google from the browser. `tabular-nums` for every mark and count.
- Page headings: an orange uppercase **eyebrow** with a short rule, then a bold title (30–36 px).
- Line length ≤ 75 characters for reading text (proposal, remarks).

### 2.3 Frames
- **Staff**: InnoTech26's admin panel: fixed navy sidebar (KIET logo on a white tile, wordmark, grouped navigation with
  icons, account with role switcher and sign-out at the bottom); top bar with a drop-down menu below `lg`.
- **Students**: InnoTech26's portal: white sticky header (KIET logo, divider, wordmark), tabs under it, footer.
- **Sign-in**: InnoTech26's split screen: KIET campus photo under a navy gradient and grid with the KIET logo and what the
  portal is for; the sign-in panel on white.

### 2.4 Iconography and imagery
- lucide-react (as InnoTech26). KIET logo in every frame and on PDFs; the KIET emblem is the browser icon. Campus photos
  from KIET only, no stock photos.

## 3. Components

After InnoTech26's `client/components/ui/form.tsx` and `admin-panel/components/ui/` (`web/components/ui/`): `Button`, `Checkbox`, `Dialog`, `EmptyState`,
`ExportDialog`, `Field`/`Input`/`Select`, `Notice`/`Loading`, `PageHeader`, `Pagination`, `Pill`, `SearchBox`,
`SelectionBar`, `Switch`, `Table`.

New components:
| Component | What it does |
|---|---|
| `AppShell` | top bar (logo, role switcher, bell, avatar), side nav on desktop, bottom tab bar on phones |
| `RoleSwitcher` | lists the person's roles and scopes; remembers the last one |
| `NextActions` | the "to do" card list on every home page |
| `StatusBadge` | colour + icon + word for every state (draft, submitted, approved, returned, rejected, open, published…) |
| `Stepper` | approval chains (change request, proposal): who decided, when, remark |
| `Timeline` | team history: allocation, changes, rejections, submissions, published results |
| `ContactCard` | name, role, tap-to-call and tap-to-mail links, copy buttons; logs a view |
| `ReasonDialog` | the one dialog for every change that needs a reason; reason min 10 characters |
| `ScoreInput` | number box with − / + steps of 0.5, max shown, band hint underneath, keyboard friendly |
| `RubricSheet` | criteria × students grid with "apply to all members", running totals, unsaved/saved state per cell |
| `FileDrop` | drag-and-drop or pick; type and size checked before upload; progress bar; version history |
| `CameraCapture` | live camera preview, capture, retake, location status, upload |
| `KpiTile` | number, target, trend; red/amber/green with icon and word |
| `NotificationBell` | unread count, list, mark all read |
| `ImportWizard` | upload → preview with row errors → commit → undo |
| `DiffView` | before/after for log entries and change requests |
| `PrintSheet` | print-friendly layouts (progress sheet, judging sheet, result) |

## 4. Information architecture

### Student (`/`)
Home · My team · Submissions · Results · Requests · Notifications · Profile · Help & feedback

### Mentor (`/staff` with role mentor/committee)
Home · My teams (list → team page with tabs: Overview, Proposal, Progress sheet, Notes, Submissions, Marks, Timeline) ·
Marks to give · Requests to decide

### Judge
Home (today's room) · Team scoring · My sheets (printable)

### Class coordinator
Home · My section (grid) · Team page (read only)

### Department admin / project coordinator
Home · Project Bank · Teams · Allocation board · Mentors & committees · Rooms & panels · Assessments (phases, progress
of marking) · Change requests · Imports · KPIs · Activity log · People & roles

### Super admin
Everything above for all departments, plus Settings (programmes, phases, rubrics, bands, penalties, outcome rules,
geofences, flags), Publish, Feedback

### Developer console (`projects-dev`)
SQL · Data fix · View as · Jobs · Flags · Health · Releases · Log verification

## 5. Key screens

### 5.1 Student home (phone)
```
┌────────────────────────────────┐
│ ◧ KIET Projects        🔔 2  ◯ │
├────────────────────────────────┤
│ Hi Aditi                       │
│ IT · Section B · Roll 2400...  │
│                                │
│ To do                          │
│ ┌────────────────────────────┐ │
│ │ ⏰ Upload Sem 6 report      │ │
│ │ due Fri 12 Mar · 3 days    │ │
│ │                 [Upload →] │ │
│ └────────────────────────────┘ │
│ ┌────────────────────────────┐ │
│ │ 📍 Presentation Tue 10:30   │ │
│ │ Room G-204 · Panel 3        │ │
│ └────────────────────────────┘ │
│                                │
│ Major project                  │
│ Smart irrigation using LoRa    │
│ Team MJ26-IT-014 · Active ✔    │
│ Supervisor: Dr. R. Sharma  📞✉ │
│                                │
│ Mini project                   │
│ Attendance app · CA1 marks out │
├────────────────────────────────┤
│ Home  Team  Work  Results  ••• │
└────────────────────────────────┘
```

### 5.2 Team page (student and staff share the layout)
- Header: title, code, programme, status, bank entry link, interdisciplinary badge, SDG chips.
- Cards: Members (`ContactCard` each: name, roll no, department, email, phone, role), Mentor(s), Room & slot, Judges
  (names shown after the phase opens), Penalties (if any, with reason).
- Tabs: Overview · Proposal · Progress sheet · Notes (students see "shared" notes only) · Submissions · Results ·
  Timeline.
- **Rejections** appear as a red banner at the top for every member until they open it, then stay under Rejections on the
  team's Overview (the Timeline until 9 Dec 2026).
- As built (9 Dec 2026, owner's request, "make it simple"): staff tabs are Overview · Marks · Proposal · Progress ·
  Submissions · Notes. Marks (super admin, Dean, department admin, project coordinator) lists every review of the
  team's run that has opened (`GET /api/teams/{id}/marks`, `marks.view_unpublished`): its state, who marks it and
  whether they submitted, each student's part scores and total, "Waiting for marks" where a mark is missing (never a
  filled-in number), absent and on-leave students, and the remarks; a super admin also gets "Each judge's marks". The
  Timeline tab is gone for everyone and staff no longer see the History list (the activity log keeps everything; the
  timeline endpoint stays). A student's past rejections show under Rejections on the Overview, where the red banner
  now leads (`#rejections`). Interdisciplinary, withdraw and earlier members sit in a folded "More" section, except a claim
  waiting for the reader's confirmation. The teams list searches as you type, shows the department and the leader
  first, and offers "Teams you mentor" only to mentors.

### 5.3 Judge scoring (phone or tablet)
```
┌──────────────────────────────────────┐
│ ← Panel 3 · G-204      CA1 · open    │
│ Team MJ26-IT-014 · Smart irrigation  │
│ ◉ Present  ◉ Present  ○ Absent       │  ← attendance per student
│ [📷 Take presentation photo]  ✔ taken │
├──────────────────────────────────────┤
│ Problem understanding (15)           │
│   Aditi   [ 12 ] ±   Good 10–12      │
│   Rahul   [ 12 ] ±                   │
│   Meena   [ 11 ] ±   [Apply to all]  │
│ Technology stack (15)                │
│   ...                                │
├──────────────────────────────────────┤
│ Remark for the team (required)       │
│ [ Clear problem; weak test plan... ] │
├──────────────────────────────────────┤
│ Aditi 54/75  Rahul 53/75  Meena 52/75│
│ Saved ✔ 10:42      [Submit team →]   │
└──────────────────────────────────────┘
```
- Every cell saves on blur with a status (Saving… / Saved / Couldn't save, tap to retry). Unsaved values are kept in
  `localStorage` so a dropped Wi-Fi connection loses nothing.
- "Submit team" checks: all students marked or marked absent, remark written, photo taken (if required). After submit,
  edits open a `ReasonDialog`.
- Team list for the room: slot order, status chips (Not started / In progress / Submitted), search for "Not in my room?"
  is **off** by default (only if the client wants it, as at InnoTech26).

### 5.4 Geocam capture
_Removed from the marking page on 9 Dec 2026 at the department's request; see 04-phase-4 as-built notes._
1. Tap "Take presentation photo" → browser asks for camera and location (first time only, with our explanation shown
   first: "We record where and when the presentation happened").
2. Live preview with an overlay preview (team, room, time). Gallery upload is not offered.
3. Location status chip: `Locating…` → `On campus ✔ (±18 m)` or `Outside campus ⚠` or `Location off ⚠`.
4. Capture → review → Use photo / Retake → upload with progress.
5. If location is unavailable the photo is still saved and flagged; the judge sees why.

### 5.5 Mentor: team progress sheet
- Table of review entries (newest first) with columns from the policy; "Add review" opens a side panel form with the
  previous targets pre-filled under "Action on previous targets".
- "Print for file" → A4 PDF with signature lines; "Export to Excel" for Google Sheets.

### 5.6 Department admin: allocation board
- Left: unallocated teams (filters: section, size, interdisciplinary). Right: approved bank entries with capacity
  (filters: domain, category, SDG, source).
- Assign by selecting a team and an entry (and by drag on desktop). Conflicts (entry full, similar title, team too
  small/large) show inline before saving.
- Bulk: import an allocation sheet (preview → commit).

### 5.7 Change request (student and approvers)
- Student: "Request a change" → choose kind (project, title, members) → fill new values → reason (required) → shows
  "If approved in Semester 6, 10% of your Phase I marks will be deducted" (when the switch is on) → submit.
- Approvers: `Stepper` with the four steps; each approver sees the diff (`DiffView`), the penalty that will apply, and
  decides with a remark. The last step offers "Exempt from penalty" with a reason (competent authority only).

### 5.8 Super admin: phase control
- Card per phase: state, dates, marking progress (e.g. "412 of 480 students fully marked"), missing marks by panel,
  flagged photos.
- Buttons: Open · Close · Publish. Publish opens a review: counts, incomplete students (must be resolved or confirmed),
  a sample of what a student sees, then a `ReasonDialog`-style confirmation typing the phase name.

### 5.9 Results (student)
- Per phase: total and status; expand to each component and criterion, the assessor role (Judge / Supervisor), the
  remark, the time it was given; penalties as separate lines; "How this was calculated" link.
- Per-judge or averaged display follows C5.

### 5.10 Developer console
- SQL editor (monospace, history, saved snippets), results grid with export; banner "READ ONLY" in green, or
  "WRITE MODE" in red with reason box, preview of affected rows, Commit / Cancel.

## 6. States and feedback
| State | Pattern |
|---|---|
| Loading | skeleton matching the layout, never a blank page; spinner only inside buttons |
| Empty | `EmptyState` with one sentence of why and one action ("No submissions yet. Upload the report →") |
| Error | `Notice tone="error"` saying what failed and what to do, with Retry; never raw error text |
| Saving | inline "Saving… / Saved ✔ / Couldn't save — Retry" |
| Success | toast for small actions; a confirmation page for big ones (publish, apply change) |
| Locked / closed | read-only view with a line saying why and who can unlock |
| No permission | "You don't have access to this page" with the reason (e.g. "Phase not open yet") |

## 7. Notifications (in-app and email)
| Event | Who | Channel |
|---|---|---|
| Allocated to a project / team change applied | team members, mentor | in-app + email |
| Proposal returned / approved | team | in-app + email |
| Deadline in 3 days and 1 day | team (if not submitted) | in-app + email |
| Presentation slot set or changed | team, panel judges | in-app + email |
| Scoring window opens tomorrow / closes in 24 h | judges, mentors with marks pending | in-app + email |
| Rejection | every member | in-app + email + banner |
| Results published | students of that phase | in-app + email |
| Change request needs your decision | the approver of the current step | in-app + email (digest for admins) |
| Progress sheet overdue | mentor | in-app weekly digest |

## 8. Accessibility (WCAG 2.2 AA)
- Contrast ≥ 4.5:1 text, 3:1 UI; focus ring always visible (2 px orange + offset).
- Touch targets ≥ 44 × 44 px; no hover-only actions.
- Every form field has a visible label; errors linked with `aria-describedby`; live regions for save status.
- Status never by colour alone (icon + word). Tables have real headers; large tables have a card view on phones.
- Keyboard: tab order follows layout; `ScoreInput` supports arrow keys; dialogs trap focus and close on Escape.
- Respects `prefers-reduced-motion`.

## 9. Copy guide
- Sentence case, short sentences, active voice: "Your report was returned. Dr. Sharma wrote: …"
- Dates in IST, written out: "Tue 10 Mar, 10:30 am". Relative only for near deadlines ("in 3 days").
- Marks always "12 / 15", never bare numbers.
- Never blame the user; say what to do next.

## 10. Quality bar for every screen (definition of done)
- Works at 360 px and 1280 px; tested on Android Chrome and desktop Chrome/Edge/Safari.
- Loading, empty, error, locked and no-permission states designed.
- Keyboard and screen-reader pass (axe in Playwright tests: no serious violations).
- Copy reviewed against §9. Lighthouse performance ≥ 90 on the student home on a mid phone profile.

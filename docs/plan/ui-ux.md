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

### 2.1 Tokens (Tailwind v4 `@theme`)
| Token | Value | Use |
|---|---|---|
| `--color-navy-900` | `#0F2E4D` | headings, primary buttons, top bar |
| `--color-navy-700` | `#1D4A75` | links, active nav |
| `--color-accent-500` | `#E8711C` | KIET orange: highlights, the one call to action per screen, focus ring |
| `--color-accent-600` / `-700` | `#C25A10` / `#A34A0C` | orange **buttons and text**: white on `#E8711C` is only 3.1:1 (fails AA 4.5:1), on `#C25A10` 5.9:1; 700 is the hover. `#E8711C` stays for the focus ring and decoration (3:1 is enough for UI) |
| `--color-ink` | `#1F2937` | body text |
| `--color-muted` | `#5B6472` | secondary text |
| `--color-line` | `#D9DEE5` | borders |
| `--color-surface` | `#F3F6F9` | page background, table stripes |
| Status: good / warning / serious / critical | `#2F8F55` / `#B7791F` / `#C2410C` / `#B91C1C` | **only** for status, always with an icon and a word |
| Radius | 12 px cards, 8 px inputs, full for pills | |
| Shadow | none on cards (1 px ring instead), small on dialogs and menus | |
| Spacing | 4 px grid; page padding 16 px phone, 24 px tablet, 32 px desktop | |

Dark mode: tokens redefined under `prefers-color-scheme: dark` for the student area (students use phones at night);
staff area light only in Phase 1–4, dark added in Phase 5 if time allows.

### 2.2 Type
- Inter (self-hosted, no external font request), with `font-variant-numeric: tabular-nums` for every mark and count.
- Sizes: 12 (meta), 14 (body on dense tables), 16 (body), 18 (card titles), 24 (page title), 32 (big numbers).
- Line length ≤ 75 characters for reading text (proposal, remarks).

### 2.3 Iconography and imagery
- lucide-react (as InnoTech26). KIET logo in the top bar and on PDFs. No stock photos.

## 3. Components

Copy from InnoTech26 `admin-panel/components/ui/` and keep their API: `Button`, `Checkbox`, `Dialog`, `EmptyState`,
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
- **Rejections** appear as a red banner at the top for every member until they open it, then stay in the Timeline.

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

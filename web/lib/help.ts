import type { RoleName } from "@/lib/api/types";

/**
 * Help pages (Phase 5 step 6; ui-ux §2 plain English). Short answers to "how do I…", written from what the portal does,
 * so a change to a rule means a change here in the same commit. Staff topics list the roles they are for.
 */
export type HelpTopic = { id: string; title: string; steps: string[]; note?: string; roles?: RoleName[] };

export const STUDENT_HELP: HelpTopic[] = [
  {
    id: "team",
    title: "Your team and project",
    steps: [
      "While team registration is open, open My team (or Home, then Form your team). Your leader starts a team request with the other members' roll numbers.",
      "Each member accepts the invitation. When everyone has, the leader sends it, and your project coordinator approves it and creates the team.",
      "Once your team exists, only your coordinator can change it, through a change request.",
      "Home shows your team, your project, your mentor and what is due next. Your team belongs to your leader's department.",
      "You see contact details only for your own team and your mentor.",
    ],
  },
  {
    id: "ideas",
    title: "Choosing project ideas",
    steps: [
      "Open Project ideas to read the approved Project Bank.",
      "While preferences are open, your team ranks the ideas it wants. Any member can change the list until it closes.",
      "Your coordinator allocates from the preferences. An idea can only take as many teams as it allows.",
    ],
  },
  {
    id: "schedule",
    title: "Your schedule and presentations",
    steps: [
      "Home and Schedule list what is next: your presentation slot, deadlines and your department's events.",
      "Open an event for its time, place and your team's slot. Add to calendar saves it on your phone or laptop.",
      "You get a notification and an email when an event is published or changes, and a reminder the day before.",
      "At a marked presentation or review, your assessors mark you present and give marks. You see them on the event and under Results once they are released.",
    ],
    note: "Your team belongs to your team leader's department: you are invited to that department's events.",
  },
  {
    id: "proposal",
    title: "Writing the proposal",
    steps: [
      "Open your team, then Proposal. Any member can edit it. It saves as you type.",
      "Send it for review once every required section is filled.",
      "If it comes back with a remark, edit and send again. Earlier versions are kept.",
    ],
    note: "A rejection shows as a red banner for every member until each of you opens it.",
  },
  {
    id: "submissions",
    title: "Uploading work",
    steps: [
      "Open your team, then Submissions, and choose the slot (report, presentation, code link…).",
      "Each upload is a new version. Uploads after the due date are marked late, or refused if the slot takes no late work.",
      "Files are checked by what they contain, not just their name: a renamed file is refused.",
      "Your mentor accepts, returns or rejects each submission. You get a notification either way.",
    ],
  },
  {
    id: "progress",
    title: "Progress sheet and notes",
    steps: [
      "Your supervisor adds an entry to the progress sheet after each review. You can read it on your team page.",
      "Notes your mentor shares with the team appear there too.",
    ],
  },
  {
    id: "changes",
    title: "Asking for a change",
    steps: [
      "To change your project, title, members or mentor, open your team and raise a change request with your reason.",
      "It goes through your supervisor, then the department, then the final approver. Any of them can reject it, with a remark.",
      "Before you send it, the portal shows any penalty the change would carry under the policy.",
    ],
  },
  {
    id: "results",
    title: "Results",
    steps: [
      "Remarks appear only after the department publishes a review. You get a notification when they do.",
      "You see your assessors' remarks on each part. Marks are kept by the department and are not shown to students.",
      "If you were absent or on leave, the judges do not mark you: your guide gives your marks for that review. Speak to them.",
      "Your attendance at each review shows at the top of the page as soon as the panel marks it. If you were marked absent and were there, tell your guide or the project coordinator the same day.",
      "Download PDF saves your remarks.",
    ],
  },
  {
    id: "account",
    title: "Signing in and out",
    steps: [
      "Sign in with your KIET Google account. Personal Google accounts are refused.",
      "No account yet? Sign in anyway: while your department has registration open, you can choose Register for an account. Fill in your roll number, batch and section; your class coordinator or department checks them and you get an email when your account opens.",
      "Signing out ends your session on every device. Do that on shared lab computers.",
      "Notifications (the bell) list everything that needs you. Important ones are also emailed.",
    ],
  },
];

const ADMINS: RoleName[] = ["super_admin", "dean", "dept_admin", "project_coordinator"];

export const STAFF_HELP: HelpTopic[] = [
  {
    id: "roles",
    title: "Roles and the acting-as switch",
    steps: [
      "If you hold more than one role, choose one under Acting as. The menu and pages follow that role.",
      "Everything you change is in the activity log with your name. Some changes ask for a reason.",
      "Signing out ends your session on every device.",
    ],
  },
  {
    id: "judging",
    title: "Marking on an assessment day",
    roles: ["judge", "external_examiner"],
    steps: [
      "Open Marking. As a judge you see only the panels you are on, while marking is open.",
      "Open a team. Mark each student on each criterion. Marks save as you enter them.",
      "If a student is absent, mark them absent; if they have approved leave, mark them on leave. You do not mark them: their guide gives their marks.",
      "If you also guide a team on your panel, you mark it twice: your judge marks, which count like every judge's, and your guide marks. Submit once both are in.",
      "Add your remark and choose Submit team. If anything is missing, a pop-up lists it with a Fix button that takes you there.",
      "Once submitted, a pop-up confirms it with each student's total and a button to the next team. After that, any change needs a reason and is kept as a revision.",
    ],
  },
  {
    id: "mentoring",
    title: "Mentoring a team",
    roles: ["mentor"],
    steps: [
      "Teams lists the teams you mentor. Open one for its proposal, progress sheet, notes and submissions.",
      "Review the proposal: approve it, return it with a remark, or reject it. Students see your remark.",
      "Add a progress entry after each review. A change more than a day later needs a reason.",
      "Accept, return or reject each submission. A rejection is shown to every member of the team.",
      "As supervisor (guide) you give the guide marks. When marking opens, Marking lists your teams under As guide (the team page has a Mark button too). Your sheet shows only the guide's part, plus every part for a student who was absent: the judges' part of the students who presented is the panel's, even if you are a judge on another panel or a super admin. Mark each student, write a remark for the team and choose Submit team.",
      "To see what the panel gave your students, open the team and choose Marks, or in Marking choose See the panel's marks and remarks under the team: each judge's marks per criterion and their remarks, in a table. You can read them; you cannot change a judge's mark.",
      "A change you make to a mark after submitting needs a reason, and the project coordinator is emailed about it.",
    ],
  },
  {
    id: "section",
    title: "Your section",
    roles: ["class_coordinator"],
    steps: [
      "My section shows every student and team in your section: proposal state, last review and any rejections.",
      "Open a team to see its project and mentor and to contact its members.",
    ],
  },
  {
    id: "bank",
    title: "Project Bank",
    roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "committee_member", "mentor"],
    steps: [
      "Anyone on the staff side can propose an idea. Only the person who wrote it can send it for review.",
      "Before saving, the portal shows similar titles from the bank and from earlier teams.",
      "Mini topics are recommended by the steering committee, then approved by the Dean. Major ideas are approved by the Dean.",
      "Retire an idea when it should take no more teams. Teams already on it keep it.",
    ],
  },
  {
    id: "teams",
    title: "Forming teams and allocating projects",
    roles: ADMINS,
    steps: [
      "Teams, then Form a team: pick the programme run and the students. Team sizes come from the run's settings.",
      "A team belongs to its leader's department, so the leader is a student of the run's department. Students of other departments can be members.",
      "Allocation shows each team's ranked preferences. Allocate a bank idea and a supervisor to each team.",
      "Teams can also be imported from a spreadsheet under Imports. An import can be undone.",
      "To add a student to a team, open the team and choose Add a student. A student already in another team is moved, with your reason logged on both teams.",
      "A student missing from the imported sheets: Add a student, then Add a new student (super admins and department admins). Leave the roll number blank if you don't have it yet.",
      "Open a team and choose Marks to see every review's marks: who has marked, each student's total, and what is still waiting.",
    ],
  },
  {
    id: "registration",
    title: "Student registration and team requests",
    roles: [...ADMINS, "class_coordinator"],
    steps: [
      "Registration, then Windows: set when account registration and team registration open and close for each programme run. Close now ends one early.",
      "Account requests: check each student's name, roll number, batch and section against the University's records. Choose several and approve them together; reject with a reason so the student can correct it.",
      "Team requests: a leader's request reaches you once every member has accepted. Approve it to create the team (for a Mini team you can choose its steering committee), or say what to change.",
      "Tracking shows who is in a team, in a request or in neither. Download it as Excel, or message the students without a team.",
    ],
    note: "Class coordinators see and decide only their own section's account requests. Excel imports still work for whole batches.",
  },
  {
    id: "messages",
    title: "Messages and reminders",
    roles: [...ADMINS, "class_coordinator", "mentor"],
    steps: [
      "Messages: choose who gets it (a run, the students of a run without a team, a section, a batch, the department, or chosen teams found by code, title or a member). A guide chooses among the teams they guide. The count shows before you send.",
      "Write a subject and what students should do next. The toolbar adds bold, italic, bulleted and numbered lists, and links. Add a button to a portal page such as /team/ if it helps.",
      "Preview email shows the email exactly as students get it. Send a test to me emails it to you alone, so you can check it in your inbox first.",
      "Replies to the email come to your own address.",
      "Each student gets it under notifications and by email. Sent lists what was sent, by whom and to how many.",
      "Pending marking (super admin, dean, department admin, project coordinator): choose the run and the review (with one open review it is chosen for you). It lists every judge and guide whose marks are not all in, with the students they still have to mark. Untick anyone you do not want to remind, add a note such as the last day, and press Remind. Each person gets one email listing their teams and students; the dean and you get the whole list. You can remind again later; the list shows when each person was last reminded.",
      "Absent students (super admin, department admin, project coordinator): choose the run and the review, check who was absent, add a note if you like, and email each absent student, their guides and the dean in one go. A student is emailed once per review.",
      "Both are also on the staff home page (Emails and reminders) and in Assessment, on the review's Marking and results view (Send reminders).",
    ],
    note: "You can send up to 20 messages an hour.",
  },
  {
    id: "change-requests",
    title: "Change requests",
    roles: ["super_admin", "dean", "dept_admin", "project_coordinator", "mentor", "committee_member"],
    steps: [
      "Change requests lists the requests waiting for you. Recommend or reject each, with a remark.",
      "The final approver sees the penalty the policy sets and may exempt it, with a reason.",
      "After final approval, an admin applies the change. That is when the penalty is recorded.",
    ],
  },
  {
    id: "assessment",
    title: "Running an assessment",
    roles: ADMINS,
    steps: [
      "Phases and submissions: create the phase, then its upload slots and due dates.",
      "Assessment: apply the rubric, make panels, add judges and assign teams (Auto-fill helps).",
      "Open the phase to start marking and close it when marking is done. Watch the progress view in between.",
      "Publishing (super admin) asks you to type the phase name. Students are notified and see only what was published.",
      "Results as Excel, beside the marking progress, downloads every student's parts and total. Incomplete totals are left empty.",
      "Clashes in time warns when two panels or an event share a room or a judge at the same time.",
    ],
    note: "Marks are never filled in. A missing mark stays missing until its assessor enters it.",
  },
  {
    id: "events",
    title: "Scheduling presentations and other events",
    roles: ["super_admin", "dean", "dept_admin", "project_coordinator"],
    steps: [
      "Events, then New event: choose the kind, the department and, for a presentation, its assessment phase. It saves as a draft.",
      "The event page shows how many students it reaches and any room clash. Publish tells them all by notification and email.",
      "Linked to a phase, each team is told its own panel, room and time. Everyone is reminded the day before.",
      "Changing the time or place of a published event, or cancelling it, needs a reason. Everyone is told again with it.",
      "Upcoming lists events by day; Month shows them on a calendar (choose a day to see it in full). Reviews being judged under Assessment show at the top and on the calendar.",
    ],
    note: "A team's members from other departments are invited to the events of the team's department.",
  },
  {
    id: "event-attendance",
    title: "Attendance and marks at an event",
    steps: [
      "To mark an event, tick Assessors give marks when you create it and choose the total (50, 80, 100 or any number). Criteria are optional and must add up to it.",
      "Add the assessors on the event page. They are told, and the event appears in their Events.",
      "The sheet opens an hour before the start: mark each student Present, Absent or Leave, or Mark the rest present. Download the attendance PDF for signing.",
      "Each assessor gives every present student marks per criterion and an optional remark. Students absent or on leave are not marked by the judges; their guide gives every mark for them.",
      "Release marks when they are in: students are told and see the remarks (never the marks). Later changes need a reason.",
      "Overview (All departments for the super admin) shows every event's attendance, assessors and marking progress.",
    ],
    note: "A presentation linked to an assessment phase is marked on the judging screen with the phase's rubric instead.",
  },
  {
    id: "records",
    title: "Insights, KPIs, feedback and the activity log",
    roles: ADMINS,
    steps: [
      "Home shows your department (or, for the super admin, the University) at a glance: people, teams, assessment progress, registration, team projects and the Project Bank, and what is coming up. Click a number to open its page.",
      "Insights shows teams, ideas, proposals, mentor load, events and activity as charts. Hover or tab to a bar for its numbers, or choose Show table.",
      "KPIs shows each policy target, its status and a 30-day trend. Open a tile to see the teams behind it.",
      "Feedback collects ratings and comments per phase. Download them as a spreadsheet.",
      "The activity log lists every change: who, what, when and why. Nobody can edit or delete it.",
    ],
  },
];

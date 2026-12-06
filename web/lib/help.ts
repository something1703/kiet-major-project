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
      "Your project coordinator forms teams and allocates projects. You cannot change your own team.",
      "Home shows your team, your project, your mentor and what is due next.",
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
      "Results appear only after the department publishes them. You get a notification when they do.",
      "Each total is worked out from your assessors' marks. A missing mark shows as awaiting marks, never as zero.",
      "If you were absent, the result says absent.",
    ],
  },
  {
    id: "account",
    title: "Signing in and out",
    steps: [
      "Sign in with your KIET Google account. Personal Google accounts are refused.",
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
      "Open Judging. You see only the panels you are on, while marking is open.",
      "Open a team. Mark each student on each criterion. Marks save as you enter them.",
      "If a student is absent, mark them absent. They get no marks, not a zero.",
      "Take the presentation photo. It records the time and place; a warning never blocks your marks.",
      "Add your remark and choose Submit team. After that, any change needs a reason and is kept as a revision.",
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
      "As supervisor you also mark the supervisor component on the team's sheet.",
    ],
  },
  {
    id: "section",
    title: "Your section",
    roles: ["class_coordinator"],
    steps: [
      "My section shows every student and team in your section: proposal state, last review and any rejections.",
      "Open a team to see its timeline and contact its members.",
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
      "Teams, then New team: pick the programme run and the students. Team sizes come from the run's settings.",
      "Allocation shows each team's ranked preferences. Allocate a bank idea and a supervisor to each team.",
      "Teams can also be imported from a spreadsheet under Imports. An import can be undone.",
    ],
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
    ],
    note: "Marks are never filled in. A missing mark stays missing until its assessor enters it.",
  },
  {
    id: "records",
    title: "KPIs, feedback and the activity log",
    roles: ADMINS,
    steps: [
      "KPIs shows each policy target, its status and a 30-day trend. Open a tile to see the teams behind it.",
      "Feedback collects ratings and comments per phase. Download them as a spreadsheet.",
      "The activity log lists every change: who, what, when and why. Nobody can edit or delete it.",
    ],
  },
];

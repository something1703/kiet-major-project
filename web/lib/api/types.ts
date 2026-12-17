/**
 * Shapes the API returns (server/app/schemas). Written by hand for Phase 1; generated from the OpenAPI schema with
 * openapi-typescript once the API grows (architecture §9).
 */

export type SessionResponse = { token: string; expires_at: string };

export type Role = {
  id: string;
  role: RoleName;
  scope_type: "university" | "department" | "section" | "committee" | "panel" | "team";
  scope_id: string | null;
  /** "IT", "IT 2024 · B", "University". */
  scope_label: string;
  programme: "mini" | "major" | null;
  granted_at: string | null;
};

export type RoleName =
  | "super_admin"
  | "dean"
  | "dept_admin"
  | "project_coordinator"
  | "class_coordinator"
  | "mentor"
  | "committee_member"
  | "judge"
  | "external_examiner";

export type Person = {
  id: string;
  kind: "student" | "faculty" | "external";
  name: string;
  roll_no: string | null;
  employee_no: string | null;
  department: string | null;
  batch: string | null;
  section: string | null;
  active: boolean;
};

export type PersonDetail = Person & { email: string | null; phone: string | null; roles: Role[] };

export type Consent = { required: boolean; version: string; text: string; accepted_at: string | null };

export type Me = { person: PersonDetail; consent: Consent };

export type DevPerson = { email: string; name: string; kind: Person["kind"]; department: string | null; roles: RoleName[] };

export type ImportKind = {
  name: "departments" | "sections" | "faculty" | "students" | "roles" | "bank" | "teams";
  title: string;
  columns: { key: string; header: string; required: boolean; help: string; example: string }[];
  instructions: string[];
};

export type ImportBatch = {
  id: string;
  kind: ImportKind["name"];
  status: "previewed" | "committed" | "undone" | "failed";
  file_name: string;
  created_at: string;
  committed_at: string | null;
  undone_at: string | null;
  rows_total: number;
  rows_ok: number;
  rows_error: number;
  counts: { create?: number; update?: number; unchanged?: number };
  file_problems: string[];
  problems: { row: number; column: string | null; message: string }[];
  problem_count: number;
  sample: {
    row: number;
    action: "create" | "update" | "unchanged";
    entity: string;
    label: string;
    /** Changed fields in words: {"Section": ["IT 2024 · A", "IT 2024 · B"]}. */
    shown: Record<string, [string | null, string | null]>;
  }[];
};

export type Department = { id: number; code: string; name: string; active: boolean };

export type Section = { id: string; name: string; batch: string; admission_year: number; department_id: number; label: string };

export type PeoplePage = { items: Person[]; total: number };

export type RoleAssignInput = {
  person_id: string;
  role: RoleName;
  scope_type: Role["scope_type"];
  scope_id: string | null;
  programme: "mini" | "major" | null;
};

export type LogEntry = {
  id: number;
  at: string;
  actor_id: string | null;
  actor_label: string;
  actor_role: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  team_id: string | null;
  department_id: number | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  reason: string | null;
  /** Super admins only. */
  ip: string | null;
};

export type LogPage = { items: LogEntry[]; total: number };

export type DepartmentSetting = Department & { people: number };

export type Term = { id: string; name: string; starts_on: string; ends_on: string; current: boolean };

export type Flag = { key: string; description: string; enabled: boolean; note: string; updated_at: string | null };

export type Freeze = { on: boolean; reason: string | null; by: string | null; at: string | null };

// ---------- Project Bank (Phase 2 step 2) ----------

export type BankStatus = "draft" | "submitted" | "in_review" | "returned" | "approved" | "rejected" | "retired";

export type BankEntry = {
  id: string;
  code: string;
  programme: "major" | "mini";
  title: string;
  department_id: number;
  department: string;
  source: string;
  category: string;
  domain: string;
  status: BankStatus;
  interdisciplinary: boolean;
  sdgs: number[];
  tags: string[];
  max_teams: number;
  taken: number;
  proposed_by: string | null;
  updated_at: string;
};

export type IndustryMentor = { name: string; organisation: string; email: string | null; phone: string | null };

export type SimilarityOverride = { matched_ref: string; matched_title: string; score: number; reason: string; approved_by: string; created_at: string };

export type BankEntryDetail = BankEntry & {
  problem_statement: string;
  required_skills: string[];
  expert_faculty: { id: string; name: string }[];
  industry_mentor: IndustryMentor | null;
  participating_departments: number[];
  sdg_not_applicable: boolean;
  expected_outcomes: string[];
  committee_id: string | null;
  committee: string | null;
  external_source: string | null;
  proposed_by_id: string | null;
  recommended_by: string | null;
  recommended_at: string | null;
  review_remark: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  similarity_reason: string | null;
  created_at: string;
  overrides: SimilarityOverride[];
  can_edit: boolean;
  can_submit: boolean;
  can_review: boolean;
  can_retire: boolean;
  can_override_similarity: boolean;
  awaiting_dean: boolean;
};

export type BankPage = { items: BankEntry[]; total: number };

export type BankFilters = {
  programme?: string;
  department?: number;
  status?: string;
  source?: string;
  category?: string;
  tag?: string;
  sdg?: number;
  q?: string;
  mine?: boolean;
  to_review?: boolean;
  committee?: string;
  limit?: number;
  offset?: number;
};

/** What the form sends. On an edit only changed fields are sent, with a reason when the server needs one. */
export type BankInput = {
  title?: string;
  programme?: "major" | "mini";
  source?: string;
  category?: string;
  department_id?: number;
  problem_statement?: string;
  domain?: string;
  required_skills?: string[];
  expert_faculty?: string[];
  industry_mentor?: IndustryMentor | null;
  interdisciplinary?: boolean;
  participating_departments?: number[];
  sdgs?: number[];
  sdg_not_applicable?: boolean;
  expected_outcomes?: string[];
  external_source?: string | null;
  committee_id?: string | null;
  max_teams?: number;
  reason?: string;
};

/** status "team" marks a team title (earlier batches) rather than a bank entry. */
export type SimilarTitle = { ref: string; code: string; title: string; department: string; status: BankStatus | "team"; score: number };

/** employee_no: the staff number, which tells apart two faculty of the same name. */
export type FacultyChoice = { id: string; name: string; department: string | null; employee_no?: string | null };

// ---------- Programmes and committees (Phase 2 step 1) ----------

export type Batch = { id: string; department_id: number; admission_year: number; name: string };

export type ProgrammeRun = {
  id: string;
  programme: "major" | "mini";
  batch_id: string;
  batch: string;
  admission_year: number;
  department_id: number;
  department: string;
  name: string;
  team_min: number;
  team_max: number;
  team_preferred: number | null;
  penalty_project_on: boolean;
  penalty_members_on: boolean;
  status: "planned" | "active" | "closed";
  semester_now: number;
};

export type RunInput = Partial<Omit<ProgrammeRun, "id" | "batch" | "admission_year" | "department_id" | "department" | "semester_now">> & { reason?: string };

export type PenaltyRule = { id: string; programme: string; semester: number; percent: string; applies_to: "project" | "title" | "members"; updated_at: string };

export type Committee = {
  id: string;
  department_id: number;
  department: string;
  programme: "major" | "mini";
  kind: "steering" | "department_project";
  domain: string | null;
  name: string;
  members: { role_id: string; person_id: string; name: string; department: string | null }[];
  pool: number;
};

export type PolicyValue = { key: string; description: string; kind: "number" | "date"; value: number | string | null; updated_at: string | null };

// ---------- Teams (Phase 2 steps 4-6) ----------

export type TeamStatus = "forming" | "active" | "withdrawn" | "completed";
export type InterdisciplinaryType = "inter_dept_students" | "cross_dept_cosupervisor" | "cross_dept_adoption";

export type Team = {
  id: string;
  code: string;
  programme: "major" | "mini";
  department_id: number;
  department: string;
  title: string;
  status: TeamStatus;
  bank_entry_id: string | null;
  bank_code: string | null;
  committee_id: string | null;
  committee: string | null;
  members: { name: string; roll_no: string | null; role: "leader" | "member"; department: string | null }[];
  mentors: { name: string; kind: "supervisor" | "co_supervisor" }[];
  interdisciplinary_type: InterdisciplinaryType | null;
  interdisciplinary_confirmed: boolean;
  updated_at: string;
};

export type TeamPage = { items: Team[]; total: number };

export type TeamMemberDetail = {
  person_id: string;
  name: string;
  roll_no: string | null;
  department: string | null;
  section: string | null;
  role: "leader" | "member";
  joined_at: string;
  left_at: string | null;
  left_reason: string | null;
  email: string | null;
  phone: string | null;
};

export type TeamMentorDetail = {
  id: string;
  person_id: string;
  name: string;
  kind: "supervisor" | "co_supervisor";
  department: string | null;
  from_at: string;
  contribution: string | null;
  email: string | null;
  phone: string | null;
};

export type TeamDetail = Team & {
  run_id: string;
  run: string;
  team_min: number;
  team_max: number;
  team_preferred: number | null;
  size_exception_reason: string | null;
  bank_entry: { id: string; code: string; title: string; domain: string; sdgs: number[] } | null;
  member_details: TeamMemberDetail[];
  past_members: TeamMemberDetail[];
  mentor_details: TeamMentorDetail[];
  interdisciplinary_claim: string | null;
  interdisciplinary_confirmed_by: string | null;
  interdisciplinary_confirmed_at: string | null;
  interdisciplinary_remark: string | null;
  created_at: string;
  contacts_shown: boolean;
  can_edit: boolean;
  /** The project title: the team's guide or a super admin only (11 Dec 2026). */
  can_edit_title?: boolean;
  /** The members' details (name, roll number, phone): the team's guide or a super admin (11 Dec 2026). */
  can_edit_students?: boolean;
  /** Add a student missing from the imported sheets: a super admin or the department admin (12 Dec 2026). */
  can_add_student?: boolean;
  admission_year?: number | null;
  can_allocate: boolean;
  can_assign_mentor: boolean;
  can_confirm_interdisciplinary: boolean;
};

export type TeamFilters = {
  programme?: string;
  department?: number;
  run?: string;
  status?: string;
  section?: string;
  unallocated?: boolean;
  mine?: boolean;
  q?: string;
  limit?: number;
  offset?: number;
};

/** team_code: the team they are in already (searching with include_teamed): adding them moves them (12 Dec 2026). */
export type EligibleStudent = { id: string; name: string; roll_no: string | null; department: string | null; section: string | null; team_code?: string | null };

/** One student added by hand, missing from the imported sheets (12 Dec 2026). */
export type NewStudent = { name: string; roll_no: string; email: string; phone: string | null; section_id: string; reason: string };

export type GridTeam = { id: string; code: string; title: string; status: TeamStatus; mentor: string | null; proposal: string | null; last_review: string | null; rejections: number };
export type SectionGrid = {
  section: string;
  students: { id: string; name: string; roll_no: string | null; active: boolean; mini: GridTeam | null; major: GridTeam | null }[];
};

// ---------- Notifications (Phase 2 step 8) ----------

export type NotificationItem = { id: string; kind: string; title: string; body: string; link: string | null; read_at: string | null; created_at: string };
export type NotificationPage = { items: NotificationItem[]; total: number; unread: number };

// ---------- Change requests (Phase 2 step 7) ----------

export type ChangeKind = "project" | "title" | "members" | "mentor";

export type ChangeRequest = {
  id: string;
  team_id: string;
  team_code: string;
  kind: ChangeKind;
  payload: Record<string, unknown>;
  reason: string;
  requested_by: string | null;
  status: "pending" | "approved" | "rejected" | "applied" | "withdrawn";
  created_at: string;
  steps: { step_no: number; role: string; decided_by: string | null; decision: string | null; remark: string | null; decided_at: string | null; current: boolean }[];
  semester_at_decision: number | null;
  penalty_percent: string | null;
  penalty_if_approved_today: string | null;
  exempted: boolean;
  exemption_reason: string | null;
  applied_by: string | null;
  applied_at: string | null;
  can_decide: boolean;
  decisions: ("recommend" | "approve" | "reject")[];
  can_exempt: boolean;
  can_apply: boolean;
  can_withdraw: boolean;
};

export type TeamChanges = {
  requests: ChangeRequest[];
  penalties: { id: string; percent: string; active: boolean; change_request_id: string | null; waived_reason: string | null; created_at: string }[];
  can_raise: boolean;
  penalty_preview: Record<ChangeKind, { semester: number; percent: string | null; switch_on: boolean }>;
  can_waive: boolean;
};

export type Preferences = {
  open: boolean;
  max: number;
  can_edit: boolean;
  entries: { rank: number; id: string; code: string; title: string; max_teams: number }[];
  saved_at: string | null;
};

export type Suggestion = { team_id: string; team_code: string; bank_entry_id: string | null; code: string | null; title: string | null; rank: number | null };

// ---------- Mentoring and monitoring (Phase 3) ----------

export type TemplateSection = {
  key: string;
  title: string;
  kind: "text" | "sdg" | "co" | "outcome" | "milestones" | "roles" | "cosupervisor";
  guidance: string;
  min_words: number;
  required: boolean;
};

export type ProposalVersion = {
  id: string;
  version: number;
  status: "draft" | "submitted" | "returned" | "supervisor_approved" | "approved" | "rejected";
  sections: Record<string, unknown>;
  last_edited_by: string | null;
  submitted_by: string | null;
  submitted_at: string | null;
  updated_at: string;
};

export type ProposalView = {
  team_id: string;
  template: { sections: TemplateSection[] };
  template_version: number;
  proposal: ProposalVersion | null;
  versions: ProposalVersion[];
  reviews: { version: number; step: string; decision: string; remark: string | null; decided_by: string | null; decided_at: string }[];
  waiting_for: string | null;
  can_edit: boolean;
  can_submit: boolean;
  can_review: boolean;
  missing: string[];
};

export type ProgressEntry = {
  id: string;
  review_date: string;
  present: { id: string; name: string }[];
  work_reviewed: string;
  progress: string;
  guidance: string;
  targets: string;
  action_on_previous: string;
  remarks: string;
  next_review_date: string | null;
  author: string | null;
  created_at: string;
  updated_at: string;
};

export type ProgressSheet = { entries: ProgressEntry[]; last_review: string | null; overdue: boolean; overdue_weeks: number; can_write: boolean; previous_targets: string };

export type ProgressInput = {
  review_date: string;
  present: string[];
  work_reviewed: string;
  progress: string;
  guidance: string;
  targets: string;
  action_on_previous: string;
  remarks: string;
  next_review_date: string | null;
};

export type TeamNote = { id: string; body: string; visibility: "staff" | "team"; pinned: boolean; author: string | null; mine: boolean; created_at: string; updated_at: string };
export type TeamNotes = { notes: TeamNote[]; can_write_staff: boolean; can_write_team: boolean };

export type SubmissionVersion = {
  id: string;
  version: number;
  file_id: string | null;
  file_name: string | null;
  file_size: number | null;
  url: string | null;
  note: string | null;
  submitted_by: string | null;
  submitted_at: string;
  late: boolean;
  status: "submitted" | "accepted" | "returned" | "rejected";
  review_remark: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  resubmit_until: string | null;
};

export type TeamSlot = {
  id: string;
  kind: string;
  title: string;
  instructions: string;
  required: boolean;
  accepts: "file" | "url" | "both";
  allowed_types: string[];
  due_at: string | null;
  late_allowed: boolean;
  overdue: boolean;
  versions: SubmissionVersion[];
};

export type TeamSubmissions = { phases: { id: string; code: string; name: string; state: string; slots: TeamSlot[] }[]; can_upload: boolean; can_review: boolean };

/** A student's own attendance at one review (9 Dec 2026). "Not marked yet" is never listed. */
export type MyAttendance = {
  phase_id: string;
  phase: string;
  phase_state: "open" | "closed" | "published";
  /** The review is being marked or waits to be published. */
  current: boolean;
  team_id: string;
  team_code: string;
  status: "present" | "absent" | "leave";
  marked_at: string | null;
};

/** For a guide: students of one of their teams marked absent or on leave at a current review. */
export type TeamAbsence = {
  phase_id: string;
  phase: string;
  team_id: string;
  code: string;
  title: string | null;
  students: { id: string; name: string; roll_no: string | null; status: "absent" | "leave"; marked_at: string | null; marked_by: string | null }[];
};

export type RejectionBanner = { id: string; team_id: string; team_code: string; label: string; remark: string; rejected_by: string; rejected_at: string };

export type Timeline = {
  rejections: { id: string; label: string; remark: string; rejected_at: string; seen: boolean }[];
  events: { at: string; action: string; actor: string; role: string | null; after: Record<string, unknown>; reason: string | null }[];
};

export type PhaseItem = { id: string; code: string; name: string; state: string; opens_at: string | null; closes_at: string | null };
export type SlotItem = {
  id: string;
  phase_id: string;
  kind: string;
  title: string;
  instructions: string;
  required: boolean;
  accepts: "file" | "url" | "both";
  allowed_types: string[];
  due_at: string | null;
  late_allowed: boolean;
};
export type ProposalQueueItem = { proposal_id: string; team_id: string; team_code: string; title: string; version: number; step: string; submitted_at: string | null };

// ---------- Assessment (Phase 4) ----------

export type RubricCriterion = {
  id: string;
  title: string;
  max_marks: string;
  /** The department's advised range for this criterion: advice to the people marking, never a limit. */
  advised_min?: string | null;
  advised_max?: string | null;
  bands: { level: string; min: string; max: string }[];
};
export type RubricComponent = {
  id: string;
  name: string;
  assessor_kind: "panel" | "supervisor" | "external";
  max_marks: string;
  criteria: RubricCriterion[];
  /** On a marking sheet: the reader marks this part only for students absent at the review (as their guide). */
  absent_only?: boolean;
};

export type PhasePlan = {
  /** marking_note: the department's instructions to everyone marking the phase. */
  phase: { id: string; code: string; name: string; state: "draft" | "open" | "closed" | "published"; marking_note?: string | null };
  rubric: RubricComponent[];
  locked: boolean;
  /** The reader may write marking instructions and advised marks (marking.guide). */
  can_guide?: boolean;
  panels: {
    id: string;
    name: string;
    room: string | null;
    starts_at: string | null;
    /** Judges mark until this time (null: while the phase is open). */
    marks_close_at?: string | null;
    /** Instructions for this panel's judges only. */
    marking_note?: string | null;
    /** marks_until: extra time given to this judge. */
    judges: { id: string; name: string; is_chair: boolean; marks_until?: string | null }[];
    slots: { team_id: string; code: string; title: string; starts_at: string | null }[];
  }[];
  conflicts: string[];
  clashes?: string[];
};

/** A team the reader supervises (guides) in a phase open for marking: they give its supervisor (guide) marks. */
export type GuideTeam = {
  phase_id: string;
  phase: string;
  marking_note?: string | null;
  team_id: string;
  code: string;
  title: string | null;
  submitted: boolean;
  /** 17 Dec 2026: who gave every mark of the guide's part in the guide's place; the guide has nothing left to do. */
  given_for_you?: string[];
  /** Students absent or on leave at the review: their guide gives their marks. */
  absent?: number;
};

export type JudgePanel = {
  /** Instructions: for everyone marking the phase, and for this panel only. */
  marking_note?: string | null;
  panel_note?: string | null;
  panel_id: string;
  panel: string;
  room: string | null;
  phase_id: string;
  phase: string;
  state: string;
  /** The judge's own marking deadline, if one is set. */
  marks_until?: string | null;
  teams: { team_id: string; code: string; title: string; starts_at: string | null; submitted: boolean; conflict: boolean; guides?: boolean }[];
};

/** The rows of a phase's results download (results.xlsx and the PDF are made from the same rows). Blank = missing. */
export type ResultsTable = {
  title: string;
  subtitle: string;
  made: string;
  file: string;
  parts: number;
  /** How many judge columns follow the state (only when each judge's marks were asked for). */
  judges?: number;
  head: string[];
  rows: (string | number | null)[][];
};

export type MarkingSheet = {
  phase: { id: string; code: string; name: string; state: string; marking_note?: string | null };
  /** Instructions for the reader's panel only (judges). */
  panel_note?: string | null;
  team: { id: string; code: string; title: string; programme: "major" | "mini" };
  components: RubricComponent[];
  students: { id: string; name: string; roll_no: string | null; attendance: "present" | "absent" | "leave" | "unmarked" }[];
  marks: { id: string; criterion_id: string; student_id: string; value: string; version: number }[];
  remarks: { component_id: string; student_id: string | null; remark: string }[];
  submitted_at: string | null;
  demo_shown: boolean | null;
  can_attendance: boolean;
  marks_until?: string | null;
  /** The reader is the team's guide: they give every mark of a student absent at the review. */
  you_guide?: boolean;
  /** On the panel that judges this team (12 Dec 2026): a judge who also guides it gives both parts, kept apart. */
  you_judge?: boolean;
  /** 17 Dec 2026: the guide's part was given in full by a super admin in the guide's place (their names). */
  given_for_you?: string[];
  /** The reader gives the marks of students absent at the review: their guide, or a super admin. */
  marks_absent?: boolean;
  /** For a super admin: cells where every judge has marked, changed one judge at a time on the team's marks page. */
  filled?: { criterion_id: string; student_id: string; marks: { by: string; value: string }[] }[];
};

/** Every assessor's marks for a team, for a super admin to correct (GET /phases/{id}/teams/{id}/all-marks). */
export type AllMarks = {
  phase: { id: string; code: string; name: string; state: string };
  team: { id: string; code: string; title: string };
  /** Only a super admin corrects another assessor's mark; a guide or coordinator reads (12 Dec 2026). */
  can_correct?: boolean;
  /** Every assessor's remarks, on the whole team (student_id null) or on one student (12 Dec 2026). */
  remarks?: {
    assessor_id: string;
    by: string;
    role?: "judge" | "guide" | "judge_and_guide" | "admin" | "other";
    component_id: string;
    student_id: string | null;
    remark: string;
    at: string;
  }[];
  components: RubricComponent[];
  students: { id: string; name: string; roll_no: string | null; attendance?: "present" | "absent" | "leave" | "unmarked" }[];
  /** The team's guide (current supervisor), who gives the marks of students absent at the review. */
  guides?: string[];
  /** role: a panel judge of the team, its guide, or both (their parts are shown apart). */
  assessors: { id: string; name: string; submitted_at: string | null; role?: "judge" | "guide" | "judge_and_guide" | "admin" | "other" }[];
  marks: {
    id: string;
    criterion_id: string;
    student_id: string;
    assessor_id: string;
    value: string;
    version: number;
    history: { old: string | null; new: string | null; reason: string; by: string; at: string }[];
  }[];
};

export type StudentResult = {
  rejected: string | null;
  student_id: string;
  name: string;
  roll_no: string | null;
  absent: boolean;
  on_leave?: boolean;
  complete: boolean;
  total: string | null;
  max_marks: string;
  components: {
    id: string;
    name: string;
    max_marks: string;
    score: string | null;
    criteria: { id: string; title: string; max_marks: string; required: number; given: number; score: string | null }[];
    remarks: { by: string; remark: string; at: string; for_student: boolean }[];
  }[];
};

/** A team's marks in every review that has opened (the team page's Marks tab; staff who may see unpublished marks). */
export type TeamMarks = {
  team_id: string;
  /** May open each judge's marks and remarks (marks.view_each): admins and the team's guide (12 Dec 2026). */
  can_see_each?: boolean;
  phases: {
    id: string;
    code: string;
    name: string;
    state: "open" | "closed" | "published";
    published_at: string | null;
    markers: { name: string; judge: boolean; state: "submitted" | "marking" | "not_started"; submitted_at: string | null }[];
    students: StudentResult[];
  }[];
};

/** Students marked absent or on leave at a review, their guides and dean, and who has been emailed (11 Dec 2026). */
export type PhaseAbsences = {
  phase_id: string;
  phase: string;
  state: string;
  /** False when this server writes email to its log only: notifications in the portal still arrive. */
  email_on: boolean;
  deans: string[];
  teams: {
    team_id: string;
    code: string;
    title: string;
    guides: { name: string; kind: string }[];
    students: { id: string; name: string; roll_no: string | null; active: boolean; status: "absent" | "leave"; marked_at: string | null; emailed_at: string | null }[];
  }[];
  sent: { at: string; by: string; students: number; recipients: number; include_leave: boolean }[];
};

/** Judges and guides who still have marks to give at a review, and when each was last reminded (12 Dec 2026). */
export type PendingMarks = {
  phase_id: string;
  phase: string;
  state: string;
  email_on: boolean;
  deans: string[];
  people: {
    person_id: string;
    name: string;
    email: string;
    active: boolean;
    reminded_at: string | null;
    teams: {
      team_id: string;
      code: string;
      title: string | null;
      as: "guide" | "judge";
      /** Students whose marks from this person are still missing; empty: every mark is in but the sheet is not submitted. */
      students: { id: string; name: string; roll_no: string | null; absent: boolean }[];
    }[];
  }[];
  teams_without_guide: string[];
  sent: { at: string; by: string; people: number; recipients: number }[];
};

export type MarkingReminderResult = { people: number; deans: number; emails: number; email_on: boolean; teams_without_guide: string[] };

export type AbsenceEmailResult = { students: number; guides: number; deans: number; emails: number; email_on: boolean; teams_without_guide: string[] };

export type MarkingProgress = {
  phase: { id: string; code: string; name: string; state: string };
  teams: {
    team_id: string;
    code: string;
    /** Students who presented (absent and on-leave students are counted apart). */
    students: number;
    complete_students: number;
    /** Judging state, over the students who presented. */
    state: "complete" | "partial" | "missing";
    submitted_by: string[];
    waiting_for?: string[];
    /** Students absent or on leave, and how many of them their guide has marked. */
    absent?: number;
    absent_marked?: number;
    guide?: string[];
    /** The guide's own part, apart from the judges: none (no such part), no_guide, waiting, marking or submitted. */
    /** given_for_guide (17 Dec 2026): a super admin gave every mark of the guide's part; guide_given_by names them. */
    guide_state?: "none" | "no_guide" | "waiting" | "marking" | "submitted" | "given_for_guide";
    guide_given_by?: string[];
    /** [marks given, marks needed] by the guide: their part for the students who presented, every part for those absent. */
    guide_marks?: [number, number];
  }[];
};

/** A student's published reviews: their assessors' remarks on each part, never a mark or a total (11 Dec 2026). */
export type MyResults = {
  phases: {
    phase: string;
    code: string;
    version: number;
    published_at: string;
    absent: boolean;
    on_leave: boolean;
    rejected: string | null;
    parts: { name: string; remarks: { by: string; remark: string; at: string }[] }[];
  }[];
};

// ---------- KPIs (Phase 5) ----------

export type KpiTile = {
  key: string;
  label: string;
  numerator: number;
  denominator: number;
  value: number | null;
  target: number;
  direction: "at_least" | "at_most";
  status: "met" | "below" | "none";
  trend: { date: string; value: number | null }[];
};
export type KpiBoard = { department_id: number | null; tiles: KpiTile[]; counts: Record<string, number> };

// ---------- Insights (docs/plan/05 §"Insights") ----------

export type OverviewPhase = {
  id: string;
  phase: string;
  run: string;
  programme: "major" | "mini";
  batch: string;
  department: string;
  state: "open" | "closed" | "published";
  teams: number;
  marks_started: number;
  sheet_submitted: number;
  marks: number;
  panels: number;
  judges: number;
  present: number;
  absent: number;
  published_at: string | null;
};
export type Overview = {
  department_id: number | null;
  generated_at: string;
  people: {
    students: number;
    faculty: number;
    external: number;
    roles: { role: RoleName; people: number }[];
    by_department: { label: string; students: number; faculty: number }[];
  };
  structure: { departments: number; batches: number; sections: number; runs: number };
  programmes: { programme: "major" | "mini"; label: string; forming: number; active: number; completed: number; withdrawn: number }[];
  assessment: OverviewPhase[];
  registration: { pending_accounts: number; team_requests_waiting: number; team_requests_forming: number; open_windows: number };
  coming_up: { id: string; title: string; kind: string; starts_at: string; department: string }[];
  projects: { from_bank: number; own_title: number; untitled: number };
  bank: { status: string; count: number }[];
};
export type TeamStatusRow = { label: string; forming: number; active: number; completed: number; withdrawn: number };
export type Insights = {
  department_id: number | null;
  generated_at: string;
  headline: {
    students: number;
    in_team: number;
    live_teams: number;
    without_supervisor: number;
    /** Which teams (the first ten); Mini teams guided by their committee are not counted. */
    without_supervisor_codes?: string[];
    mentors: number;
    upcoming_events: number;
  };
  teams_by_status: TeamStatusRow[];
  placement: { label: string; students: number; in_team: number }[];
  bank: { status: string; count: number }[];
  proposals: { status: string; count: number }[];
  mentor_load: { teams: string; mentors: number }[];
  events: { month: string; events: number; present: number; absent: number; leave?: number }[];
  activity: { date: string; count: number }[] | null;
  kpis: { department: string; name: string; kpis: Record<string, { numerator: number; denominator: number }> }[] | null;
  kpi_labels: Record<string, string>;
  kpi_targets: Record<string, { target: number; direction: "at_least" | "at_most" }>;
};

// ---------- Events and the schedule (docs/plan/06) ----------

export type EventKind = "presentation" | "review" | "submission" | "workshop" | "orientation" | "meeting" | "other";
export type EventStatus = "draft" | "published" | "cancelled";
export type EventSlot = { phase_id: string; phase: string; team_id: string; team: string; panel: string; room: string | null; starts_at: string | null };
export type EventItem = {
  id: string;
  department_id: number | null;
  department: string | null;
  programme: "major" | "mini" | null;
  batch_id: string | null;
  batch: string | null;
  phase_id: string | null;
  phase: string | null;
  kind: EventKind;
  title: string;
  description: string;
  starts_at: string;
  ends_at: string | null;
  room_id: string | null;
  room: string | null;
  venue: string;
  link: string | null;
  notify_staff: boolean;
  status: EventStatus;
  version: number;
  published_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string | null;
  max_marks: string | null;
  marks_released_at: string | null;
  can_manage: boolean;
};
export type EventCriterion = { id: string; title: string; max_marks: string };
export type EventAssessor = { id: string; name: string; department: string | null };
/** A student's released event result: remarks only, never a mark (11 Dec 2026). */
export type MyEventResult = {
  state: "complete" | "absent" | "leave" | "not_marked";
  remarks: { by: string; text: string }[];
  released_at: string;
};
export type EventDetail = EventItem & {
  my_slots: EventSlot[];
  criteria: EventCriterion[];
  assessors: EventAssessor[];
  is_assessor: boolean;
  my_attendance?: "present" | "absent" | "leave" | null;
  my_result?: MyEventResult | null;
  audience?: { students: number; staff: number };
  clashes?: string[];
};
export type RosterRow = {
  id: string;
  name: string;
  roll_no: string | null;
  department: string | null;
  section: string | null;
  team: string | null;
  attendance: "present" | "absent" | "leave" | null;
  attendance_by: string | null;
  attendance_at: string | null;
  my_marks?: Record<string, string>;
  my_remark?: string;
  state?: "complete" | "absent" | "leave" | "not_marked";
  total?: string | null;
  scores?: Record<string, string | null>;
};
export type EventRoster = {
  event_id: string;
  can_take_attendance: boolean;
  can_mark: boolean;
  sees_all_marks: boolean;
  criteria: EventCriterion[];
  assessors: EventAssessor[];
  attendance: { present: number; absent: number; leave?: number; unmarked: number };
  marked: number;
  students: RosterRow[];
};
export type EventOverviewRow = {
  id: string;
  title: string;
  kind: EventKind;
  department: string | null;
  starts_at: string;
  status: EventStatus;
  students: number;
  present: number;
  absent: number;
  leave?: number;
  assessors: number;
  max_marks: string | null;
  marked: number | null;
  released: boolean;
};
export type MyEventMarks = MyEventResult & { event_id: string; title: string; kind: EventKind; starts_at: string };
export type EventInput = {
  kind: EventKind;
  title: string;
  description: string;
  department_id: number | null;
  programme: "major" | "mini" | null;
  batch_id: string | null;
  phase_id: string | null;
  starts_at: string;
  ends_at: string | null;
  room_id: string | null;
  venue: string;
  link: string | null;
  notify_staff: boolean;
  max_marks?: number | null;
  criteria?: { title: string; max_marks: number }[] | null;
};
export type EventOptions = {
  university: boolean;
  departments: { id: number; code: string; name: string }[];
  batches: { id: string; name: string; department_id: number }[];
  phases: { id: string; name: string; run: string; programme: "major" | "mini"; department_id: number; state: string }[];
  rooms: { id: string; label: string }[];
};
export type AgendaItem = {
  kind: "event" | "slot" | "deadline";
  id: string;
  title: string;
  label: string;
  when: string | null;
  ends_at: string | null;
  where: string | null;
  detail: string | null;
  cancelled: boolean;
  link: string;
};

// ---------- Registration and messages (docs/plan/07) ----------

export type OpenBatch = { batch_id: string; batch: string; department_id: number; department: string; closes_at: string; sections: { id: string; name: string }[] };
export type Registration = {
  id: string;
  email: string;
  google_name: string;
  name: string;
  roll_no: string;
  phone: string | null;
  department_id: number;
  department: string | null;
  batch_id: string;
  batch: string | null;
  section_id: string | null;
  section: string | null;
  status: "pending" | "approved" | "rejected";
  submitted_at: string;
  decided_at: string | null;
  decision_reason: string | null;
};
export type RegistrationStatus = { email: string; google_name: string; registration: Registration | null; open: OpenBatch[] };
export type RegistrationStart = RegistrationStatus & { token: string; expires_at: string };
export type RegistrationInput = { name: string; roll_no: string; phone: string | null; department_id: number; batch_id: string; section_id: string | null };
export type RegistrationWindow = { opens_at: string; closes_at: string; note: string; state: "upcoming" | "open" | "closed" };
export type RunWindows = {
  run_id: string;
  run: string;
  programme: "major" | "mini";
  batch_id: string;
  batch: string;
  department_id: number;
  department: string;
  team_min: number;
  team_max: number;
  account: RegistrationWindow | null;
  team: RegistrationWindow | null;
  can_edit: boolean;
};
export type TrackingRow = {
  id: string;
  name: string;
  roll_no: string | null;
  section: string | null;
  state: "team" | "request" | "none";
  team: string | null;
  request: string | null;
  consented: boolean;
};
export type RegistrationTracking = {
  run: { id: string; name: string; programme: "major" | "mini"; batch: string; department: string };
  windows: { account: RegistrationWindow | null; team: RegistrationWindow | null };
  counts: { students: number; signed_in: number; in_team: number; in_request: number; no_team: number; pending_accounts: number; requests_waiting: number };
  students: TrackingRow[];
};
export type TeamRequestMember = { id: string; name: string; roll_no: string | null; department: string | null; status: "invited" | "accepted" | "declined"; is_leader: boolean };
export type TeamRequest = {
  id: string;
  run_id: string;
  run: string;
  programme: "major" | "mini";
  batch: string;
  department: string;
  team_min: number;
  team_max: number;
  team_preferred: number | null;
  title: string;
  size_exception_reason: string | null;
  status: "open" | "submitted" | "approved" | "rejected" | "withdrawn";
  leader_id: string;
  members: TeamRequestMember[];
  submitted_at: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  team_id: string | null;
  team_code: string | null;
  closes_at: string | null;
  i_lead: boolean;
  my_status: "invited" | "accepted" | "declined" | null;
  created_at: string;
};
export type MyTeamRequests = {
  requests: TeamRequest[];
  runs: {
    run_id: string;
    run: string;
    programme: "major" | "mini";
    team_min: number;
    team_max: number;
    team_preferred: number | null;
    open: boolean;
    closes_at: string | null;
    team_code: string | null;
  }[];
};
/** A message being written: shown as its email (`/messages/email-preview`) or sent to the writer (`/messages/test`). */
export type MessageDraft = { audience?: MessageAudience | null; title: string; body: string; link: string | null };

export type MessageEmailPreview = {
  subject: string;
  html: string;
  text: string;
  /** Replies to the message reach this address: the sender's. */
  reply_to: string;
  /** Whose name the greeting uses: the first recipient, or none before anyone is chosen. */
  greeting_name: string | null;
  recipients: number;
};

export type MessageAudience =
  | { kind: "department"; department_id: number }
  | { kind: "batch"; batch_id: string }
  | { kind: "section"; section_id: string }
  | { kind: "run_all" | "run_no_team"; run_id: string }
  | { kind: "teams"; team_ids: string[] };
export type SentMessage = { id: string; kind: "message" | "absence" | "marking"; to: string; title: string; body: string; link: string | null; recipients: number; sent_by: string; sent_at: string };

/**
 * The one way the web app calls the API. Deployed, the API is on the same hostname under /api (no CORS); in
 * development NEXT_PUBLIC_API_URL points at the API container (http://localhost:8000).
 */

import { clearSession, getSession } from "../auth/session";
import type {
  AgendaItem,
  EventDetail,
  EventInput,
  EventItem,
  EventOptions,
  EventOverviewRow,
  EventRoster,
  MyEventMarks,
  Insights,
  Overview,
  MessageAudience,
  MessageDraft,
  MessageEmailPreview,
  MyTeamRequests,
  Registration,
  RegistrationInput,
  RegistrationStart,
  RegistrationStatus,
  RegistrationTracking,
  RunWindows,
  SentMessage,
  TeamRequest,
  KpiBoard,
  AllMarks,
  ResultsTable,
  GuideTeam,
  MyAttendance,
  TeamAbsence,
  JudgePanel,
  MarkingProgress,
  PhaseAbsences,
  AbsenceEmailResult,
  PendingMarks,
  MarkingReminderResult,
  MarkingSheet,
  MyResults,
  PhasePlan,
  StudentResult,
  TeamMarks,
  PhaseItem,
  ProgressInput,
  ProgressSheet,
  ProposalQueueItem,
  ProposalView,
  RejectionBanner,
  SlotItem,
  TeamNotes,
  TeamSubmissions,
  Timeline,
  Preferences,
  Suggestion,
  ChangeKind,
  ChangeRequest,
  TeamChanges,
  NotificationPage,
  SectionGrid,
  EligibleStudent,
  NewStudent,
  InterdisciplinaryType,
  TeamDetail,
  TeamFilters,
  TeamPage,
  PolicyValue,
  Batch,
  Committee,
  PenaltyRule,
  ProgrammeRun,
  RunInput,
  BankEntryDetail,
  BankFilters,
  BankInput,
  BankPage,
  FacultyChoice,
  SimilarTitle,
  Department,
  DepartmentSetting,
  Flag,
  Freeze,
  Term,
  DevPerson,
  ImportBatch,
  ImportKind,
  LogPage,
  Me,
  PeoplePage,
  PersonDetail,
  Role,
  RoleAssignInput,
  Section,
  SessionResponse,
} from "./types";

const BASE = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");

/** A refusal or failure, with the server's sentence (`detail`) and, for some, a code the UI turns into a screen. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly code: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Something went wrong. Please check your connection and try again.";
}

type SessionEndedHandler = (error: ApiError) => void;
let onSessionEnded: SessionEndedHandler | null = null;

/** The auth provider listens here: any 401 means the session has ended. */
export function setSessionEndedHandler(handler: SessionEndedHandler | null) {
  onSessionEnded = handler;
}

async function send(method: string, path: string, body: BodyInit | undefined, json: boolean, auth: boolean, token?: string) {
  const headers: Record<string, string> = { Accept: "application/json" };
  // FormData sets its own multipart Content-Type (with the boundary).
  if (json) headers["Content-Type"] = "application/json";
  const session = auth ? getSession() : null;
  if (session) headers.Authorization = `Bearer ${session.token}`;
  // A registration token (docs/plan/07) stands in for a session for a student without an account.
  if (token) headers.Authorization = `Bearer ${token}`;
  try {
    return { response: await fetch(`${BASE}/api${path}`, { method, headers, body }), session };
  } catch {
    throw new ApiError(0, "Couldn't reach the server. Please check your connection and try again.");
  }
}

async function request<T>(method: string, path: string, body?: unknown, { auth = true, token }: { auth?: boolean; token?: string } = {}): Promise<T> {
  const isForm = body instanceof FormData;
  const payload = body === undefined ? undefined : isForm ? body : JSON.stringify(body);
  const { response, session } = await send(method, path, payload, body !== undefined && !isForm, auth && !token, token);
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const { detail, code } = (data ?? {}) as { detail?: unknown; code?: unknown };
    const error = new ApiError(
      response.status,
      typeof detail === "string" ? detail : "Something went wrong. Please try again.",
      typeof code === "string" ? code : null,
    );
    if (response.status === 401 && auth && session) {
      clearSession();
      onSessionEnded?.(error);
    }
    throw error;
  }
  return data as T;
}

/** A file the API generates (Excel templates): fetched with the session, then handed to the browser to save. */
async function download(path: string, fallbackName: string) {
  const { response } = await send("GET", path, undefined, false, true);
  if (!response.ok) {
    const { detail } = ((await response.json().catch(() => null)) ?? {}) as { detail?: unknown };
    throw new ApiError(response.status, typeof detail === "string" ? detail : "The download failed. Please try again.");
  }
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const api = {
  googleSignIn: (credential: string) => request<SessionResponse>("POST", "/auth/google", { credential }, { auth: false }),
  devPeople: () => request<DevPerson[]>("GET", "/dev/people", undefined, { auth: false }),
  devSignIn: (email: string) => request<SessionResponse>("POST", "/dev/sign-in", { email }, { auth: false }),
  refresh: () => request<SessionResponse>("POST", "/auth/refresh"),
  logout: () => request<void>("POST", "/auth/logout"),
  me: () => request<Me>("GET", "/me"),
  waiting: () => request<{ key: string; count: number; title: string; link: string }[]>("GET", "/me/waiting"),
  acceptConsent: (version: string) => request<void>("POST", "/me/consent", { version }),
  person: (id: string) => request<PersonDetail>("GET", `/people/${encodeURIComponent(id)}`),
  importKinds: () => request<ImportKind[]>("GET", "/imports/kinds"),
  imports: () => request<ImportBatch[]>("GET", "/imports"),
  importTemplate: (kind: string) => download(`/imports/${encodeURIComponent(kind)}/template`, `${kind}-template.xlsx`),
  importPreview: (kind: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ImportBatch>("POST", `/imports/${encodeURIComponent(kind)}/preview`, form);
  },
  importCommit: (id: string) => request<ImportBatch>("POST", `/imports/${encodeURIComponent(id)}/commit`),
  importUndo: (id: string) => request<ImportBatch>("POST", `/imports/${encodeURIComponent(id)}/undo`),
  departments: () => request<Department[]>("GET", "/departments"),
  sections: (department?: number) => request<Section[]>("GET", `/sections${query({ department })}`),
  people: (filters: { q?: string; kind?: string; department?: number; limit?: number; offset?: number }) =>
    request<PeoplePage>("GET", `/people${query(filters)}`),
  assignRole: (input: RoleAssignInput) => request<Role>("POST", "/roles", input),
  revokeRole: (id: string, reason: string) => request<Role>("POST", `/roles/${encodeURIComponent(id)}/revoke`, { reason }),
  settingsDepartments: () => request<DepartmentSetting[]>("GET", "/settings/departments"),
  createDepartment: (code: string, name: string) => request<Department>("POST", "/settings/departments", { code, name }),
  changeDepartment: (id: number, change: { name?: string; active?: boolean; reason: string }) =>
    request<Department>("PATCH", `/settings/departments/${id}`, change),
  terms: () => request<Term[]>("GET", "/settings/terms"),
  createTerm: (name: string, starts_on: string, ends_on: string) => request<Term>("POST", "/settings/terms", { name, starts_on, ends_on }),
  makeTermCurrent: (id: string, reason: string) => request<Term>("POST", `/settings/terms/${encodeURIComponent(id)}/current`, { reason }),
  flags: () => request<Flag[]>("GET", "/settings/flags"),
  setFlag: (key: string, enabled: boolean, note: string) => request<void>("PUT", `/settings/flags/${encodeURIComponent(key)}`, { enabled, note }),
  policyValues: () => request<PolicyValue[]>("GET", "/settings/values"),
  setPolicyValue: (key: string, value: number | string | null, reason: string) =>
    request<void>("PUT", `/settings/values/${encodeURIComponent(key)}`, { value, reason }),
  freeze: () => request<Freeze>("GET", "/settings/freeze"),
  setFreeze: (on: boolean, reason: string) => request<Freeze>("PUT", "/settings/freeze", { on, reason }),
  log: (filters: { action?: string; entity_type?: string; entity_id?: string; person?: string; department?: number; since?: string; limit?: number; offset?: number }) =>
    request<LogPage>("GET", `/log${query(filters)}`),
  bank: (filters: BankFilters) => request<BankPage>("GET", `/bank${query(filters)}`),
  bankEntry: (id: string) => request<BankEntryDetail>("GET", `/bank/${encodeURIComponent(id)}`),
  createBankEntry: (input: BankInput) => request<BankEntryDetail>("POST", "/bank", input),
  editBankEntry: (id: string, input: BankInput) => request<BankEntryDetail>("PATCH", `/bank/${encodeURIComponent(id)}`, input),
  submitBankEntry: (id: string, similarity_reason?: string) =>
    request<BankEntryDetail>("POST", `/bank/${encodeURIComponent(id)}/submit`, similarity_reason ? { similarity_reason } : {}),
  reviewBankEntry: (id: string, decision: "approve" | "return" | "reject", remark?: string) =>
    request<BankEntryDetail>("POST", `/bank/${encodeURIComponent(id)}/review`, { decision, remark: remark || null }),
  retireBankEntry: (id: string, reason: string) => request<BankEntryDetail>("POST", `/bank/${encodeURIComponent(id)}/retire`, { reason }),
  similarTitles: (title: string, exclude?: string) => request<SimilarTitle[]>("GET", `/bank/similar${query({ title, exclude })}`),
  facultyChoices: (q: string) => request<FacultyChoice[]>("GET", `/bank/faculty${query({ q })}`),
  batches: (department?: number) => request<Batch[]>("GET", `/batches${query({ department })}`),
  programmeRuns: (department?: number) => request<ProgrammeRun[]>("GET", `/programme-runs${query({ department })}`),
  createRun: (input: RunInput) => request<ProgrammeRun>("POST", "/programme-runs", input),
  changeRun: (id: string, input: RunInput) => request<ProgrammeRun>("PATCH", `/programme-runs/${encodeURIComponent(id)}`, input),
  penaltyRules: () => request<PenaltyRule[]>("GET", "/penalty-rules"),
  changePenaltyRule: (id: string, percent: string, reason: string) =>
    request<PenaltyRule>("PATCH", `/penalty-rules/${encodeURIComponent(id)}`, { percent, reason }),
  committees: (filters: { department?: number; programme?: string } = {}) => request<Committee[]>("GET", `/committees${query(filters)}`),
  committee: (id: string) => request<Committee>("GET", `/committees/${encodeURIComponent(id)}`),
  createCommittee: (input: { department_id: number; programme: string; kind: string; domain: string | null; name: string }) =>
    request<Committee>("POST", "/committees", input),
  changeCommittee: (id: string, input: { name?: string; domain?: string | null; reason: string }) =>
    request<Committee>("PATCH", `/committees/${encodeURIComponent(id)}`, input),
  teams: (filters: TeamFilters = {}) => request<TeamPage>("GET", `/teams${query(filters)}`),
  team: (id: string) => request<TeamDetail>("GET", `/teams/${encodeURIComponent(id)}`),
  editStudent: (person: string, changes: { name?: string; roll_no?: string; phone?: string; email?: string; reason: string }) =>
    request<{ id: string; name: string; roll_no: string | null; phone: string | null; email: string }>("PATCH", `/people/${encodeURIComponent(person)}`, changes),
  proposal: (team: string) => request<ProposalView>("GET", `/teams/${encodeURIComponent(team)}/proposal`),
  saveProposal: (team: string, sections: Record<string, unknown>) => request<ProposalView>("PUT", `/teams/${encodeURIComponent(team)}/proposal`, { sections }),
  submitProposal: (team: string) => request<ProposalView>("POST", `/teams/${encodeURIComponent(team)}/proposal/submit`),
  reviewProposal: (id: string, decision: string, remark: string | null) => request<ProposalView>("POST", `/proposals/${encodeURIComponent(id)}/review`, { decision, remark }),
  proposalQueue: () => request<ProposalQueueItem[]>("GET", "/proposals/queue"),
  progress: (team: string) => request<ProgressSheet>("GET", `/teams/${encodeURIComponent(team)}/progress`),
  addProgress: (team: string, input: ProgressInput) => request<ProgressSheet>("POST", `/teams/${encodeURIComponent(team)}/progress`, input),
  changeProgress: (id: string, input: Partial<ProgressInput> & { reason?: string }) => request<ProgressSheet>("PATCH", `/progress/${encodeURIComponent(id)}`, input),
  exportProgress: (team: string) => download(`/teams/${encodeURIComponent(team)}/progress.xlsx`, "progress.xlsx"),
  notes: (team: string) => request<TeamNotes>("GET", `/teams/${encodeURIComponent(team)}/notes`),
  addNote: (team: string, input: { body: string; visibility: "staff" | "team"; pinned: boolean }) => request<TeamNotes>("POST", `/teams/${encodeURIComponent(team)}/notes`, input),
  changeNote: (id: string, input: { body?: string; pinned?: boolean; delete_reason?: string }) => request<TeamNotes>("PATCH", `/notes/${encodeURIComponent(id)}`, input),
  teamSubmissions: (team: string) => request<TeamSubmissions>("GET", `/teams/${encodeURIComponent(team)}/submissions`),
  uploadSubmission: (slot: string, team: string, input: { file?: File | null; url?: string; note?: string }) => {
    const form = new FormData();
    form.append("team_id", team);
    if (input.file) form.append("file", input.file);
    if (input.url) form.append("url", input.url);
    if (input.note) form.append("note", input.note);
    return request<TeamSubmissions>("POST", `/slots/${encodeURIComponent(slot)}/submissions`, form);
  },
  reviewSubmission: (id: string, input: { decision: string; remark?: string | null; resubmit_until?: string | null }) =>
    request<TeamSubmissions>("POST", `/submissions/${encodeURIComponent(id)}/review`, input),
  downloadFile: (id: string, name: string) => download(`/files/${encodeURIComponent(id)}`, name),
  myRejections: () => request<RejectionBanner[]>("GET", "/me/rejections"),
  seenRejection: (id: string) => request<void>("POST", `/rejections/${encodeURIComponent(id)}/seen`),
  timeline: (team: string) => request<Timeline>("GET", `/teams/${encodeURIComponent(team)}/timeline`),
  phasePlan: (phase: string) => request<PhasePlan>("GET", `/phases/${encodeURIComponent(phase)}/plan`),
  applyRubric: (phase: string) => request<PhasePlan>("POST", `/phases/${encodeURIComponent(phase)}/rubric`),
  phaseState: (phase: string, action: "open" | "close" | "reopen", reason?: string) =>
    request<PhasePlan>("POST", `/phases/${encodeURIComponent(phase)}/state`, { action, reason: reason ?? null }),
  rooms: () => request<{ id: string; building: string; name: string; capacity: number | null }[]>("GET", "/rooms"),
  createRoom: (input: { building: string; name: string; capacity?: number | null }) => request<unknown>("POST", "/rooms", input),
  createPanel: (phase: string, input: { name: string; room_id?: string | null; starts_at?: string | null }) =>
    request<PhasePlan>("POST", `/phases/${encodeURIComponent(phase)}/panels`, input),
  addJudge: (panel: string, person_id: string, is_chair = false) => request<PhasePlan>("POST", `/panels/${encodeURIComponent(panel)}/judges`, { person_id, is_chair }),
  removeJudge: (panel: string, person: string, reason: string) =>
    request<PhasePlan>("POST", `/panels/${encodeURIComponent(panel)}/judges/${encodeURIComponent(person)}/remove`, { reason }),
  setSlots: (panel: string, slots: { team_id: string; starts_at?: string | null }[]) => request<PhasePlan>("PUT", `/panels/${encodeURIComponent(panel)}/slots`, { slots }),
  autoFill: (phase: string) => request<{ added: Record<string, string[]>; plan: PhasePlan }>("POST", `/phases/${encodeURIComponent(phase)}/auto-fill`),
  judgePanels: () => request<JudgePanel[]>("GET", "/judge/panels"),
  guideTeams: () => request<GuideTeam[]>("GET", "/judge/guide-teams"),
  myAttendance: () => request<MyAttendance[]>("GET", "/me/attendance"),
  teamAbsences: () => request<TeamAbsence[]>("GET", "/me/team-absences"),
  panelMarkingTime: (panel: string, closes_at: string | null, reason: string) =>
    request<PhasePlan>("PUT", `/panels/${encodeURIComponent(panel)}/marking-time`, { closes_at, reason }),
  judgeMarkingTime: (panel: string, person: string, until: string | null, reason: string) =>
    request<PhasePlan>("PUT", `/panels/${encodeURIComponent(panel)}/judges/${encodeURIComponent(person)}/marking-time`, { until, reason }),
  allMarks: (phase: string, team: string) => request<AllMarks>("GET", `/phases/${encodeURIComponent(phase)}/teams/${encodeURIComponent(team)}/all-marks`),
  correctMark: (input: { phase_id: string; team_id: string; criterion_id: string; student_id: string; assessor_id: string; value: string; reason: string }) =>
    request<{ id: string; value: string; version: number; publish_again?: boolean }>("PUT", "/marks/correction", input),
  markingGuidance: (phase: string, input: { note: string | null; ranges: { component_id: string; min: string | null; max: string | null }[] }) =>
    request<PhasePlan>("PUT", `/phases/${encodeURIComponent(phase)}/marking-guidance`, input),
  panelMarkingNote: (panel: string, note: string | null) => request<PhasePlan>("PUT", `/panels/${encodeURIComponent(panel)}/marking-note`, { note }),
  sheet: (phase: string, team: string) => request<MarkingSheet>("GET", `/phases/${encodeURIComponent(phase)}/teams/${encodeURIComponent(team)}/sheet`),
  putMark: (input: { phase_id: string; team_id: string; criterion_id: string; student_id: string; value: string | null; version?: number | null; reason?: string | null }) =>
    request<{ id: string | null; value: string | null; version: number }>("PUT", "/marks", input),
  putAttendance: (input: { phase_id: string; team_id: string; student_id: string; status: string }) => request<void>("PUT", "/attendance", input),
  putRemark: (input: { phase_id: string; team_id: string; component_id: string; student_id?: string | null; remark: string }) => request<void>("PUT", "/remarks", input),
  submitSheet: (phase: string, team: string, demo_shown: boolean | null) =>
    request<MarkingSheet>("POST", `/phases/${encodeURIComponent(phase)}/teams/${encodeURIComponent(team)}/submit`, { demo_shown }),
  teamMarks: (team: string) => request<TeamMarks>("GET", `/teams/${encodeURIComponent(team)}/marks`),
  liveResults: (phase: string, team: string) => request<StudentResult[]>("GET", `/phases/${encodeURIComponent(phase)}/teams/${encodeURIComponent(team)}/results`),
  phaseAbsences: (phase: string) => request<PhaseAbsences>("GET", `/phases/${encodeURIComponent(phase)}/absences`),
  emailAbsences: (phase: string, include_leave: boolean, note: string | null) =>
    request<AbsenceEmailResult>("POST", `/phases/${encodeURIComponent(phase)}/absences/email`, { include_leave, note }),
  pendingMarks: (phase: string) => request<PendingMarks>("GET", `/phases/${encodeURIComponent(phase)}/pending-marks`),
  emailPendingMarks: (phase: string, people: string[] | null, note: string | null) =>
    request<MarkingReminderResult>("POST", `/phases/${encodeURIComponent(phase)}/pending-marks/email`, { people, note }),
  markingProgress: (phase: string) => request<MarkingProgress>("GET", `/phases/${encodeURIComponent(phase)}/progress`),
  publish: (phase: string, confirm: string, reason?: string) =>
    request<{ students: number; awaiting_marks: number }>("POST", `/phases/${encodeURIComponent(phase)}/publish`, { confirm, reason: reason ?? null }),
  teamOutcomes: (team: string) =>
    request<{
      outcomes: { id: string; rule: string; judged: boolean; title: string; venue_or_number: string | null; url: string | null; state: string; marks: string | null; remark: string | null; claimed_by: string | null; verified_by: string | null; verified_at: string | null }[];
      counted: string;
      can_claim: boolean;
      can_verify: boolean;
      rules: { id: string; label: string; judged: boolean; marks: string | null; max_marks: string | null; evidence: string }[];
    }>("GET", `/teams/${encodeURIComponent(team)}/outcomes`),
  claimOutcome: (team: string, input: { rule_id: string; title: string; venue_or_number: string | null; url: string | null }) =>
    request<Awaited<ReturnType<typeof api.teamOutcomes>>>("POST", `/teams/${encodeURIComponent(team)}/outcomes`, input),
  verifyOutcome: (id: string, input: { decision: "verify" | "return"; marks: string | null; remark: string | null }) =>
    request<Awaited<ReturnType<typeof api.teamOutcomes>>>("POST", `/outcomes/${encodeURIComponent(id)}/verify`, input),
  giveFeedback: (input: { phase_id?: string | null; role: string; rating: number; worked: string; improve: string }) => request<{ id: string }>("POST", "/feedback", input),
  feedback: (filters: { role?: string; department?: number } = {}) =>
    request<{ count: number; average: number | null; items: { id: string; name: string; department: string | null; phase: string | null; role: string; rating: number; worked: string; improve: string; created_at: string }[] }>(
      "GET",
      `/feedback${query(filters)}`,
    ),
  exportFeedback: () => download("/feedback/export.xlsx", "feedback.xlsx"),

  // Events and the schedule (docs/plan/06)
  events: (filters: { when?: "upcoming" | "past"; department?: number } = {}) => request<EventItem[]>("GET", `/events${query(filters)}`),
  event: (id: string) => request<EventDetail>("GET", `/events/${encodeURIComponent(id)}`),
  eventOptions: () => request<EventOptions>("GET", "/events/options"),
  createEvent: (input: EventInput) => request<EventDetail>("POST", "/events", input),
  changeEvent: (id: string, input: Partial<EventInput> & { reason?: string }) => request<EventDetail>("PATCH", `/events/${encodeURIComponent(id)}`, input),
  publishEvent: (id: string) => request<EventDetail>("POST", `/events/${encodeURIComponent(id)}/publish`),
  cancelEvent: (id: string, reason: string) => request<EventDetail>("POST", `/events/${encodeURIComponent(id)}/cancel`, { reason }),
  agenda: () => request<AgendaItem[]>("GET", "/me/agenda"),
  eventsOverview: () => request<EventOverviewRow[]>("GET", "/events/overview"),
  eventRubric: (id: string, input: { max_marks: number | null; criteria?: { title: string; max_marks: number }[] | null }) =>
    request<EventDetail>("PUT", `/events/${encodeURIComponent(id)}/rubric`, input),
  addAssessor: (id: string, person_id: string) => request<EventDetail>("POST", `/events/${encodeURIComponent(id)}/assessors`, { person_id }),
  removeAssessor: (id: string, person: string, reason: string) =>
    request<EventDetail>("POST", `/events/${encodeURIComponent(id)}/assessors/${encodeURIComponent(person)}/remove`, { reason }),
  eventRoster: (id: string) => request<EventRoster>("GET", `/events/${encodeURIComponent(id)}/roster`),
  setAttendance: (id: string, entries: { person_id: string; status: "present" | "absent" | "leave" }[], reason?: string) =>
    request<EventRoster>("POST", `/events/${encodeURIComponent(id)}/attendance`, { entries, ...(reason ? { reason } : {}) }),
  saveEventMarks: (id: string, student: string, input: { values: Record<string, number>; remark?: string; reason?: string }) =>
    request<{ changed: number }>("PUT", `/events/${encodeURIComponent(id)}/marks/${encodeURIComponent(student)}`, input),
  releaseEventMarks: (id: string) => request<EventDetail>("POST", `/events/${encodeURIComponent(id)}/release`),
  myEventMarks: () => request<MyEventMarks[]>("GET", "/me/event-marks"),
  kpis: (department?: number) => request<KpiBoard>("GET", `/kpis${query({ department })}`),
  insights: (department?: number) => request<Insights>("GET", `/insights${query({ department })}`),
  insightsOverview: (department?: number) => request<Overview>("GET", `/insights/overview${query({ department })}`),
  // Registration (docs/plan/07)
  registrationStart: (credential: string) => request<RegistrationStart>("POST", "/registration/start", { credential }, { auth: false }),
  devRegistrationStart: (email: string, name: string) => request<RegistrationStart>("POST", "/dev/registration-start", { email, name }, { auth: false }),
  myRegistration: (token: string) => request<RegistrationStatus>("GET", "/registration/me", undefined, { token }),
  submitRegistration: (token: string, body: RegistrationInput) => request<RegistrationStatus>("PUT", "/registration/me", body, { token }),
  registrations: (status = "pending", department?: number) => request<Registration[]>("GET", `/registrations${query({ status, department })}`),
  decideRegistrations: (ids: string[], decision: "approve" | "reject", reason?: string) =>
    request<{ decided: number }>("POST", "/registrations/decide", { ids, decision, reason: reason || null }),
  registrationWindows: (department?: number) => request<RunWindows[]>("GET", `/registration/windows${query({ department })}`),
  setRegistrationWindow: (runId: string, kind: "account" | "team", body: { opens_at: string; closes_at: string; note: string }) =>
    request<{ ok: boolean }>("PUT", `/registration/windows/${runId}/${kind}`, body),
  closeRegistrationWindow: (runId: string, kind: "account" | "team") => request<{ ok: boolean }>("POST", `/registration/windows/${runId}/${kind}/close`),
  registrationTracking: (runId: string) => request<RegistrationTracking>("GET", `/registration/tracking/${runId}`),
  registrationTrackingXlsx: (runId: string) => download(`/registration/tracking/${runId}/students.xlsx`, "registration.xlsx"),
  myTeamRequests: () => request<MyTeamRequests>("GET", "/team-requests/mine"),
  createTeamRequest: (body: { run_id: string; members: string[]; title: string; size_exception_reason: string | null }) =>
    request<TeamRequest>("POST", "/team-requests", body),
  changeTeamRequest: (id: string, body: { members: string[]; title: string; size_exception_reason: string | null }) =>
    request<TeamRequest>("PUT", `/team-requests/${id}`, body),
  respondTeamRequest: (id: string, accept: boolean) => request<TeamRequest>("POST", `/team-requests/${id}/respond`, { accept }),
  submitTeamRequest: (id: string) => request<TeamRequest>("POST", `/team-requests/${id}/submit`),
  withdrawTeamRequest: (id: string) => request<TeamRequest>("POST", `/team-requests/${id}/withdraw`),
  teamRequests: (status = "submitted", run?: string) => request<TeamRequest[]>("GET", `/team-requests${query({ status, run })}`),
  approveTeamRequest: (id: string, committeeId?: string) => request<TeamRequest>("POST", `/team-requests/${id}/approve`, { committee_id: committeeId ?? null }),
  rejectTeamRequest: (id: string, reason: string) => request<TeamRequest>("POST", `/team-requests/${id}/reject`, { reason }),
  previewMessage: (audience: MessageAudience) => request<{ recipients: number; label: string }>("POST", "/messages/preview", audience),
  sendMessage: (body: { audience: MessageAudience; title: string; body: string; link: string | null }) =>
    request<{ id: string; recipients: number; to: string }>("POST", "/messages", body),
  messages: () => request<SentMessage[]>("GET", "/messages"),
  previewMessageEmail: (body: MessageDraft) => request<MessageEmailPreview>("POST", "/messages/email-preview", body),
  sendTestMessage: (body: MessageDraft) => request<{ to: string }>("POST", "/messages/test", body),
  phaseResultsXlsx: (phaseId: string, judges = false) => download(`/phases/${phaseId}/results.xlsx${judges ? "?judges=true" : ""}`, "results.xlsx"),
  phaseAttendanceXlsx: (phaseId: string) => download(`/phases/${phaseId}/attendance.xlsx`, "attendance.xlsx"),
  phaseResultsTable: (phaseId: string, judges = false) =>
    request<ResultsTable>("GET", `/phases/${encodeURIComponent(phaseId)}/results-table${judges ? "?judges=true" : ""}`),
  kpiTeams: (key: string, department?: number) =>
    request<{ team_id: string; code: string; title: string; department: string }[]>("GET", `/kpis/${encodeURIComponent(key)}/teams${query({ department })}`),
  myResults: () => request<MyResults>("GET", "/me/results"),
  rejectPhase: (phase: string, team: string, reason: string) =>
    request<void>("POST", `/phases/${encodeURIComponent(phase)}/teams/${encodeURIComponent(team)}/reject`, { reason }),
  phases: (run: string) => request<PhaseItem[]>("GET", `/programme-runs/${encodeURIComponent(run)}/phases`),
  createPhase: (run: string, code: string, name?: string) => request<PhaseItem>("POST", `/programme-runs/${encodeURIComponent(run)}/phases`, { code, name: name || null }),
  slots: (phase: string) => request<SlotItem[]>("GET", `/phases/${encodeURIComponent(phase)}/slots`),
  createSlot: (phase: string, input: Omit<SlotItem, "id" | "phase_id">) => request<SlotItem>("POST", `/phases/${encodeURIComponent(phase)}/slots`, input),
  changeSlot: (phase: string, slot: string, input: Omit<SlotItem, "id" | "phase_id"> & { reason: string }) =>
    request<SlotItem>("PATCH", `/phases/${encodeURIComponent(phase)}/slots/${encodeURIComponent(slot)}`, input),
  preferences: (team: string) => request<Preferences>("GET", `/teams/${encodeURIComponent(team)}/preferences`),
  setPreferences: (team: string, entries: string[]) => request<Preferences>("PUT", `/teams/${encodeURIComponent(team)}/preferences`, { entries }),
  suggestions: (run: string) => request<Suggestion[]>("GET", `/teams/suggestions${query({ run })}`),
  teamChanges: (team: string) => request<TeamChanges>("GET", `/teams/${encodeURIComponent(team)}/changes`),
  raiseChange: (team: string, kind: ChangeKind, payload: Record<string, unknown>, reason: string) =>
    request<ChangeRequest>("POST", `/teams/${encodeURIComponent(team)}/change-requests`, { kind, payload, reason }),
  decideChange: (id: string, input: { decision: string; remark?: string | null; exempt?: boolean; exemption_reason?: string | null }) =>
    request<ChangeRequest>("POST", `/change-requests/${encodeURIComponent(id)}/decide`, input),
  withdrawChange: (id: string) => request<ChangeRequest>("POST", `/change-requests/${encodeURIComponent(id)}/withdraw`),
  applyChange: (id: string) => request<ChangeRequest>("POST", `/change-requests/${encodeURIComponent(id)}/apply`),
  waitingChanges: () => request<ChangeRequest[]>("GET", "/change-requests/waiting"),
  waivePenalty: (id: string, reason: string) => request<unknown>("POST", `/penalties/${encodeURIComponent(id)}/waive`, { reason }),
  notifications: (filters: { unread_only?: boolean; limit?: number; offset?: number } = {}) =>
    request<NotificationPage>("GET", `/notifications${query(filters)}`),
  unreadNotifications: () => request<{ unread: number }>("GET", "/notifications/unread"),
  readNotification: (id: string) => request<{ unread: number }>("POST", `/notifications/${encodeURIComponent(id)}/read`),
  readAllNotifications: () => request<{ unread: number }>("POST", "/notifications/read-all"),
  sectionGrid: (section: string) => request<SectionGrid>("GET", `/teams/sections/${encodeURIComponent(section)}`),
  eligibleStudents: (run: string, q: string, includeTeamed = false) =>
    request<EligibleStudent[]>("GET", `/teams/eligible${query({ run, q, ...(includeTeamed ? { include_teamed: "true" } : {}) })}`),
  createTeam: (input: { programme_run_id: string; members: string[]; leader_id?: string | null; committee_id?: string | null; size_exception_reason?: string | null }) =>
    request<TeamDetail>("POST", "/teams", input),
  changeTeam: (id: string, input: { title?: string; committee_id?: string | null; status?: string; size_exception_reason?: string; reason: string }) =>
    request<TeamDetail>("PATCH", `/teams/${encodeURIComponent(id)}`, input),
  addMember: (id: string, person_id: string, reason: string, size_exception_reason?: string, move = false) =>
    request<TeamDetail>("POST", `/teams/${encodeURIComponent(id)}/members`, {
      person_id,
      reason,
      move,
      ...(size_exception_reason ? { size_exception_reason } : {}),
    }),
  createStudent: (input: NewStudent) => request<{ id: string; name: string; roll_no: string; section: string }>("POST", "/people/students", input),
  removeMember: (id: string, person: string, reason: string) =>
    request<TeamDetail>("POST", `/teams/${encodeURIComponent(id)}/members/${encodeURIComponent(person)}/remove`, { reason }),
  setLeader: (id: string, person: string, reason: string) =>
    request<TeamDetail>("POST", `/teams/${encodeURIComponent(id)}/members/${encodeURIComponent(person)}/leader`, { reason }),
  assignMentor: (id: string, input: { person_id: string; kind: "supervisor" | "co_supervisor"; contribution?: string | null; reason?: string }) =>
    request<TeamDetail>("POST", `/teams/${encodeURIComponent(id)}/mentors`, input),
  endMentor: (id: string, mentor: string, reason: string) =>
    request<TeamDetail>("POST", `/teams/${encodeURIComponent(id)}/mentors/${encodeURIComponent(mentor)}/end`, { reason }),
  claimInterdisciplinary: (id: string, type: InterdisciplinaryType, claim: string) =>
    request<TeamDetail>("POST", `/teams/${encodeURIComponent(id)}/interdisciplinary`, { type, claim }),
  confirmInterdisciplinary: (id: string, reason: string) =>
    request<TeamDetail>("POST", `/teams/${encodeURIComponent(id)}/interdisciplinary/confirm`, { reason }),
  allocate: (id: string, input: { bank_entry_id: string; supervisor_id?: string | null; reason?: string; justification?: string }) =>
    request<TeamDetail>("POST", `/teams/${encodeURIComponent(id)}/allocate`, input),
};

/** "?a=1&b=x" from the filters that are set; "" when none are. */
function query(values: Record<string, string | number | boolean | undefined | null>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) if (value !== undefined && value !== null && value !== "" && value !== false) params.set(key, String(value));
  const text = params.toString();
  return text ? `?${text}` : "";
}

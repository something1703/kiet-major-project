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
  name: "departments" | "sections" | "faculty" | "students" | "roles";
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

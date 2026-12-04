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

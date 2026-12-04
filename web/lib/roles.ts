import type { Role, RoleName } from "./api/types";

/** How roles read on screen (sentence case, plain words). */
export const ROLE_NAMES: Record<RoleName, string> = {
  super_admin: "Super admin",
  dean: "Dean",
  dept_admin: "Department admin",
  project_coordinator: "Project coordinator",
  class_coordinator: "Class coordinator",
  mentor: "Mentor",
  committee_member: "Committee member",
  judge: "Judge",
  external_examiner: "External examiner",
};

export function roleLabel(role: Role): string {
  const programme = role.programme ? ` (${role.programme === "major" ? "Major" : "Mini"})` : "";
  return `${ROLE_NAMES[role.role]}${programme} · ${role.scope_label}`;
}

const ACTIVE_ROLE_KEY = "kpp-active-role";

/** The role the staff area shows (ui-ux §4). Remembered in this browser; the server checks every role anyway. */
export function rememberedRole(roles: Role[]): Role | null {
  let id: string | null = null;
  try {
    id = window.localStorage.getItem(ACTIVE_ROLE_KEY);
  } catch {
    // Storage blocked: fall back to the first role.
  }
  return roles.find((role) => role.id === id) ?? roles[0] ?? null;
}

export function rememberRole(role: Role) {
  try {
    window.localStorage.setItem(ACTIVE_ROLE_KEY, role.id);
  } catch {
    // Storage blocked: the choice lasts until the page reloads.
  }
}

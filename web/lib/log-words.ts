/** Activity-log actions in plain words (ui-ux §9). Unknown actions fall back to their code, so nothing is hidden. */
const ACTIONS: Record<string, string> = {
  "auth.sign_in": "Signed in",
  "auth.sign_out": "Signed out",
  "auth.refused": "Sign-in refused",
  "me.consent": "Accepted the privacy notice",
  "roles.assign": "Gave a role",
  "roles.revoke": "Removed a role",
  "contact_viewed": "Viewed contact details",
  "denied": "Was refused an action",
  "import.preview": "Checked an import file",
  "import.commit": "Saved an import",
  "import.undo": "Undid an import",
  "import.person.create": "Added a person (import)",
  "import.person.update": "Updated a person (import)",
  "import.section.create": "Added a section (import)",
  "import.department.create": "Added a department (import)",
  "import.department.update": "Updated a department (import)",
  "import.role.create": "Gave a role (import)",
  "people.create": "Added a person",
  "dev.seed": "Filled the development database",
  "bank.create": "Added a Project Bank entry",
  "bank.edit": "Changed a Project Bank entry",
  "bank.submit": "Sent a Project Bank entry for review",
  "bank.recommend": "Recommended a student topic",
  "bank.approve": "Approved a Project Bank entry",
  "bank.return": "Returned a Project Bank entry",
  "bank.reject": "Rejected a Project Bank entry",
  "bank.retire": "Retired a Project Bank entry",
  "team.create": "Formed a team",
  "team.change": "Changed a team",
  "team.member.add": "Added a student to a team",
  "team.member.remove": "Removed a student from a team",
  "team.leader": "Changed the team leader",
  "team.mentor.assign": "Assigned a mentor",
  "team.mentor.end": "Ended a mentor's role",
  "team.allocate": "Allocated a project",
  "team.interdisciplinary.claim": "Claimed interdisciplinary",
  "team.interdisciplinary.confirm": "Confirmed interdisciplinary",
  "programme_run.create": "Added a programme run",
  "programme_run.change": "Changed a programme run",
  "penalty_rule.change": "Changed a penalty percentage",
  "committee.create": "Added a committee",
  "committee.change": "Changed a committee",
  "settings.value": "Changed a policy setting",
};

export function actionLabel(action: string): string {
  return ACTIONS[action] ?? action;
}

/** Filters for the log screen: an action prefix and its label. */
export const ACTION_FILTERS: { value: string; label: string }[] = [
  { value: "", label: "Everything" },
  { value: "roles", label: "Roles given and removed" },
  { value: "import", label: "Imports" },
  { value: "bank", label: "Project Bank" },
  { value: "team", label: "Teams" },
  { value: "auth", label: "Sign-ins and sign-outs" },
  { value: "contact_viewed", label: "Contact details viewed" },
  { value: "denied", label: "Refused actions" },
];

/** A stored value for display: ids stay as they are, nothing is reworded. */
export function showValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "blank";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

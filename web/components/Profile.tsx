"use client";

import { useMe } from "@/lib/auth/AuthProvider";
import { roleLabel } from "@/lib/roles";
import { Notice } from "./ui/Notice";

/** Read-only: details come from the department's imports, never typed by the person (Phase 1 step 4). */
export function Profile() {
  const { person } = useMe();
  const isStudent = person.kind === "student";
  const rows: [string, string | null][] = [
    ["Name", person.name],
    [isStudent ? "Roll number" : "Employee number", isStudent ? person.roll_no : person.employee_no],
    ["Department", person.department],
    ...(isStudent ? ([["Batch", person.batch], ["Section", person.section]] as [string, string | null][]) : []),
    ["Email", person.email],
    ["Phone", person.phone],
  ];
  return (
    <>
      <h1 className="text-2xl font-semibold text-navy-900">Your profile</h1>
      <dl className="mt-6 divide-y divide-line rounded-card bg-white ring-1 ring-line">
        {rows.map(([label, value]) => (
          <div key={label} className="grid gap-1 px-4 py-3 sm:grid-cols-[12rem_1fr]">
            <dt className="text-sm text-muted">{label}</dt>
            <dd className="text-base text-ink">{value || <span className="text-muted">Not given</span>}</dd>
          </div>
        ))}
        {!isStudent && (
          <div className="grid gap-1 px-4 py-3 sm:grid-cols-[12rem_1fr]">
            <dt className="text-sm text-muted">Roles</dt>
            <dd className="text-base text-ink">
              {person.roles.length === 0 ? (
                <span className="text-muted">None yet</span>
              ) : (
                <ul className="space-y-1">
                  {person.roles.map((role) => (
                    <li key={role.id}>{roleLabel(role)}</li>
                  ))}
                </ul>
              )}
            </dd>
          </div>
        )}
      </dl>
      <div className="mt-4">
        <Notice>
          Something wrong? Contact your {isStudent ? "class coordinator" : "department admin"}: these details come from the
          department&apos;s records.
        </Notice>
      </div>
    </>
  );
}

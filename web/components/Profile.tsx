"use client";

import { useMe } from "@/lib/auth/AuthProvider";
import { roleLabel } from "@/lib/roles";
import { Notice } from "./ui/Notice";
import { PageHeader, Panel } from "./ui/Page";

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
      <PageHeader eyebrow="Your account" title="Profile" description="As your department's records have it." />
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Panel title="Your details" id="details">
          <dl className="divide-y divide-line">
            {rows.map(([label, value]) => (
              <div key={label} className="grid gap-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[11rem_1fr]">
                <dt className="text-sm text-muted">{label}</dt>
                <dd className="font-medium text-ink">{value || <span className="font-normal text-muted">Not given</span>}</dd>
              </div>
            ))}
          </dl>
        </Panel>
        <div className="space-y-6">
          {!isStudent && (
            <Panel title="Your roles" id="roles">
              {person.roles.length === 0 ? (
                <p className="text-sm text-muted">None yet. Your department admin gives staff their roles.</p>
              ) : (
                <ul className="space-y-2">
                  {person.roles.map((role) => (
                    <li key={role.id} className="rounded-2xl bg-surface px-4 py-3 text-sm font-semibold text-navy-900">
                      {roleLabel(role)}
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          )}
          <Notice title="Something wrong?">
            Contact your {isStudent ? "class coordinator" : "department admin"}: these details come from the department&apos;s records and are
            corrected there.
          </Notice>
        </div>
      </div>
    </>
  );
}

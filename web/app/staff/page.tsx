"use client";

import { ClipboardList } from "lucide-react";
import { AppShell, useActiveRole } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Notice } from "@/components/ui/Notice";
import type { RoleName } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { roleLabel } from "@/lib/roles";

/** Staff home per role (Phase 1 step 8). Each role's next actions fill in as their features arrive. */
export default function StaffHomePage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <StaffHome />
      </AppShell>
    </SignedIn>
  );
}

// What each role will find here, so the first sign-in explains itself.
const COMING: Record<RoleName, string> = {
  super_admin: "Settings, people and roles, imports and the activity log for every department.",
  dean: "Your department's projects, topic approvals and project-change decisions.",
  dept_admin: "Imports, people and roles, the Project Bank and allocation for your department.",
  project_coordinator: "The Project Bank, teams, allocation and change requests for your department.",
  class_coordinator: "Who in your section is behind on proposals, reviews and submissions.",
  mentor: "Your teams' progress sheets, notes, proposals and the marks you give.",
  committee_member: "The Mini Project teams mapped to your committee.",
  judge: "Today's room and the teams you score.",
  external_examiner: "The teams you are assigned to assess.",
};

function StaffHome() {
  const { person } = useMe();
  const active = useActiveRole();
  return (
    <>
      <h1 className="text-2xl font-semibold text-navy-900">Hi {person.name.split(" ")[0]}</h1>
      <p className="mt-1 text-sm text-muted">{active ? roleLabel(active) : person.department ?? "KIET"}</p>

      {person.roles.length === 0 ? (
        <div className="mt-8">
          <Notice title="You don't have a role yet">
            Your department admin gives staff their roles (mentor, judge, coordinator). Once they have, reload this page to
            see your work here.
          </Notice>
        </div>
      ) : (
        <>
          <h2 className="mt-8 text-lg font-semibold text-navy-900">To do</h2>
          <div className="mt-3 flex items-start gap-3 rounded-card bg-white p-4 ring-1 ring-line">
            <ClipboardList aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-navy-700" />
            <div>
              <p className="text-base text-ink">Nothing waiting for you.</p>
              {active && <p className="mt-1 text-sm text-muted">{COMING[active.role]}</p>}
            </div>
          </div>
        </>
      )}
    </>
  );
}

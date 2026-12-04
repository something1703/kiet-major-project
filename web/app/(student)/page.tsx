"use client";

import { ClipboardList } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { useMe } from "@/lib/auth/AuthProvider";

/** Student home (ui-ux §5.1): "what do I need to do now?" first. Teams, deadlines and marks fill it from Phase 2 on. */
export default function StudentHomePage() {
  return (
    <SignedIn area="student">
      <AppShell>
        <StudentHome />
      </AppShell>
    </SignedIn>
  );
}

function StudentHome() {
  const { person } = useMe();
  const firstName = person.name.split(" ")[0];
  const details = [person.department, person.section && `Section ${person.section}`, person.roll_no && `Roll ${person.roll_no}`].filter(Boolean);
  return (
    <>
      <h1 className="text-2xl font-semibold text-navy-900">Hi {firstName}</h1>
      <p className="mt-1 text-sm text-muted">{details.join(" · ")}</p>

      <h2 className="mt-8 text-lg font-semibold text-navy-900">To do</h2>
      <div className="mt-3 flex items-start gap-3 rounded-card bg-white p-4 ring-1 ring-line">
        <ClipboardList aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-navy-700" />
        <div>
          <p className="text-base text-ink">Nothing to do yet.</p>
          <p className="mt-1 text-sm text-muted">
            Your project team, mentor, deadlines and marks will appear here once your department sets up this
            semester&apos;s projects.
          </p>
        </div>
      </div>
    </>
  );
}

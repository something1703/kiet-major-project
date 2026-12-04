"use client";

import { ClipboardList, Users } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { PageHeader, Panel } from "@/components/ui/Page";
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
      <PageHeader eyebrow="Your projects" title={`Hi ${firstName}`} description={details.join(" · ")} />
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Panel title="To do" id="todo">
          <div className="flex items-start gap-4">
            <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
              <ClipboardList aria-hidden="true" className="size-5" />
            </span>
            <div>
              <p className="font-semibold text-ink">Nothing to do yet</p>
              <p className="mt-1 text-sm text-muted">Deadlines, submissions and presentation slots will appear here as your department sets them.</p>
            </div>
          </div>
        </Panel>
        <Panel title="Your projects" id="projects">
          <div className="flex items-start gap-4">
            <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-navy-900 text-white">
              <Users aria-hidden="true" className="size-5" />
            </span>
            <p className="text-sm text-muted">
              Your Major and Mini Project teams, your mentor and their contacts will show here once your department allocates projects.
            </p>
          </div>
        </Panel>
      </div>
    </>
  );
}

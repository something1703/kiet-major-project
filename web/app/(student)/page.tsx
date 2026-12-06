"use client";

import { ClipboardList, Users } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { RejectionBanner } from "@/components/RejectionBanner";
import { SignedIn } from "@/components/SignedIn";
import Link from "next/link";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import { PROGRAMMES } from "@/lib/bank";
import { TEAM_STATUS } from "@/lib/teams";
import { useQuery } from "@/lib/use-query";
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
      <RejectionBanner />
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
          <YourTeams />
        </Panel>
      </div>
    </>
  );
}

/** The student's teams (Mini and Major), each linking to "My team". */
function YourTeams() {
  const teams = useQuery("my-teams", () => api.teams({ limit: 10 }));
  if (teams.error) return <Notice tone="error">{teams.error}</Notice>;
  if (!teams.data) return <Loading />;
  const live = teams.data.items.filter((team) => team.status !== "withdrawn");
  if (live.length === 0)
    return (
      <div className="flex items-start gap-4">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-navy-900 text-white">
          <Users aria-hidden="true" className="size-5" />
        </span>
        <p className="text-sm text-muted">Your Major and Mini Project teams, your mentor and their contacts will show here once your department forms your team.</p>
      </div>
    );
  return (
    <ul className="space-y-3">
      {live.map((team) => (
        <li key={team.id}>
          <Link href={`/team/?id=${team.id}`} className="group block rounded-2xl bg-surface p-4 ring-1 ring-line transition hover:ring-navy-900/30">
            <span className="flex items-center justify-between gap-3">
              <span className="text-xs font-bold uppercase tracking-wider text-brand-600">
                {PROGRAMMES[team.programme]} · {team.code}
              </span>
              <Pill tone={TEAM_STATUS[team.status].tone}>{TEAM_STATUS[team.status].label}</Pill>
            </span>
            <span className="mt-1 block font-semibold text-navy-900">{team.title || "No project yet"}</span>
            <span className="mt-1 block text-sm text-muted">
              {team.mentors.find((mentor) => mentor.kind === "supervisor")?.name ?? team.committee ?? "Mentor not assigned yet"}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

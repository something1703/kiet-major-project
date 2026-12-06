"use client";

import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/** Judge home (Phase 4 step 4): today's panels, teams in slot order, how far marking is. */
export default function JudgePage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Judge />
      </AppShell>
    </SignedIn>
  );
}

function Judge() {
  const panels = useQuery("judge-panels", api.judgePanels);
  return (
    <>
      <PageHeader eyebrow="Assessment" title="Your panels" description="Open a team to mark each student, take the presentation photo and submit." />
      {panels.error && <Notice tone="error">{panels.error}</Notice>}
      {panels.loading && !panels.data && <Loading />}
      {panels.data && panels.data.length === 0 && <EmptyState title="No panels yet">When the department puts you on a panel, its teams appear here.</EmptyState>}
      <div className="space-y-6">
        {panels.data?.map((panel) => {
          const done = panel.teams.filter((t) => t.submitted).length;
          return (
            <Panel
              key={panel.panel_id}
              title={`${panel.panel}${panel.room ? ` · ${panel.room}` : ""}`}
              id={`panel-${panel.panel_id}`}
              description={`${panel.phase} · ${done} of ${panel.teams.length} teams submitted`}
              actions={<Pill tone={panel.state === "open" ? "green" : "slate"}>{panel.state === "open" ? "Marking open" : "Closed"}</Pill>}
            >
              <ol className="space-y-2">
                {panel.teams.map((team, index) => (
                  <li key={team.team_id}>
                    <Link
                      href={`/staff/score/?phase=${panel.phase_id}&team=${team.team_id}`}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-surface p-4 ring-1 ring-line hover:ring-navy-900/30"
                    >
                      <span>
                        <span className="mr-2 font-display font-bold text-brand-600">{index + 1}</span>
                        <span className="font-semibold text-navy-900">{team.code}</span>
                        <span className="ml-2 text-sm text-muted">{team.title}</span>
                        {team.starts_at && <span className="block text-xs text-muted">{formatDateTime(team.starts_at)}</span>}
                      </span>
                      {team.conflict ? <Pill tone="orange">You mentor this team</Pill> : team.submitted ? <Pill tone="green">Submitted</Pill> : <Pill>To mark</Pill>}
                    </Link>
                  </li>
                ))}
              </ol>
            </Panel>
          );
        })}
      </div>
    </>
  );
}

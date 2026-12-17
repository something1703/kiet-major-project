"use client";

import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { MarkingInstructions } from "@/components/MarkingInstructions";
import { SignedIn } from "@/components/SignedIn";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import { formatDateTime, groupName, groupNumber, groupRange } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/** Judge home (Phase 4 step 4): today's panels, teams in slot order, how far marking is; and a guide's own teams to mark. */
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
  const guide = useQuery("guide-teams", api.guideTeams);
  const guiding = guide.data ?? [];
  return (
    <>
      <PageHeader
        eyebrow="Assessment"
        title="Your marking"
        description="Open a team to mark each student and submit. As a guide you give your own part for your teams; as a judge you give the panel's part. They are kept apart."
      />
      {panels.data && guide.data && (guiding.length > 0 || panels.data.length > 0) && (
        <section aria-label="Your jobs in this review" className="mb-6 grid gap-3 sm:grid-cols-2">
          {guiding.length > 0 && (
            <a href="#guide" className="rounded-3xl bg-white p-4 ring-1 ring-line transition hover:ring-navy-900/30">
              <Pill tone="sky">As guide</Pill>
              <p className="mt-2 font-display text-2xl font-bold tabular text-navy-900">
                {guiding.filter((t) => t.submitted || t.given_for_you?.length).length} of {guiding.length}
              </p>
              <p className="text-sm text-muted">of your own teams done: your guide&apos;s part, and every mark of an absent student</p>
            </a>
          )}
          {panels.data.map((panel) => (
            <a key={panel.panel_id} href={`#panel-${panel.panel_id}`} className="rounded-3xl bg-white p-4 ring-1 ring-line transition hover:ring-navy-900/30">
              <Pill tone="navy">{`As judge · ${panel.panel}`}</Pill>
              <p className="mt-2 font-display text-2xl font-bold tabular text-navy-900">
                {panel.teams.filter((t) => t.submitted).length} of {panel.teams.length}
              </p>
              <p className="text-sm text-muted">panel teams submitted: the judges&apos; part of the students who presented</p>
            </a>
          ))}
        </section>
      )}
      {panels.error && <Notice tone="error">{panels.error}</Notice>}
      {guide.error && <Notice tone="error">{guide.error}</Notice>}
      {((panels.loading && !panels.data) || (guide.loading && !guide.data)) && <Loading />}
      {panels.data && guide.data && panels.data.length === 0 && guiding.length === 0 && (
        <EmptyState title="Nothing to mark right now">
          When the department puts you on a panel, or opens marking for a phase in which you guide a team, the teams appear here.
        </EmptyState>
      )}
      <div className="space-y-6">
        {guiding.length > 0 && (
          <Panel
            title="As guide: the teams you guide"
            id="guide"
            description={`Give your guide's part for each team you guide, and every mark of a student who was absent or on leave (the judges do not mark them). The judges' part of the students who presented is the panel's, not yours. ${guiding.filter((t) => t.submitted).length} of ${guiding.length} submitted.`}
            actions={<Pill tone="green">Marking open</Pill>}
          >
            {guiding[0].marking_note && (
              <div className="mb-4">
                <MarkingInstructions everyone={guiding[0].marking_note} />
              </div>
            )}
            <ol className="space-y-2">
              {guiding.map((team) => (
                <li key={`${team.phase_id}-${team.team_id}`}>
                  <Link
                    href={`/staff/score/?phase=${team.phase_id}&team=${team.team_id}`}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-surface p-4 ring-1 ring-line hover:ring-navy-900/30"
                  >
                    <span className="flex min-w-0 items-start gap-3">
                      {groupNumber(team.code) !== null && (
                        <span aria-hidden="true" className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-brand-600 font-display text-lg font-bold text-white">
                          {groupNumber(team.code)}
                        </span>
                      )}
                      <span className="min-w-0">
                        <span className="font-bold text-navy-900">{groupName(team.code)}</span>
                        <span className="ml-2 text-xs text-muted">{team.code}</span>
                        <span className="block text-sm text-muted">{team.title}</span>
                        <span className="block text-xs text-muted">{team.phase}</span>
                      </span>
                    </span>
                    <span className="flex shrink-0 flex-col items-end gap-1">
                      {team.submitted ? (
                        <Pill tone="green">Submitted</Pill>
                      ) : team.given_for_you?.length ? (
                        <Pill tone="green">{`Marks given by ${team.given_for_you.join(", ")}`}</Pill>
                      ) : (
                        <Pill>To mark</Pill>
                      )}
                      {team.absent ? <Pill tone="red">{team.absent === 1 ? "1 absent: you give their marks" : `${team.absent} absent: you give their marks`}</Pill> : null}
                    </span>
                  </Link>
                  <Link
                    href={`/staff/assessment/marks/?phase=${team.phase_id}&team=${team.team_id}`}
                    className="ml-4 mt-1 inline-block text-sm font-semibold text-brand-600 hover:underline"
                  >
                    See the panel&apos;s marks and remarks for {groupName(team.code)}
                  </Link>
                </li>
              ))}
            </ol>
          </Panel>
        )}
        {panels.data?.map((panel) => {
          const done = panel.teams.filter((t) => t.submitted).length;
          return (
            <Panel
              key={panel.panel_id}
              title={`As judge: ${panel.panel}${panel.room ? ` · ${panel.room}` : ""}`}
              id={`panel-${panel.panel_id}`}
              description={`${[groupRange(panel.teams.map((t) => t.code)), panel.phase].filter(Boolean).join(" · ")} · ${done} of ${panel.teams.length} groups submitted${panel.marks_until ? ` · you can mark until ${formatDateTime(panel.marks_until)}` : ""}`}
              actions={<Pill tone={panel.state === "open" ? "green" : "slate"}>{panel.state === "open" ? "Marking open" : "Closed"}</Pill>}
            >
              {panel.state === "open" && (panel.marking_note || panel.panel_note) && (
                <div className="mb-4">
                  <MarkingInstructions everyone={panel.marking_note} panel={panel.panel_note} panelName={panel.panel} />
                </div>
              )}
              <ol className="space-y-2">
                {panel.teams.map((team) => (
                  <li key={team.team_id}>
                    <Link
                      href={`/staff/score/?phase=${panel.phase_id}&team=${team.team_id}`}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-surface p-4 ring-1 ring-line hover:ring-navy-900/30"
                    >
                      <span className="flex min-w-0 items-start gap-3">
                        {groupNumber(team.code) !== null && (
                          <span aria-hidden="true" className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-navy-900 font-display text-lg font-bold text-white">
                            {groupNumber(team.code)}
                          </span>
                        )}
                        <span className="min-w-0">
                          <span className="font-bold text-navy-900">{groupName(team.code)}</span>
                          <span className="ml-2 text-xs text-muted">{team.code}</span>
                          <span className="block text-sm text-muted">{team.title}</span>
                          {team.starts_at && <span className="block text-xs text-muted">{formatDateTime(team.starts_at)}</span>}
                        </span>
                      </span>
                      <span className="flex shrink-0 flex-col items-end gap-1">
                        {team.submitted ? <Pill tone="green">Submitted</Pill> : <Pill>To mark</Pill>}
                        {team.guides && <Pill tone="sky">You guide it too: both parts, kept apart</Pill>}
                      </span>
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

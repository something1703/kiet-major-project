"use client";

import Link from "next/link";
import { useState } from "react";
import { Download } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { Me, MyAttendance, MyEventMarks, MyResults } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { EVENT_KINDS } from "@/lib/events";
import { formatDateTime, formatDay, groupName } from "@/lib/format";
import { downloadTablePdf } from "@/lib/pdf";
import { useQuery } from "@/lib/use-query";

const n = (value: string | number | null | undefined) => (value === null || value === undefined ? "—" : Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 }));

/** Results (ui-ux §5.9; Phase 4 step 7): published phases only, each part with remarks, and how the totals are made. */
export default function ResultsPage() {
  return (
    <SignedIn area="student">
      <AppShell>
        <Results />
      </AppShell>
    </SignedIn>
  );
}

function Results() {
  const results = useQuery("my-results", api.myResults);
  const events = useQuery("my-event-marks", api.myEventMarks);
  const attendance = useQuery("my-attendance", api.myAttendance);
  if (results.error) return <Notice tone="error">{results.error}</Notice>;
  if (!results.data || (!events.data && !events.error)) return <Loading />;
  const released = events.data ?? [];
  const { phases, totals } = results.data;
  return (
    <>
      <PageHeader
        eyebrow="Your projects"
        title="Results"
        description="Marks appear here once each phase is published, with your assessors' remarks."
        actions={(phases.length > 0 || released.length > 0) && <PdfButton results={results.data} events={released} />}
      />
      {events.error && <Notice tone="error">{events.error}</Notice>}
      {(attendance.data ?? []).length > 0 && <AttendanceRecord rows={attendance.data ?? []} />}
      {released.length > 0 && <EventMarks rows={released} />}
      {phases.length === 0 ? (
        released.length > 0 ? null : <EmptyState title="Nothing published yet">You are told as soon as a phase&apos;s or an event&apos;s marks are published.</EmptyState>
      ) : (
        <div className="space-y-6">
          {totals.phase_one && (
            <Panel title="Major Project, Phase I" id="phase-one" description="Semesters 5, 6 and 7 added, then penalties deducted (each a percentage of that sum).">
              <dl className="grid gap-3 text-sm sm:grid-cols-4">
                {Object.entries(totals.phase_one.scores).map(([code, score]) => (
                  <div key={code}>
                    <dt className="text-xs font-semibold uppercase tracking-wider text-muted">Semester {code.slice(-1)}</dt>
                    <dd className="font-display text-xl font-bold text-navy-900">{score === null ? "Awaiting" : n(score)}</dd>
                  </div>
                ))}
                <div>
                  <dt className="text-xs font-semibold uppercase tracking-wider text-muted">Total</dt>
                  <dd className="font-display text-xl font-bold text-brand-600">{totals.phase_one.total === null ? "Awaiting" : `${n(totals.phase_one.total)} / 250`}</dd>
                </div>
              </dl>
              {totals.phase_one.penalties.length > 0 && (
                <p className="mt-3 text-sm text-amber-900">
                  Penalties: {totals.phase_one.penalties.map((p, i) => `${n(p)}%${totals.phase_one?.penalty_marks[i] ? ` (${n(totals.phase_one.penalty_marks[i])} marks)` : ""}`).join(", ")}
                </p>
              )}
            </Panel>
          )}
          {totals.phase_two && (
            <Panel title="Major Project, Phase II" id="phase-two" description="Report 20 + presentation 20 + your best verified outcome (up to 60).">
              <p className="font-display text-2xl font-bold text-brand-600">{totals.phase_two.total === null ? "Awaiting marks" : `${n(totals.phase_two.total)} / 100`}</p>
              <p className="mt-1 text-sm text-muted">
                Report {n(totals.phase_two.report)} · Presentation {n(totals.phase_two.presentation)} · Outcome {n(totals.phase_two.outcome)}
              </p>
            </Panel>
          )}
          {phases.map((phase) => {
            const b = phase.breakdown;
            return (
              <Panel
                key={phase.code}
                title={phase.phase}
                id={`phase-${phase.code}`}
                description={`Published ${formatDateTime(phase.published_at)}${phase.version > 1 ? ` · updated (version ${phase.version})` : ""}`}
                actions={
                  b.on_leave ? (
                    <Pill tone="amber">On leave</Pill>
                  ) : b.absent ? (
                    <Pill tone="red">Absent</Pill>
                  ) : phase.complete ? (
                    <Pill tone="green">{`${n(phase.total)} / ${n(b.max_marks)}`}</Pill>
                  ) : (
                    <Pill tone="orange">Awaiting marks</Pill>
                  )
                }
              >
                {b.rejected && (
                  <div className="mb-4">
                    <Notice tone="error" title="Rejected">
                      {b.rejected}
                    </Notice>
                  </div>
                )}
                <div className="space-y-4">
                  {b.components.map((component) => (
                    <section key={component.id} className="rounded-2xl bg-surface p-4">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <h3 className="font-semibold text-navy-900">{component.name}</h3>
                        <span className="tabular font-semibold">
                          {component.score === null ? "Awaiting" : n(component.score)} / {n(component.max_marks)}
                        </span>
                      </div>
                      <ul className="mt-2 space-y-1 text-sm">
                        {component.criteria.map((criterion) => (
                          <li key={criterion.id} className="flex justify-between gap-3">
                            <span className="text-ink">{criterion.title}</span>
                            <span className="tabular text-muted">
                              {criterion.score === null ? `awaiting (${criterion.given} of ${criterion.required})` : `${n(criterion.score)} / ${n(criterion.max_marks)}`}
                            </span>
                          </li>
                        ))}
                      </ul>
                      {component.remarks.map((remark, index) => (
                        <blockquote key={index} className="mt-3 border-l-4 border-brand-500 pl-3 text-sm text-ink">
                          {remark.remark}
                          <span className="block text-xs text-muted">
                            {remark.by}, {formatDateTime(remark.at)}
                          </span>
                        </blockquote>
                      ))}
                    </section>
                  ))}
                </div>
                <p className="mt-3 text-xs text-muted">How it is calculated: each criterion is your judges&apos; average (2 decimals); parts and the phase add up.</p>
              </Panel>
            );
          })}
        </div>
      )}
    </>
  );
}

/** Marks from presentations and reviews held as events (docs/plan/06 §7), shown once the organiser releases them. */
function EventMarks({ rows }: { rows: MyEventMarks[] }) {
  return (
    <Panel title="Event marks" id="event-marks" description="Presentations and reviews marked at an event. Each criterion is your assessors' average (2 decimals)." className="mb-6">
      <ul className="space-y-4">
        {rows.map((row) => (
          <li key={row.event_id} className="rounded-2xl bg-surface p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="font-semibold text-navy-900">
                <Link href={`/schedule/?event=${row.event_id}`} className="underline-offset-4 hover:underline">
                  {row.title}
                </Link>
                <span className="block text-xs font-normal text-muted">
                  {EVENT_KINDS[row.kind]} · {formatDateTime(row.starts_at)} · released {formatDateTime(row.released_at)}
                </span>
              </h3>
              {row.state === "leave" ? (
                <Pill tone="amber">On leave</Pill>
              ) : row.state === "absent" ? (
                <Pill tone="red">Absent</Pill>
              ) : row.state === "complete" ? (
                <Pill tone="green">{`${n(row.total)} / ${n(row.max_marks)}`}</Pill>
              ) : (
                <Pill tone="orange">Not marked</Pill>
              )}
            </div>
            {row.state !== "absent" && row.state !== "leave" && (
              <ul className="mt-2 space-y-1 text-sm">
                {row.criteria.map((criterion) => (
                  <li key={criterion.title} className="flex justify-between gap-3">
                    <span className="text-ink">{criterion.title}</span>
                    <span className="tabular text-muted">{criterion.score === null ? "not marked" : `${n(criterion.score)} / ${n(criterion.max_marks)}`}</span>
                  </li>
                ))}
              </ul>
            )}
            {row.remarks.map((remark, index) => (
              <blockquote key={index} className="mt-3 border-l-4 border-brand-500 pl-3 text-sm text-ink">
                {remark.text}
                <span className="block text-xs text-muted">{remark.by}</span>
              </blockquote>
            ))}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

/** The published marks as a PDF (docs/plan/07 §6): the same numbers as this page; a missing mark stays "Awaiting", never filled in. */
function PdfButton({ results, events }: { results: MyResults; events: MyEventMarks[] }) {
  const { person } = useMe();
  const [busy, setBusy] = useState(false);
  return (
    <Button
      variant="secondary"
      pending={busy}
      onClick={async () => {
        setBusy(true);
        try {
          await downloadTablePdf(resultsPdf(person, results, events));
        } finally {
          setBusy(false);
        }
      }}
    >
      <Download aria-hidden="true" className="size-4" />
      Download PDF
    </Button>
  );
}

function resultsPdf(person: Me["person"], { phases, totals }: MyResults, events: MyEventMarks[]) {
  const body: string[][] = [];
  if (totals.phase_one) {
    const one = totals.phase_one;
    for (const [code, score] of Object.entries(one.scores)) body.push(["Major Project, Phase I", `Semester ${code.slice(-1)}`, score === null ? "Awaiting" : n(score)]);
    one.penalties.forEach((penalty, i) => body.push(["Major Project, Phase I", "Penalty", `${n(penalty)}%${one.penalty_marks[i] ? ` (${n(one.penalty_marks[i])} marks)` : ""}`]));
    body.push(["Major Project, Phase I", "Total", one.total === null ? "Awaiting" : `${n(one.total)} / ${n(one.max_marks)}`]);
  }
  if (totals.phase_two) {
    const two = totals.phase_two;
    body.push(["Major Project, Phase II", "Report", two.report === null ? "Awaiting" : n(two.report)]);
    body.push(["Major Project, Phase II", "Presentation", two.presentation === null ? "Awaiting" : n(two.presentation)]);
    body.push(["Major Project, Phase II", "Outcome", n(two.outcome)]);
    body.push(["Major Project, Phase II", "Total", two.total === null ? "Awaiting" : `${n(two.total)} / ${n(two.max_marks)}`]);
  }
  for (const phase of phases) {
    const b = phase.breakdown;
    const label = `${phase.phase}${phase.version > 1 ? ` (version ${phase.version})` : ""}`;
    if (b.absent) {
      body.push([label, "Result", b.on_leave ? "On leave" : "Absent"]);
      continue;
    }
    for (const component of b.components) {
      body.push([label, component.name, component.score === null ? `Awaiting / ${n(component.max_marks)}` : `${n(component.score)} / ${n(component.max_marks)}`]);
      for (const criterion of component.criteria)
        body.push(["", `   ${criterion.title}`, criterion.score === null ? "Awaiting" : `${n(criterion.score)} / ${n(criterion.max_marks)}`]);
    }
    if (b.rejected) body.push([label, "Rejected", b.rejected]);
    body.push([label, "Total", phase.complete ? `${n(phase.total)} / ${n(b.max_marks)}` : "Awaiting marks"]);
  }
  for (const event of events) {
    const label = `${event.title} (${EVENT_KINDS[event.kind]})`;
    if (event.state === "absent" || event.state === "leave") {
      body.push([label, "Result", event.state === "leave" ? "On leave" : "Absent"]);
      continue;
    }
    for (const criterion of event.criteria) body.push([label, criterion.title, criterion.score === null ? "Not marked" : `${n(criterion.score)} / ${n(criterion.max_marks)}`]);
    body.push([label, "Total", event.state === "complete" ? `${n(event.total)} / ${n(event.max_marks)}` : "Not marked"]);
  }
  return {
    title: "Project results",
    details: [
      [person.name, person.roll_no && `Roll ${person.roll_no}`, person.department].filter(Boolean).join(" · "),
      "Published marks only. A mark not yet given shows as Awaiting; nothing is estimated.",
    ],
    head: ["Phase or event", "Part", "Marks"],
    body,
    fileName: `results-${(person.roll_no ?? "student").replace(/[^\w-]+/g, "-")}.pdf`,
  };
}

const ATTENDANCE = { present: { label: "Present", tone: "green" }, absent: { label: "Absent", tone: "red" }, leave: { label: "On leave", tone: "amber" } } as const;

/** The student's attendance at each review, as the panel marked it (9 Dec 2026), shown before any marks are published. */
function AttendanceRecord({ rows }: { rows: MyAttendance[] }) {
  return (
    <div className="mb-6">
      <Panel
        title="Your attendance at reviews"
        id="attendance"
        description="As the panel marked it. Absent or on leave means no marks for that review. If something is wrong, tell your guide or the project coordinator."
      >
        <ul className="divide-y divide-line">
          {rows.map((row) => (
            <li key={row.phase_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <span className="min-w-0">
                <span className="block font-semibold text-navy-900">{row.phase}</span>
                <span className="block text-sm text-muted">
                  {groupName(row.team_code)}
                  {row.marked_at ? ` · ${formatDay(row.marked_at)}` : ""}
                </span>
              </span>
              <Pill tone={ATTENDANCE[row.status].tone}>{ATTENDANCE[row.status].label}</Pill>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

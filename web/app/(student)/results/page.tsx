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

/** Results (ui-ux §5.9): published reviews and released events, as your assessors' remarks. Students never see a mark or a
 *  total (11 Dec 2026); the department keeps the marks. */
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
  const { phases } = results.data;
  return (
    <>
      <PageHeader
        eyebrow="Your projects"
        title="Remarks"
        description="Your assessors' remarks on each review, once it is published. Marks are kept by the department and are not shown here."
        actions={(phases.length > 0 || released.length > 0) && <PdfButton results={results.data} events={released} />}
      />
      {events.error && <Notice tone="error">{events.error}</Notice>}
      {(attendance.data ?? []).length > 0 && <AttendanceRecord rows={attendance.data ?? []} />}
      {released.length > 0 && <EventRemarks rows={released} />}
      {phases.length === 0 ? (
        released.length > 0 ? null : <EmptyState title="Nothing published yet">You are told as soon as a review&apos;s remarks are published.</EmptyState>
      ) : (
        <div className="space-y-6">
          {phases.map((phase) => (
            <Panel
              key={phase.code}
              title={phase.phase}
              id={`phase-${phase.code}`}
              description={`Published ${formatDateTime(phase.published_at)}${phase.version > 1 ? ` · updated (version ${phase.version})` : ""}`}
              actions={phase.on_leave ? <Pill tone="amber">On leave</Pill> : phase.absent ? <Pill tone="red">Absent</Pill> : null}
            >
              {phase.rejected && (
                <div className="mb-4">
                  <Notice tone="error" title="Rejected">
                    {phase.rejected}
                  </Notice>
                </div>
              )}
              <div className="space-y-4">
                {phase.parts.map((part) => (
                  <section key={part.name} className="rounded-2xl bg-surface p-4">
                    <h3 className="font-semibold text-navy-900">{part.name}</h3>
                    {part.remarks.length === 0 ? (
                      <p className="mt-2 text-sm text-muted">No remark yet.</p>
                    ) : (
                      part.remarks.map((remark, index) => (
                        <blockquote key={index} className="mt-3 border-l-4 border-brand-500 pl-3 text-sm text-ink">
                          {remark.remark}
                          <span className="block text-xs text-muted">
                            {remark.by}, {formatDateTime(remark.at)}
                          </span>
                        </blockquote>
                      ))
                    )}
                  </section>
                ))}
              </div>
            </Panel>
          ))}
        </div>
      )}
    </>
  );
}

/** Remarks from presentations and reviews held as events (docs/plan/06 §7), once the organiser releases them. */
function EventRemarks({ rows }: { rows: MyEventMarks[] }) {
  return (
    <Panel title="Event remarks" id="event-marks" description="Presentations and reviews held as events: what your assessors wrote." className="mb-6">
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
              {row.state === "leave" ? <Pill tone="amber">On leave</Pill> : row.state === "absent" ? <Pill tone="red">Absent</Pill> : null}
            </div>
            {row.remarks.length === 0 ? (
              <p className="mt-2 text-sm text-muted">No remarks were written for you.</p>
            ) : (
              row.remarks.map((remark, index) => (
                <blockquote key={index} className="mt-3 border-l-4 border-brand-500 pl-3 text-sm text-ink">
                  {remark.text}
                  <span className="block text-xs text-muted">{remark.by}</span>
                </blockquote>
              ))
            )}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

/** The remarks as a PDF: the same words as this page, no marks. */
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
          await downloadTablePdf(remarksPdf(person, results, events));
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

function remarksPdf(person: Me["person"], { phases }: MyResults, events: MyEventMarks[]) {
  const body: string[][] = [];
  for (const phase of phases) {
    const label = `${phase.phase}${phase.version > 1 ? ` (version ${phase.version})` : ""}`;
    if (phase.absent) body.push([label, "Attendance", phase.on_leave ? "On leave" : "Absent"]);
    for (const part of phase.parts) {
      if (part.remarks.length === 0) body.push([label, part.name, "No remark yet"]);
      for (const remark of part.remarks) body.push([label, part.name, `${remark.remark} (${remark.by})`]);
    }
    if (phase.rejected) body.push([label, "Rejected", phase.rejected]);
  }
  for (const event of events) {
    const label = `${event.title} (${EVENT_KINDS[event.kind]})`;
    if (event.state === "absent" || event.state === "leave") body.push([label, "Attendance", event.state === "leave" ? "On leave" : "Absent"]);
    for (const remark of event.remarks) body.push([label, "Remark", `${remark.text} (${remark.by})`]);
  }
  return {
    title: "Project remarks",
    details: [[person.name, person.roll_no && `Roll ${person.roll_no}`, person.department].filter(Boolean).join(" · "), "Your assessors' remarks on published reviews and released events."],
    head: ["Review or event", "Part", "Remark"],
    body,
    fileName: `remarks-${(person.roll_no ?? "student").replace(/[^\w-]+/g, "-")}.pdf`,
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
        description="As the panel marked it. If you were absent or on leave, your guide gives your marks for that review, not the judges. If something is wrong, tell your guide or the project coordinator."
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

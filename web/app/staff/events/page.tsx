"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { EventForm } from "@/components/events/EventForm";
import { EventCard } from "@/components/events/EventView";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import { useMe } from "@/lib/auth/AuthProvider";
import { EVENT_KINDS, EVENT_STATUS } from "@/lib/events";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const MANAGERS = ["super_admin", "dean", "dept_admin", "project_coordinator"];

/** Events (docs/plan/06): the department's presentations, reviews and workshops; managers create and publish them. */
export default function EventsPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Events />
      </AppShell>
    </SignedIn>
  );
}

function Events() {
  const router = useRouter();
  const { person } = useMe();
  const manager = person.roles.some((role) => MANAGERS.includes(role.role));
  const superAdmin = person.roles.some((role) => role.role === "super_admin");
  const [when, setWhen] = useState<"upcoming" | "past" | "overview">("upcoming");
  const [creating, setCreating] = useState(false);
  const events = useQuery(when === "overview" ? null : `events-${when}`, () => api.events({ when: when === "overview" ? "upcoming" : when }));
  const options = useQuery(creating ? "event-options" : null, () => api.eventOptions());
  return (
    <>
      <PageHeader
        eyebrow="Schedule"
        title="Events"
        description="Presentations, reviews, workshops and deadlines. Publishing tells every student they concern, by notification and email, and reminds them the day before."
        actions={
          manager &&
          !creating && (
            <Button onClick={() => setCreating(true)}>
              <Plus aria-hidden="true" className="size-4" /> New event
            </Button>
          )
        }
      />
      <div className="mb-6">
        <Notice tone="info" title="Looking for the presentations with panels and marks?">
          They are run under <Link href="/staff/assessment/" className="font-semibold underline">Assessment</Link>: panels, rooms, judges, teams, marking
          time and results. Events here are notices to students (workshops, deadlines, reviews).
        </Notice>
      </div>
      {creating && (
        <Panel title="New event" className="mb-8" description="It is saved as a draft: nobody is told until you publish it.">
          {options.error && <Notice tone="error">{options.error}</Notice>}
          {!options.data && !options.error && <Loading />}
          {options.data && (
            <EventForm event={null} options={options.data} onCancel={() => setCreating(false)} onSaved={(saved) => router.push(`/staff/event/?id=${saved.id}`)} />
          )}
        </Panel>
      )}
      <div role="tablist" aria-label="Which events" className="mb-4 inline-flex rounded-full bg-surface p-1 ring-1 ring-line">
        {(manager ? (["upcoming", "past", "overview"] as const) : (["upcoming", "past"] as const)).map((tab) => (
          <button
            key={tab}
            role="tab"
            type="button"
            aria-selected={when === tab}
            onClick={() => setWhen(tab)}
            className={`min-h-9 rounded-full px-4 text-sm font-semibold transition ${when === tab ? "bg-navy-900 text-white" : "text-navy-900 hover:bg-white"}`}
          >
            {tab === "upcoming" ? "Upcoming" : tab === "past" ? "Past" : superAdmin ? "All departments" : "Overview"}
          </button>
        ))}
      </div>
      {when === "overview" && <Overview everyDepartment={superAdmin} />}
      {events.error && <Notice tone="error">{events.error}</Notice>}
      {when !== "overview" && !events.data && !events.error && <Loading />}
      {when !== "overview" && events.data && events.data.length === 0 && (
        <EmptyState title={when === "upcoming" ? "No upcoming events" : "No past events"}>
          {manager && when === "upcoming" ? "Create one with New event: it stays a draft until you publish it." : "Events of your department appear here once published."}
        </EmptyState>
      )}
      {when !== "overview" && events.data && events.data.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2">
          {events.data.map((event) => (
            <li key={event.id}>
              <EventCard event={event} href={`/staff/event/?id=${event.id}`} />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** Every event in the reader's scope over the last four months and ahead: attendance and marking at a glance. */
function Overview({ everyDepartment }: { everyDepartment: boolean }) {
  const rows = useQuery("events-overview", () => api.eventsOverview());
  if (rows.error) return <Notice tone="error">{rows.error}</Notice>;
  if (!rows.data) return <Loading />;
  if (rows.data.length === 0) return <EmptyState title="No events in the last four months">Events your departments create appear here with their attendance and marks.</EmptyState>;
  return (
    <>
      <p className="mb-3 text-sm text-muted">
        {everyDepartment ? "Every department's events" : "Your departments' events"} from the last four months and ahead, with attendance and marking. Open one for its roster; the activity log has every change.
      </p>
      <TableFrame label="Events overview" minWidth="min-w-[900px]">
          <thead>
            <tr>
              <th className={thClass}>Event</th>
              <th className={thClass}>When</th>
              <th className={thClass}>Status</th>
              <th className={thClass}>Students</th>
              <th className={thClass}>Present</th>
              <th className={thClass}>Absent</th>
              <th className={thClass}>On leave</th>
              <th className={thClass}>Assessors</th>
              <th className={thClass}>Marks</th>
            </tr>
          </thead>
          <tbody>
            {rows.data.map((row) => (
              <tr key={row.id}>
                <td className={tdClass}>
                  <Link href={`/staff/event/?id=${row.id}`} className="font-semibold text-navy-900 underline-offset-4 hover:underline">
                    {row.title}
                  </Link>
                  <span className="block text-xs text-muted">
                    {EVENT_KINDS[row.kind]} · {row.department ?? "University-wide"}
                  </span>
                </td>
                <td className={`${tdClass} whitespace-nowrap`}>{formatDateTime(row.starts_at)}</td>
                <td className={tdClass}>
                  <Pill tone={EVENT_STATUS[row.status].tone}>{EVENT_STATUS[row.status].label}</Pill>
                </td>
                <td className={tdClass}>{row.students}</td>
                <td className={tdClass}>{row.present}</td>
                <td className={tdClass}>{row.absent}</td>
                <td className={tdClass}>{row.leave ?? 0}</td>
                <td className={tdClass}>{row.assessors}</td>
                <td className={tdClass}>
                  {row.max_marks === null ? (
                    <span className="text-muted">No marks</span>
                  ) : (
                    <>
                      <span>
                        Out of {Number(row.max_marks)}
                        {row.marked !== null && ` · ${row.marked} of ${row.students} marked`}
                      </span>
                      <span className="block">{row.released ? <Pill tone="sky">Released</Pill> : <Pill tone="slate">Not released</Pill>}</span>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
      </TableFrame>
    </>
  );
}

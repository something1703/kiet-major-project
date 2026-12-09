"use client";

import { ArrowRight, CalendarDays, List, Plus, Search } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { EventForm } from "@/components/events/EventForm";
import { DayList, KIND_LOOK, MonthView, REVIEW_STATE, fromEvent, fromReview, reviewHref, type Entry, type Review } from "@/components/events/Schedule";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { EventKind } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES } from "@/lib/bank";
import { EVENT_KINDS, EVENT_STATUS } from "@/lib/events";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const MANAGERS = ["super_admin", "dean", "dept_admin", "project_coordinator"];
type View = "upcoming" | "month" | "past" | "overview";

/** Events (docs/plan/06): the department's presentations, reviews and workshops, and the judging under Assessment. */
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
  const [view, setView] = useState<View>("upcoming");
  const [creating, setCreating] = useState(false);
  const [typed, setTyped] = useState("");
  const [kind, setKind] = useState<"" | Entry["kind"]>("");
  const [draftsOnly, setDraftsOnly] = useState(false);
  const upcoming = useQuery("events-upcoming", () => api.events({ when: "upcoming" }));
  const past = useQuery(view === "past" || view === "month" ? "events-past" : null, () => api.events({ when: "past" }));
  const reviews = useQuery(manager ? "events-reviews" : null, loadReviews);
  const options = useQuery(creating ? "event-options" : null, () => api.eventOptions());

  const reviewEntries = (reviews.data ?? []).map(fromReview).filter((entry): entry is Entry => entry !== null);
  const [now] = useState(() => Date.now());
  const matches = (entry: Entry) =>
    (!kind || entry.kind === kind) &&
    (!draftsOnly || entry.draft) &&
    (!typed.trim() || `${entry.title} ${entry.audience} ${entry.place ?? ""}`.toLowerCase().includes(typed.trim().toLowerCase()));
  const upcomingEntries = (upcoming.data ?? []).map(fromEvent);
  const pastEntries = (past.data ?? []).map(fromEvent);
  const week = upcomingEntries.filter((entry) => !entry.cancelled && new Date(entry.startsAt).getTime() - now < 7 * 86400000);
  const drafts = upcomingEntries.filter((entry) => entry.draft);
  const live = (reviews.data ?? []).filter((review) => review.state === "open" || review.state === "closed");
  const loading = view === "upcoming" ? !upcoming.data && !upcoming.error : view === "past" ? !past.data && !past.error : view === "month" ? !upcoming.data || !past.data : false;
  const error = upcoming.error ?? (view !== "upcoming" ? past.error : null);

  // Reviews being judged sit on the calendar and, while marking is open or closed, at the top of the upcoming list.
  const shown =
    view === "upcoming"
      ? [...upcomingEntries, ...reviewEntries.filter((entry) => live.some((review) => entry.id === `review-${review.id}`))]
      : view === "past"
        ? [...pastEntries, ...reviewEntries.filter((entry) => !live.some((review) => entry.id === `review-${review.id}`))]
        : [...upcomingEntries, ...pastEntries, ...reviewEntries];
  const filtered = shown.filter(matches);
  const filtering = Boolean(kind || draftsOnly || typed.trim());

  return (
    <>
      <PageHeader
        eyebrow="Schedule"
        title="Events"
        description="Presentations, reviews, workshops and deadlines in one place. Publishing an event tells every student it concerns and reminds them the day before."
        actions={
          manager &&
          !creating && (
            <Button onClick={() => setCreating(true)}>
              <Plus aria-hidden="true" className="size-4" /> New event
            </Button>
          )
        }
      />

      {creating && (
        <Panel title="New event" className="mb-8" description="It is saved as a draft: nobody is told until you publish it.">
          {options.error && <Notice tone="error">{options.error}</Notice>}
          {!options.data && !options.error && <Loading />}
          {options.data && (
            <EventForm event={null} options={options.data} onCancel={() => setCreating(false)} onSaved={(saved) => router.push(`/staff/event/?id=${saved.id}`)} />
          )}
        </Panel>
      )}

      {manager && <Judging reviews={live} loading={!reviews.data && !reviews.error} />}

      <section aria-label="At a glance" className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Glance label="Next 7 days" value={upcoming.data ? week.length : null} detail={week[0] ? `Next: ${week[0].title}` : "Nothing this week"} />
        <Glance label="Coming up" value={upcoming.data ? upcomingEntries.filter((entry) => !entry.cancelled).length : null} detail="Published and draft, from today" />
        {manager ? (
          <Glance
            label="Drafts"
            value={upcoming.data ? drafts.length : null}
            detail={drafts.length ? "Not published: students are not told yet" : "Nothing waiting to publish"}
            action={
              drafts.length > 0
                ? {
                    label: draftsOnly ? "Show all" : "Show drafts",
                    run: () => {
                      setDraftsOnly(!draftsOnly);
                      setView("upcoming");
                    },
                  }
                : undefined
            }
          />
        ) : (
          <Glance label="This month" value={upcoming.data ? upcomingEntries.filter((entry) => entry.startsAt.slice(0, 7) === new Date(now).toISOString().slice(0, 7)).length : null} detail="Still to come this month" />
        )}
        <Glance label="Cancelled" value={upcoming.data ? upcomingEntries.filter((entry) => entry.cancelled).length : null} detail="Upcoming events called off" />
      </section>

      <div className="mb-5 flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="How to show events" className="flex max-w-full overflow-x-auto rounded-full bg-surface p-1 ring-1 ring-line">
          {(
            [
              { key: "upcoming", label: "Upcoming", Icon: List },
              { key: "month", label: "Month", Icon: CalendarDays },
              { key: "past", label: "Past", Icon: null },
              ...(manager ? [{ key: "overview", label: superAdmin ? "All departments" : "Attendance and marks", Icon: null }] : []),
            ] as { key: View; label: string; Icon: typeof List | null }[]
          ).map(({ key, label, Icon }) => (
            <button
              key={key}
              role="tab"
              type="button"
              aria-selected={view === key}
              onClick={() => setView(key)}
              className={`inline-flex min-h-10 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-4 text-sm font-semibold transition ${view === key ? "bg-navy-900 text-white" : "text-navy-900 hover:bg-white"}`}
            >
              {Icon && <Icon aria-hidden="true" className="size-4" />}
              {label}
            </button>
          ))}
        </div>
        {view !== "overview" && (
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:flex-1 sm:justify-end">
            <label className="relative min-w-full flex-1 sm:min-w-0 sm:max-w-xs">
              <span className="sr-only">Search events</span>
              <Search aria-hidden="true" className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
              <Input type="search" value={typed} placeholder="Search title, department, room" onChange={(event) => setTyped(event.target.value)} className="pl-10" />
            </label>
            <label className="w-full sm:w-44">
              <span className="sr-only">Kind of event</span>
              <Select value={kind} onChange={(event) => setKind(event.target.value as typeof kind)}>
                <option value="">Every kind</option>
                {(Object.keys(EVENT_KINDS) as EventKind[]).map((key) => (
                  <option key={key} value={key}>
                    {EVENT_KINDS[key]}
                  </option>
                ))}
                {manager && <option value="assessment">{KIND_LOOK.assessment.label}</option>}
              </Select>
            </label>
          </div>
        )}
      </div>

      {view === "overview" && <Overview everyDepartment={superAdmin} />}
      {view !== "overview" && (
        <div aria-live="polite">
          {error && <Notice tone="error">{error}</Notice>}
          {loading && !error && <Loading />}
          {!loading && !error && (
            <>
              {filtering && (
                <p className="mb-3 flex flex-wrap items-center gap-3 text-sm font-semibold text-muted">
                  {filtered.length === 1 ? "1 match" : `${filtered.length} matches`}
                  <button
                    type="button"
                    className="text-brand-600 hover:underline"
                    onClick={() => {
                      setTyped("");
                      setKind("");
                      setDraftsOnly(false);
                    }}
                  >
                    Clear
                  </button>
                </p>
              )}
              {view === "month" ? (
                <MonthView entries={filtered} />
              ) : filtered.length ? (
                <DayList entries={filtered} newestFirst={view === "past"} />
              ) : (
                <EmptyState title={filtering ? "Nothing matches" : view === "upcoming" ? "Nothing coming up" : "No past events"}>
                  {filtering
                    ? "Try another word or kind, or clear the search."
                    : view === "upcoming"
                      ? manager
                        ? "Use New event to tell students about a workshop, a submission deadline or a review. It stays a draft until you publish it."
                        : "Your department's events appear here once they are published."
                      : "Events appear here once they are over."}
                </EmptyState>
              )}
            </>
          )}
        </div>
      )}
    </>
  );
}

/** Every review of the reader's live programme runs that is not a draft; a run whose phases fail to load is skipped. */
async function loadReviews(): Promise<Review[]> {
  const runs = (await api.programmeRuns()).filter((run) => run.status !== "closed");
  const lists = await Promise.all(runs.map((run) => api.phases(run.id).then((phases) => phases.map((phase) => ({ ...phase, run })), () => [] as Review[])));
  return lists.flat().filter((review) => review.state !== "draft");
}

/** The presentations being judged now (run under Assessment), so this page is never silent about them. One card per
 * review and state, with a link per department's run, so ten departments' Semester 7 reviews stay one line. */
function Judging({ reviews, loading }: { reviews: Review[]; loading: boolean }) {
  if (loading) return null;
  if (reviews.length === 0)
    return (
      <p className="mb-6 text-sm text-muted">
        Presentations with panels, judges and marks are run under{" "}
        <Link href="/staff/assessment/" className="font-semibold text-navy-900 underline-offset-4 hover:underline">
          Assessment
        </Link>
        . None is being judged now.
      </p>
    );
  const groups = new Map<string, Review[]>();
  for (const review of [...reviews].sort((a, b) => a.run.department.localeCompare(b.run.department))) {
    const key = `${review.state}|${review.name}`;
    groups.set(key, [...(groups.get(key) ?? []), review]);
  }
  return (
    <section aria-labelledby="judging-heading" className="mb-6">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="judging-heading" className="font-display text-lg font-bold text-navy-900">
          Being judged
        </h2>
        <Link href="/staff/assessment/" className="text-sm font-semibold text-brand-600 hover:underline">
          Panels, judges and marks are under Assessment
        </Link>
      </div>
      <ul className="grid gap-3 lg:grid-cols-2">
        {[...groups.values()].map((items) => {
          const state = REVIEW_STATE[items[0].state];
          const opened = items.map((review) => review.opens_at).filter((at): at is string => Boolean(at)).sort()[0];
          return (
            <li key={`${items[0].state}-${items[0].name}`} className="rounded-3xl bg-navy-900 p-5 text-white shadow-lg shadow-navy-900/10">
              <div className="flex flex-wrap items-center gap-2">
                <Pill tone={state?.tone ?? "slate"}>{state?.label ?? items[0].state}</Pill>
                <span className="text-sm text-white/70">
                  {items.length === 1 ? "1 department" : `${items.length} departments`}
                  {opened && ` · opened ${formatDateTime(opened)}`}
                </span>
              </div>
              <p className="mt-2 font-display text-lg font-bold">{items[0].name}</p>
              <ul className="mt-3 flex flex-wrap gap-2" aria-label={`${items[0].name}: open a department's review`}>
                {items.map((review) => (
                  <li key={review.id}>
                    <Link
                      href={reviewHref(review)}
                      className="group inline-flex min-h-9 items-center gap-1 rounded-full bg-white/10 px-3 text-sm font-semibold ring-1 ring-inset ring-white/20 transition hover:bg-white hover:text-navy-900"
                    >
                      {review.run.department} <span className="font-normal opacity-75">{PROGRAMMES[review.run.programme].replace(" Project", "")}</span>
                      <ArrowRight aria-hidden="true" className="size-3.5 transition group-hover:translate-x-0.5" />
                    </Link>
                  </li>
                ))}
              </ul>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Glance({ label, value, detail, action }: { label: string; value: number | null; detail: string; action?: { label: string; run: () => void } }) {
  return (
    <div className="flex flex-col rounded-3xl bg-white p-4 ring-1 ring-line sm:p-5">
      <p className="text-sm font-semibold text-muted">{label}</p>
      <p className="mt-1 font-display text-3xl font-bold tabular text-navy-900">{value === null ? "–" : value.toLocaleString("en-IN")}</p>
      <p className="mt-1 line-clamp-2 text-xs text-muted">{detail}</p>
      {action && (
        <button type="button" onClick={action.run} className="mt-2 self-start text-sm font-semibold text-brand-600 hover:underline">
          {action.label}
        </button>
      )}
    </div>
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

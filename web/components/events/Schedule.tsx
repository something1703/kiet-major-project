"use client";

import Link from "next/link";
import { useState } from "react";
import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  Compass,
  GraduationCap,
  MapPin,
  Presentation,
  ScrollText,
  Upload,
  Users,
  type LucideIcon,
} from "lucide-react";
import { Pill } from "@/components/ui/Page";
import type { EventItem, EventKind, PhaseItem, ProgrammeRun } from "@/lib/api/types";
import { PROGRAMMES } from "@/lib/bank";
import { EVENT_KINDS, eventAudience, eventPlace } from "@/lib/events";
import { IST } from "@/lib/format";

/** One line on the schedule: an event, or an assessment review (a phase opened for marking under Assessment). */
export type Entry = {
  id: string;
  kind: EventKind | "assessment";
  title: string;
  startsAt: string;
  endsAt: string | null;
  place: string | null;
  audience: string;
  href: string;
  status: { label: string; tone: "slate" | "green" | "red" | "orange" | "sky" | "amber" } | null;
  cancelled: boolean;
  draft: boolean;
  marks: boolean;
};

export type Review = PhaseItem & { run: ProgrammeRun };

export const REVIEW_STATE: Record<string, { label: string; tone: "orange" | "sky" | "green" }> = {
  open: { label: "Marking now", tone: "orange" },
  closed: { label: "Marking closed, not published", tone: "sky" },
  published: { label: "Results published", tone: "green" },
};

/** Each kind has an icon and a tint; the kind's name is always written beside it, so colour is never the only cue. */
export const KIND_LOOK: Record<Entry["kind"], { Icon: LucideIcon; tint: string; label: string }> = {
  presentation: { Icon: Presentation, tint: "bg-brand-50 text-brand-700 ring-brand-100", label: EVENT_KINDS.presentation },
  review: { Icon: ScrollText, tint: "bg-sky-50 text-sky-800 ring-sky-200", label: EVENT_KINDS.review },
  submission: { Icon: Upload, tint: "bg-amber-50 text-amber-800 ring-amber-200", label: EVENT_KINDS.submission },
  workshop: { Icon: GraduationCap, tint: "bg-emerald-50 text-emerald-800 ring-emerald-200", label: EVENT_KINDS.workshop },
  orientation: { Icon: Compass, tint: "bg-violet-50 text-violet-800 ring-violet-200", label: EVENT_KINDS.orientation },
  meeting: { Icon: Users, tint: "bg-slate-100 text-slate-700 ring-slate-200", label: EVENT_KINDS.meeting },
  other: { Icon: CalendarDays, tint: "bg-slate-100 text-slate-700 ring-slate-200", label: EVENT_KINDS.other },
  assessment: { Icon: ClipboardCheck, tint: "bg-navy-900 text-white ring-navy-900", label: "Judging" },
};

export function fromEvent(event: EventItem): Entry {
  return {
    id: event.id,
    kind: event.kind,
    title: event.title,
    startsAt: event.starts_at,
    endsAt: event.ends_at,
    place: eventPlace(event),
    audience: eventAudience(event),
    href: `/staff/event/?id=${event.id}`,
    status: event.status === "draft" ? { label: "Draft, not published", tone: "slate" } : event.status === "cancelled" ? { label: "Cancelled", tone: "red" } : null,
    cancelled: event.status === "cancelled",
    draft: event.status === "draft",
    marks: event.max_marks !== null,
  };
}

/** A review is placed on the day marking opened; one never opened has no day and stays off the calendar. */
export function fromReview(review: Review): Entry | null {
  if (!review.opens_at) return null;
  return {
    id: `review-${review.id}`,
    kind: "assessment",
    title: review.name,
    startsAt: review.opens_at,
    endsAt: review.closes_at,
    place: null,
    audience: `${review.run.department} · ${PROGRAMMES[review.run.programme]} · ${review.run.batch}`,
    href: reviewHref(review),
    status: REVIEW_STATE[review.state] ?? null,
    cancelled: false,
    draft: false,
    marks: true,
  };
}

export const reviewHref = (review: Review) => `/staff/assessment/?run=${review.run.id}&phase=${review.id}&view=marking`;

// ---------- Days, in India time ----------

/** "2026-12-09" for a moment, in India time. */
export const dayKey = (iso: string | Date) =>
  new Intl.DateTimeFormat("en-CA", { timeZone: IST, year: "numeric", month: "2-digit", day: "2-digit" }).format(typeof iso === "string" ? new Date(iso) : iso);

const fromKey = (key: string) => new Date(`${key}T00:00:00Z`);
const addDays = (key: string, days: number) => new Date(fromKey(key).getTime() + days * 86400000).toISOString().slice(0, 10);

const time = (iso: string) =>
  new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", hour12: true, timeZone: IST }).format(new Date(iso)).toLowerCase();

/** "10:00 am – 1:00 pm", or just the start when it ends on another day or has no end. */
export function timeText(entry: Pick<Entry, "startsAt" | "endsAt" | "kind">): string {
  if (entry.kind === "assessment") return `Opened ${time(entry.startsAt)}`;
  if (entry.endsAt && dayKey(entry.endsAt) === dayKey(entry.startsAt)) return `${time(entry.startsAt)} – ${time(entry.endsAt)}`;
  return time(entry.startsAt);
}

/** "Today", "Tomorrow", "Yesterday", else "Fri 12 Dec" (with the year when it is not this year). */
export function dayHeading(key: string, today = dayKey(new Date())): { title: string; detail: string } {
  const date = fromKey(key);
  const long = new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC", ...(key.slice(0, 4) !== today.slice(0, 4) && { year: "numeric" }) }).format(date);
  const near = key === today ? "Today" : key === addDays(today, 1) ? "Tomorrow" : key === addDays(today, -1) ? "Yesterday" : null;
  return near ? { title: near, detail: long } : { title: long, detail: "" };
}

// ---------- The list, grouped by day ----------

/** Entries grouped under a heading per day; days with nothing are left out. */
export function DayList({ entries, newestFirst = false }: { entries: Entry[]; newestFirst?: boolean }) {
  const today = dayKey(new Date());
  const groups = new Map<string, Entry[]>();
  for (const entry of [...entries].sort((a, b) => (newestFirst ? b.startsAt.localeCompare(a.startsAt) : a.startsAt.localeCompare(b.startsAt)))) {
    const key = dayKey(entry.startsAt);
    groups.set(key, [...(groups.get(key) ?? []), entry]);
  }
  return (
    <ol className="space-y-6">
      {[...groups.entries()].map(([key, items]) => {
        const heading = dayHeading(key, today);
        return (
          <li key={key} aria-labelledby={`day-${key}`}>
            <h3 id={`day-${key}`} className="mb-2 flex items-baseline gap-2 font-display text-base font-bold text-navy-900">
              {heading.title}
              {heading.detail && <span className="text-sm font-normal text-muted">{heading.detail}</span>}
              {key === today && <span className="sr-only">(today)</span>}
            </h3>
            <ul className="overflow-hidden rounded-3xl bg-white ring-1 ring-line">
              {items.map((entry) => (
                <li key={entry.id} className="border-b border-line last:border-b-0">
                  <EntryRow entry={entry} />
                </li>
              ))}
            </ul>
          </li>
        );
      })}
    </ol>
  );
}

export function EntryRow({ entry }: { entry: Entry }) {
  const look = KIND_LOOK[entry.kind];
  return (
    <Link href={entry.href} className="group flex items-start gap-4 p-4 transition hover:bg-surface/70 sm:items-center">
      <span className="w-24 shrink-0 pt-0.5 text-sm font-semibold tabular text-navy-900 sm:pt-0">{timeText(entry)}</span>
      <span aria-hidden="true" className={`hidden size-10 shrink-0 items-center justify-center rounded-xl ring-1 ring-inset sm:flex ${look.tint}`}>
        <look.Icon className="size-5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-bold uppercase tracking-wider text-brand-600">{look.label}</span>
          {entry.status && <Pill tone={entry.status.tone}>{entry.status.label}</Pill>}
          {entry.marks && entry.kind !== "assessment" && <Pill tone="sky">Marks</Pill>}
        </span>
        <span className={`mt-0.5 block font-semibold text-navy-900 group-hover:underline ${entry.cancelled ? "line-through decoration-1" : ""}`}>{entry.title}</span>
        <span className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-sm text-muted">
          <span>{entry.audience}</span>
          {entry.place && (
            <span className="inline-flex items-center gap-1">
              <MapPin aria-hidden="true" className="size-3.5" /> {entry.place}
            </span>
          )}
        </span>
      </span>
      <ChevronRight aria-hidden="true" className="mt-1 size-4 shrink-0 text-muted transition group-hover:translate-x-0.5 group-hover:text-navy-900 sm:mt-0" />
    </Link>
  );
}

// ---------- The month ----------

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const SHOWN_PER_DAY = 2;

/** A month grid (Monday first). A day shows its first entries and "+N more"; choosing a day lists it in full below. */
export function MonthView({ entries }: { entries: Entry[] }) {
  const today = dayKey(new Date());
  const [month, setMonth] = useState(today.slice(0, 7));
  const [chosen, setChosen] = useState<string | null>(null);
  const byDay = new Map<string, Entry[]>();
  for (const entry of [...entries].sort((a, b) => a.startsAt.localeCompare(b.startsAt))) {
    const key = dayKey(entry.startsAt);
    byDay.set(key, [...(byDay.get(key) ?? []), entry]);
  }
  const first = `${month}-01`;
  const offset = (fromKey(first).getUTCDay() + 6) % 7;
  const start = addDays(first, -offset);
  const weeks = Math.ceil((offset + daysIn(month)) / 7);
  const days = Array.from({ length: weeks * 7 }, (_, i) => addDays(start, i));
  const shift = (by: number) => {
    const date = fromKey(first);
    date.setUTCMonth(date.getUTCMonth() + by);
    setMonth(date.toISOString().slice(0, 7));
    setChosen(null);
  };
  const monthTitle = new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }).format(fromKey(first));
  const inMonth = entries.filter((entry) => dayKey(entry.startsAt).startsWith(month)).length;
  const selected = chosen ? (byDay.get(chosen) ?? []) : [];
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-display text-lg font-bold text-navy-900" aria-live="polite">
          {monthTitle} <span className="text-sm font-normal text-muted">· {inMonth === 1 ? "1 item" : `${inMonth} items`}</span>
        </h3>
        <div className="flex items-center gap-1">
          <button type="button" onClick={() => shift(-1)} aria-label="Previous month" className="flex size-10 items-center justify-center rounded-full ring-1 ring-line hover:bg-white">
            <ChevronLeft aria-hidden="true" className="size-4" />
          </button>
          <button
            type="button"
            onClick={() => {
              setMonth(today.slice(0, 7));
              setChosen(today);
            }}
            className="min-h-10 rounded-full px-4 text-sm font-semibold text-navy-900 ring-1 ring-line hover:bg-white"
          >
            Today
          </button>
          <button type="button" onClick={() => shift(1)} aria-label="Next month" className="flex size-10 items-center justify-center rounded-full ring-1 ring-line hover:bg-white">
            <ChevronRight aria-hidden="true" className="size-4" />
          </button>
        </div>
      </div>
      <div className="overflow-hidden rounded-3xl bg-line ring-1 ring-line">
        <div className="grid grid-cols-7 gap-px">
          {WEEKDAYS.map((name) => (
            <div key={name} aria-hidden="true" className="bg-surface px-2 py-2 text-center text-xs font-bold uppercase tracking-wider text-muted">
              {name}
            </div>
          ))}
          {days.map((key) => {
            const items = byDay.get(key) ?? [];
            const outside = !key.startsWith(month);
            const isToday = key === today;
            const isChosen = key === chosen;
            const label = `${dayHeading(key, today).title}${dayHeading(key, today).detail ? `, ${dayHeading(key, today).detail}` : ""}: ${items.length === 0 ? "nothing" : items.length === 1 ? "1 item" : `${items.length} items`}`;
            return (
              <button
                key={key}
                type="button"
                aria-label={label}
                aria-pressed={isChosen}
                onClick={() => setChosen(isChosen ? null : key)}
                className={`flex min-h-16 flex-col items-stretch gap-1 p-1.5 text-left align-top transition sm:min-h-28 sm:p-2 ${outside ? "bg-surface/60" : "bg-white"} ${isChosen ? "outline-2 -outline-offset-2 outline-brand-500" : "hover:bg-surface"}`}
              >
                <span
                  className={`inline-flex size-7 items-center justify-center self-start rounded-full text-sm tabular ${isToday ? "bg-brand-600 font-bold text-white" : outside ? "text-muted/70" : "font-semibold text-navy-900"}`}
                >
                  {Number(key.slice(8))}
                </span>
                {/* Phones: a dot per item (up to three). Wider screens: the first titles and "+N more". */}
                {items.length > 0 && (
                  <span aria-hidden="true" className="flex gap-1 sm:hidden">
                    {items.slice(0, 3).map((entry) => (
                      <span key={entry.id} className={`size-1.5 rounded-full ${entry.kind === "assessment" ? "bg-navy-900" : entry.cancelled ? "bg-red-400" : "bg-brand-500"}`} />
                    ))}
                  </span>
                )}
                <span aria-hidden="true" className="hidden space-y-1 sm:block">
                  {items.slice(0, SHOWN_PER_DAY).map((entry) => (
                    <span
                      key={entry.id}
                      className={`block truncate rounded-md px-1.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${KIND_LOOK[entry.kind].tint} ${entry.cancelled ? "line-through" : ""} ${entry.draft ? "opacity-60" : ""}`}
                    >
                      {entry.kind !== "assessment" && <span className="font-normal">{timeText(entry).split(" – ")[0]} </span>}
                      {entry.title}
                    </span>
                  ))}
                  {items.length > SHOWN_PER_DAY && <span className="block px-1.5 text-xs font-semibold text-brand-600">+{items.length - SHOWN_PER_DAY} more</span>}
                </span>
              </button>
            );
          })}
        </div>
      </div>
      <div className="mt-5" aria-live="polite">
        {chosen &&
          (selected.length ? (
            <DayList entries={selected} />
          ) : (
            <p className="rounded-3xl bg-white p-5 text-sm text-muted ring-1 ring-line">Nothing on {dayHeading(chosen, today).title === "Today" ? "today" : dayHeading(chosen, today).title}.</p>
          ))}
        {!chosen && <p className="text-sm text-muted">Choose a day to see everything on it.</p>}
      </div>
    </div>
  );
}

function daysIn(month: string): number {
  const [year, m] = month.split("-").map(Number);
  return new Date(Date.UTC(year, m, 0)).getUTCDate();
}

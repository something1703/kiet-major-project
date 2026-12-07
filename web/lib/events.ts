/** Events and the schedule (docs/plan/06): words, tones and the calendar file. */

import type { EventItem, EventKind, EventStatus } from "./api/types";
import { formatDateTime } from "./format";

export const EVENT_KINDS: Record<EventKind, string> = {
  presentation: "Presentation",
  review: "Review",
  submission: "Submission",
  workshop: "Workshop",
  orientation: "Orientation",
  meeting: "Meeting",
  other: "Other",
};

export const EVENT_STATUS: Record<EventStatus, { label: string; tone: "slate" | "green" | "red" }> = {
  draft: { label: "Draft", tone: "slate" },
  published: { label: "Published", tone: "green" },
  cancelled: { label: "Cancelled", tone: "red" },
};

/** "Block C LT-3, Seminar hall" or null. */
export function eventPlace(event: Pick<EventItem, "room" | "venue">): string | null {
  return [event.room, event.venue].filter(Boolean).join(", ") || null;
}

/** Who an event is for, in words: "IT · Major · IT 2023", "University-wide". */
export function eventAudience(event: Pick<EventItem, "department" | "programme" | "batch" | "phase">): string {
  const parts = [event.department ?? "University-wide", event.programme && (event.programme === "major" ? "Major" : "Mini"), event.batch, event.phase];
  return parts.filter(Boolean).join(" · ");
}

/** The value a datetime-local input shows for a stored time (the browser's own time zone). */
export function localValue(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function icsTime(iso: string): string {
  return new Date(iso).toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
}

function icsText(text: string): string {
  return text.replace(/\\/g, "\\\\").replace(/\n/g, "\\n").replace(/([,;])/g, "\\$1");
}

/** Saves an .ics file the phone or laptop calendar opens ("Add to calendar"). Made in the browser: nothing is sent. */
export function downloadCalendarFile(event: { id: string; title: string; starts_at: string; ends_at: string | null; place: string | null; description?: string; link?: string | null }) {
  const end = event.ends_at ?? new Date(new Date(event.starts_at).getTime() + 60 * 60 * 1000).toISOString();
  const description = [event.description, event.link].filter(Boolean).join("\n\n");
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//KIET//KIET Projects//EN",
    "BEGIN:VEVENT",
    `UID:${event.id}@projects.kiet.edu`,
    `DTSTAMP:${icsTime(new Date().toISOString())}`,
    `DTSTART:${icsTime(event.starts_at)}`,
    `DTEND:${icsTime(end)}`,
    `SUMMARY:${icsText(event.title)}`,
    ...(event.place ? [`LOCATION:${icsText(event.place)}`] : []),
    ...(description ? [`DESCRIPTION:${icsText(description)}`] : []),
    "END:VEVENT",
    "END:VCALENDAR",
  ];
  const url = URL.createObjectURL(new Blob([lines.join("\r\n")], { type: "text/calendar" }));
  const link = Object.assign(document.createElement("a"), { href: url, download: `${event.title.replace(/[^\w-]+/g, "-").slice(0, 60) || "event"}.ics` });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** "Tue 10 Mar, 10:30 am to 12:00 pm". */
export function eventWhen(event: Pick<EventItem, "starts_at" | "ends_at">): string {
  if (!event.ends_at) return formatDateTime(event.starts_at);
  const start = formatDateTime(event.starts_at);
  const end = formatDateTime(event.ends_at);
  const [startDay] = start.split(", ");
  const [endDay, endTime] = end.split(", ");
  return startDay === endDay ? `${start} to ${endTime}` : `${start} to ${end}`;
}


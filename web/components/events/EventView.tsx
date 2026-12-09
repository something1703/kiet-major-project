"use client";

import { Award, CalendarPlus, ClipboardCheck, Clock, ExternalLink, MapPin, Pencil, Send, Users, XCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useReason } from "@/components/useReason";
import { Button } from "@/components/ui/Button";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { EventDetail, EventItem } from "@/lib/api/types";
import { EVENT_KINDS, EVENT_STATUS, downloadCalendarFile, eventAudience, eventPlace, eventWhen } from "@/lib/events";
import { count, formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";
import { EventForm } from "./EventForm";
import { EventSheet } from "./EventSheet";
import { AssessorsPanel, MarkingPanel, ReleasePanel } from "./EventSetup";

/** One event in a list, linking to its page. */
export function EventCard({ event, href }: { event: EventItem; href: string }) {
  const place = eventPlace(event);
  const cancelled = event.status === "cancelled";
  return (
    <Link href={href} className="group block rounded-2xl bg-white p-4 ring-1 ring-line transition hover:ring-navy-900/30">
      <span className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-bold uppercase tracking-wider text-brand-600">
          {EVENT_KINDS[event.kind]} · {eventAudience(event)}
        </span>
        {event.status !== "published" && <Pill tone={EVENT_STATUS[event.status].tone}>{EVENT_STATUS[event.status].label}</Pill>}
      </span>
      <span className={`mt-1 block font-semibold text-navy-900 ${cancelled ? "line-through decoration-1" : ""}`}>{event.title}</span>
      <span className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
        <span className="inline-flex items-center gap-1.5">
          <Clock aria-hidden="true" className="size-4" /> {eventWhen(event)}
        </span>
        {place && (
          <span className="inline-flex items-center gap-1.5">
            <MapPin aria-hidden="true" className="size-4" /> {place}
          </span>
        )}
      </span>
    </Link>
  );
}

/** An event's page: what, when, where, who; the reader's own slot; for managers, publish, change and cancel. */
export function EventView({ id, area, back }: { id: string | null; area: "student" | "staff"; back: { href: string; label: string } }) {
  const event = useQuery(id ? `event-${id}` : null, () => api.event(id ?? ""));
  if (!id) return <Notice tone="error">This link has no event in it. Open the event from the schedule.</Notice>;
  if (event.error) return <Notice tone="error">{event.error}</Notice>;
  if (!event.data) return <Loading />;
  return <EventPage event={event.data} area={area} back={back} onChange={event.setData} reload={event.reload} />;
}

function EventPage({ event, area, back, onChange, reload }: { event: EventDetail; area: "student" | "staff"; back: { href: string; label: string }; onChange: (event: EventDetail) => void; reload: () => void }) {
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const [openedAt] = useState(() => Date.now());
  const { ask, dialog } = useReason(reload);
  const options = useQuery(editing && event.can_manage ? "event-options" : null, () => api.eventOptions());
  const place = eventPlace(event);
  const manage = area === "staff" && event.can_manage;

  async function publish() {
    setPending(true);
    setMessage(null);
    try {
      onChange(await api.publishEvent(event.id));
      setConfirming(false);
      setMessage({ tone: "success", text: "Published. Everyone it concerns has been told in the portal and by email." });
    } catch (failure) {
      setMessage({ tone: "error", text: errorMessage(failure) });
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      {dialog}
      <PageHeader
        eyebrow={`${EVENT_KINDS[event.kind]} · ${eventAudience(event)}`}
        title={event.title}
        description={
          <Link href={back.href} className="text-brand-600 underline-offset-4 hover:underline">
            {back.label}
          </Link>
        }
        actions={
          event.status !== "cancelled" && (
            <Button
              variant="secondary"
              onClick={() => downloadCalendarFile({ id: event.id, title: event.title, starts_at: event.starts_at, ends_at: event.ends_at, place, description: event.description, link: event.link })}
            >
              <CalendarPlus aria-hidden="true" className="size-4" /> Add to calendar
            </Button>
          )
        }
      />
      {message && (
        <div className="mb-6">
          <Notice tone={message.tone}>{message.text}</Notice>
        </div>
      )}
      {event.status === "cancelled" && (
        <div className="mb-6">
          <Notice tone="error" title="This event was cancelled">
            {event.cancel_reason}
          </Notice>
        </div>
      )}
      {editing && options.data ? (
        <Panel title={event.status === "draft" ? "Change the draft" : "Change the event"}>
          <EventForm
            event={event}
            options={options.data}
            onCancel={() => setEditing(false)}
            onSaved={(saved) => {
              onChange(saved);
              setEditing(false);
              setMessage({ tone: "success", text: saved.version > event.version ? "Saved. Everyone it concerns has been told about the change." : "Saved." });
            }}
          />
        </Panel>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
          <Panel title="Details">
            <dl className="space-y-4 text-sm">
              <Detail icon={<Clock aria-hidden="true" className="size-5" />} label="When">
                {eventWhen(event)}
              </Detail>
              <Detail icon={<MapPin aria-hidden="true" className="size-5" />} label="Where">
                {place ?? (event.link ? "Online" : "To be announced")}
                {event.link && (
                  <a href={event.link} target="_blank" rel="noopener noreferrer" className="ml-2 inline-flex items-center gap-1 font-semibold text-brand-600 underline-offset-4 hover:underline">
                    Join online <ExternalLink aria-hidden="true" className="size-3.5" />
                  </a>
                )}
              </Detail>
              <Detail icon={<Users aria-hidden="true" className="size-5" />} label="For">
                {eventAudience(event)}
              </Detail>
              {event.max_marks && (
                <Detail icon={<Award aria-hidden="true" className="size-5" />} label="Marks">
                  Out of {Number(event.max_marks)}
                  {event.criteria.length > 1 && `: ${event.criteria.map((c) => `${c.title} ${Number(c.max_marks)}`).join(", ")}`}
                </Detail>
              )}
            </dl>
            {event.description && <p className="mt-6 whitespace-pre-line text-sm leading-relaxed text-ink">{event.description}</p>}
          </Panel>
          <div className="space-y-6">
            {event.my_slots.length > 0 && (
              <Panel title="Your presentation" description="Be there ten minutes early. Every member presents.">
                <ul className="space-y-3">
                  {event.my_slots.map((slot) => (
                    <li key={slot.team_id} className="rounded-2xl bg-brand-50 p-4 ring-1 ring-brand-100">
                      <p className="font-semibold text-navy-900">{slot.starts_at ? formatDateTime(slot.starts_at) : "Time to be announced"}</p>
                      <p className="mt-1 text-sm text-ink">{[slot.panel, slot.room].filter(Boolean).join(", ")}</p>
                      <p className="mt-1 text-xs text-muted">Team {slot.team}</p>
                    </li>
                  ))}
                </ul>
              </Panel>
            )}
            {area === "student" && <StudentResult event={event} />}
            {area === "staff" && event.phase_id && event.status === "published" && (
              <Notice title="Marked on the judging screen">
                This presentation belongs to {event.phase}: judges take attendance and give marks with the phase&apos;s rubric under Judging, and results are published with the phase.
              </Notice>
            )}
            {area === "student" && event.phase_id && event.kind === "presentation" && event.my_slots.length === 0 && event.status === "published" && (
              <Notice>Your team has no slot yet. Your department will tell you when it is set.</Notice>
            )}
            {manage && (
              <Panel title="Manage">
                <div className="mb-4 flex items-center gap-2">
                  <Pill tone={EVENT_STATUS[event.status].tone}>{EVENT_STATUS[event.status].label}</Pill>
                  {event.published_at && <span className="text-xs text-muted">since {formatDateTime(event.published_at)}</span>}
                </div>
                {event.audience && (
                  <p className="text-sm text-ink">
                    Reaches {count(event.audience.students, "student")}
                    {event.notify_staff ? ` and ${count(event.audience.staff, "staff member")}` : ""}.
                  </p>
                )}
                {event.clashes && event.clashes.length > 0 && (
                  <div className="mt-4">
                    <Notice tone="warning" title="Room clash">
                      <ul className="list-disc space-y-1 pl-5">
                        {event.clashes.map((clash) => (
                          <li key={clash}>{clash}</li>
                        ))}
                      </ul>
                    </Notice>
                  </div>
                )}
                {event.status !== "cancelled" && (
                  <div className="mt-5 flex flex-wrap gap-3">
                    {event.status === "draft" && !confirming && (
                      <Button onClick={() => setConfirming(true)}>
                        <Send aria-hidden="true" className="size-4" /> Publish
                      </Button>
                    )}
                    <Button variant="secondary" onClick={() => setEditing(true)} pending={editing && !options.data}>
                      <Pencil aria-hidden="true" className="size-4" /> Change
                    </Button>
                    <Button
                      variant="ghost"
                      onClick={() =>
                        ask({
                          title: event.status === "draft" ? "Discard this draft?" : `Cancel ${event.title}?`,
                          explanation: event.status === "draft" ? "Nobody has been told about it yet." : "Everyone told about it hears it is cancelled, with your reason.",
                          confirm: event.status === "draft" ? "Discard draft" : "Cancel the event",
                          tone: "danger",
                          run: (reason) => api.cancelEvent(event.id, reason),
                        })
                      }
                    >
                      <XCircle aria-hidden="true" className="size-4" /> {event.status === "draft" ? "Discard" : "Cancel event"}
                    </Button>
                  </div>
                )}
                {confirming && (
                  <div className="mt-5">
                    <Notice
                      tone="warning"
                      title="Publish and tell everyone?"
                      action={
                        <div className="flex flex-wrap gap-3">
                          <Button onClick={publish} pending={pending}>
                            Publish now
                          </Button>
                          <Button variant="ghost" onClick={() => setConfirming(false)}>
                            Not yet
                          </Button>
                        </div>
                      }
                    >
                      {event.audience ? `${count(event.audience.students, "student")} get a notification and an email now, and a reminder the day before.` : "Everyone it concerns is told now."}
                    </Notice>
                  </div>
                )}
                {options.error && (
                  <div className="mt-4">
                    <Notice tone="error">{options.error}</Notice>
                  </div>
                )}
              </Panel>
            )}
            {manage && !event.phase_id && <MarkingPanel event={event} onChange={onChange} />}
            {manage && !event.phase_id && <AssessorsPanel event={event} onChange={onChange} reload={reload} />}
            {manage && <ReleasePanel event={event} onChange={onChange} />}
          </div>
        </div>
      )}
      {area === "staff" && !editing && !event.phase_id && event.status === "published" && (event.is_assessor || event.can_manage) && (
        <div className="mt-8">
          {new Date(event.starts_at).getTime() - openedAt > 60 * 60 * 1000 ? (
            <Notice title="Attendance and marks open an hour before the event">
              <span className="inline-flex items-center gap-1.5">
                <ClipboardCheck aria-hidden="true" className="size-4" /> The sheet appears here from {formatDateTime(new Date(new Date(event.starts_at).getTime() - 60 * 60 * 1000).toISOString())}.
              </span>
            </Notice>
          ) : (
            <EventSheet event={event} />
          )}
        </div>
      )}
    </>
  );
}

/** A student's attendance and, once released, their marks and the assessors' remarks. */
function StudentResult({ event }: { event: EventDetail }) {
  const result = event.my_result;
  if (!event.my_attendance && !event.max_marks) return null;
  return (
    <Panel title={event.max_marks ? "Your attendance and marks" : "Your attendance"}>
      <p className="text-sm text-ink">
        Attendance:{" "}
        <Pill tone={event.my_attendance === "present" ? "green" : event.my_attendance === "absent" ? "red" : event.my_attendance === "leave" ? "amber" : "slate"}>
          {event.my_attendance === "present" ? "Present" : event.my_attendance === "absent" ? "Absent" : event.my_attendance === "leave" ? "On leave" : "Not marked yet"}
        </Pill>
      </p>
      {event.max_marks && !result && <p className="mt-3 text-sm text-muted">Your marks show here when your department releases them. You get a notification.</p>}
      {result && (
        <div className="mt-4">
          {result.state === "complete" && (
            <p className="font-display text-3xl font-bold text-navy-900">
              {Number(result.total)} <span className="text-base font-semibold text-muted">/ {Number(result.max_marks)}</span>
            </p>
          )}
          {result.state === "absent" && <Notice tone="warning">You were marked absent, so this event gives you no marks. Speak to your coordinator if this is wrong.</Notice>}
          {result.state === "leave" && <Notice tone="warning">You were marked on leave, so this event gives you no marks. Speak to your coordinator if this is wrong.</Notice>}
          {result.state === "not_marked" && <Notice>Your marks are not all in yet. They show here as soon as every assessor has marked you.</Notice>}
          {result.state !== "absent" && result.state !== "leave" && (
            <ul className="mt-4 space-y-1 text-sm">
              {result.criteria.map((criterion) => (
                <li key={criterion.title} className="flex justify-between gap-3">
                  <span className="text-ink">{criterion.title}</span>
                  <span className="font-semibold text-navy-900">
                    {criterion.score !== null ? Number(criterion.score) : "–"} / {Number(criterion.max_marks)}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {result.remarks.length > 0 && (
            <div className="mt-4 space-y-2">
              {result.remarks.map((remark) => (
                <blockquote key={remark.by} className="rounded-2xl bg-surface p-3 text-sm ring-1 ring-line">
                  <p className="text-ink">{remark.text}</p>
                  <footer className="mt-1 text-xs text-muted">{remark.by}</footer>
                </blockquote>
              ))}
            </div>
          )}
          <p className="mt-3 text-xs text-muted">Released {formatDateTime(result.released_at)}. Each mark is the average of the assessors&apos; marks.</p>
        </div>
      )}
    </Panel>
  );
}

function Detail({ icon, label, children }: { icon: React.ReactNode; label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-3">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-surface text-navy-900">{icon}</span>
      <div>
        <dt className="text-xs font-semibold uppercase tracking-wider text-muted">{label}</dt>
        <dd className="mt-0.5 font-medium text-ink">{children}</dd>
      </div>
    </div>
  );
}

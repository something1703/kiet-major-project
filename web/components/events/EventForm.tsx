"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { api, errorMessage } from "@/lib/api/client";
import type { EventDetail, EventInput, EventKind, EventOptions } from "@/lib/api/types";
import { EVENT_KINDS, localValue } from "@/lib/events";
import { MarkingFields, marking } from "./EventSetup";

type Values = {
  kind: EventKind;
  title: string;
  description: string;
  department_id: string;
  programme: string;
  batch_id: string;
  phase_id: string;
  starts_at: string;
  ends_at: string;
  room_id: string;
  venue: string;
  link: string;
  notify_staff: boolean;
  reason: string;
};

function initial(event: EventDetail | null, options: EventOptions): Values {
  return {
    kind: event?.kind ?? "presentation",
    title: event?.title ?? "",
    description: event?.description ?? "",
    department_id: event ? (event.department_id === null ? "" : String(event.department_id)) : String(options.departments[0]?.id ?? ""),
    programme: event?.programme ?? "",
    batch_id: event?.batch_id ?? "",
    phase_id: event?.phase_id ?? "",
    starts_at: localValue(event?.starts_at ?? null),
    ends_at: localValue(event?.ends_at ?? null),
    room_id: event?.room_id ?? "",
    venue: event?.venue ?? "",
    link: event?.link ?? "",
    notify_staff: event?.notify_staff ?? false,
    reason: "",
  };
}

/**
 * Create or change an event (docs/plan/06). Once published, who it is for is fixed, and a change needs a reason that
 * everyone told about it will read.
 */
export function EventForm({ event, options, onSaved, onCancel }: { event: EventDetail | null; options: EventOptions; onSaved: (event: EventDetail) => void; onCancel: () => void }) {
  const [values, setValues] = useState<Values>(() => initial(event, options));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // A new event may give marks: the admin chooses the total (and criteria) now; later on the event page.
  const [marked, setMarked] = useState(false);
  const [total, setTotal] = useState("");
  const [lines, setLines] = useState<{ title: string; max_marks: string }[]>([]);
  const published = event?.status === "published";
  const department = values.department_id ? Number(values.department_id) : null;
  const batches = options.batches.filter((batch) => batch.department_id === department);
  const phases = options.phases.filter((phase) => phase.department_id === department);
  const set = (change: Partial<Values>) => setValues((current) => ({ ...current, ...change }));

  async function submit(form: React.FormEvent) {
    form.preventDefault();
    setPending(true);
    setError(null);
    const body: EventInput = {
      kind: values.kind,
      title: values.title.trim(),
      description: values.description.trim(),
      department_id: department,
      programme: values.phase_id ? null : ((values.programme || null) as EventInput["programme"]),
      batch_id: values.phase_id ? null : values.batch_id || null,
      phase_id: values.phase_id || null,
      starts_at: new Date(values.starts_at).toISOString(),
      ends_at: values.ends_at ? new Date(values.ends_at).toISOString() : null,
      room_id: values.room_id || null,
      venue: values.venue.trim(),
      link: values.link.trim() || null,
      notify_staff: values.notify_staff,
    };
    try {
      if (event) {
        // Who it is for stays as it was once published; the server refuses a change to it.
        const change: Partial<EventInput> & { reason?: string } = { ...body };
        if (published) {
          for (const key of ["department_id", "programme", "batch_id", "phase_id"] as const) delete change[key];
          change.reason = values.reason.trim();
        }
        onSaved(await api.changeEvent(event.id, change));
      } else {
        onSaved(await api.createEvent(marked && !values.phase_id ? { ...body, ...marking(total, lines) } : body));
      }
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-[1fr_2fr]">
        <Field id="event-kind" label="Kind">
          <Select id="event-kind" value={values.kind} onChange={(change) => set({ kind: change.target.value as EventKind })}>
            {Object.entries(EVENT_KINDS).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="event-title" label="Title">
          <Input id="event-title" required minLength={3} maxLength={200} value={values.title} placeholder="Semester 5 synopsis presentations" onChange={(change) => set({ title: change.target.value })} />
        </Field>
      </div>

      <fieldset className="space-y-4 rounded-2xl bg-surface p-4 ring-1 ring-line" disabled={published}>
        <legend className="px-1 text-sm font-semibold text-navy-900">Who it is for</legend>
        {published && <p className="text-sm text-muted">Fixed once published. To reach other people, cancel this event and create a new one.</p>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="event-department" label="Department">
            <Select id="event-department" value={values.department_id} onChange={(change) => set({ department_id: change.target.value, batch_id: "", phase_id: "" })}>
              {options.university && <option value="">University-wide (every department)</option>}
              {options.departments.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} · {item.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field id="event-phase" label="Assessment phase" optional hint="A presentation linked to a phase shows each team its own slot.">
            <Select id="event-phase" value={values.phase_id} onChange={(change) => set({ phase_id: change.target.value })} disabled={!department}>
              <option value="">None</option>
              {phases.map((phase) => (
                <option key={phase.id} value={phase.id}>
                  {phase.run} · {phase.name}
                </option>
              ))}
            </Select>
          </Field>
          {!values.phase_id && (
            <>
              <Field id="event-programme" label="Programme">
                <Select id="event-programme" value={values.programme} onChange={(change) => set({ programme: change.target.value })}>
                  <option value="">Major and Mini</option>
                  <option value="major">Major Project</option>
                  <option value="mini">Mini Project</option>
                </Select>
              </Field>
              <Field id="event-batch" label="Batch">
                <Select id="event-batch" value={values.batch_id} onChange={(change) => set({ batch_id: change.target.value })} disabled={!department}>
                  <option value="">Every batch</option>
                  {batches.map((batch) => (
                    <option key={batch.id} value={batch.id}>
                      {batch.name}
                    </option>
                  ))}
                </Select>
              </Field>
            </>
          )}
        </div>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" className="size-4 accent-brand-600" checked={values.notify_staff} onChange={(change) => set({ notify_staff: change.target.checked })} />
          Also tell the teams&apos; mentors{values.phase_id ? " and the phase's judges" : ""}
        </label>
      </fieldset>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="event-starts" label="Starts">
          <Input id="event-starts" type="datetime-local" required value={values.starts_at} onChange={(change) => set({ starts_at: change.target.value })} />
        </Field>
        <Field id="event-ends" label="Ends" optional>
          <Input id="event-ends" type="datetime-local" value={values.ends_at} min={values.starts_at} onChange={(change) => set({ ends_at: change.target.value })} />
        </Field>
        <Field id="event-room" label="Room" optional>
          <Select id="event-room" value={values.room_id} onChange={(change) => set({ room_id: change.target.value })}>
            <option value="">No room from the list</option>
            {options.rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="event-venue" label="Venue" optional hint="Anything the room list doesn't say: a hall, a lab, a floor.">
          <Input id="event-venue" maxLength={300} value={values.venue} placeholder="Seminar hall, Block C" onChange={(change) => set({ venue: change.target.value })} />
        </Field>
      </div>
      <Field id="event-link" label="Online link" optional hint="For an online meeting. Starts with https://">
        <Input id="event-link" type="url" pattern="https://.*" maxLength={500} value={values.link} placeholder="https://meet.google.com/…" onChange={(change) => set({ link: change.target.value })} />
      </Field>
      {!event && !values.phase_id && (
        <fieldset className="space-y-4 rounded-2xl bg-surface p-4 ring-1 ring-line">
          <legend className="px-1 text-sm font-semibold text-navy-900">Marks</legend>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" className="size-4 accent-brand-600" checked={marked} onChange={(change) => setMarked(change.target.checked)} />
            Assessors give marks at this event (you choose out of how many)
          </label>
          {marked && (
            <MarkingFields
              total={total}
              lines={lines}
              onChange={(nextTotal, nextLines) => {
                setTotal(nextTotal);
                setLines(nextLines);
              }}
            />
          )}
        </fieldset>
      )}
      <Field id="event-description" label="Details for students" optional>
        <Textarea id="event-description" rows={4} maxLength={4000} value={values.description} placeholder="What to bring, how long each team presents, the order." onChange={(change) => set({ description: change.target.value })} />
      </Field>
      {published && (
        <Field id="event-reason" label="Why it changes" hint="Everyone told about this event reads it if the time, room, venue or link changes.">
          <Textarea id="event-reason" rows={2} required minLength={10} maxLength={2000} value={values.reason} onChange={(change) => set({ reason: change.target.value })} />
        </Field>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" pending={pending}>
          {event ? "Save changes" : "Save as draft"}
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

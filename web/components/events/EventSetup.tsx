"use client";

import { Plus, Send, Trash2, UserPlus, X } from "lucide-react";
import { useState } from "react";
import { useReason } from "@/components/useReason";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { Panel } from "@/components/ui/Page";
import { Input } from "@/components/ui/form";
import { api, errorMessage } from "@/lib/api/client";
import type { EventDetail } from "@/lib/api/types";
import { useQuery } from "@/lib/use-query";

/** Who takes the event: any staff member, named per event. They mark attendance and, for a marked event, give marks. */
export function AssessorsPanel({ event, onChange, reload }: { event: EventDetail; onChange: (event: EventDetail) => void; reload: () => void }) {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const found = useQuery(search.length >= 2 ? `faculty-${search}` : null, () => api.facultyChoices(search));
  const { ask, dialog } = useReason(reload);
  const open = event.status !== "cancelled";

  async function add(personId: string) {
    setError(null);
    try {
      onChange(await api.addAssessor(event.id, personId));
      setTyped("");
      setSearch("");
    } catch (failure) {
      setError(errorMessage(failure));
    }
  }

  return (
    <Panel title="Assessors" description={event.max_marks ? "They take attendance and give marks." : "They take attendance."}>
      {dialog}
      {event.assessors.length === 0 && <p className="text-sm text-muted">Nobody yet. Add the judges or faculty who take this event.</p>}
      <ul className="space-y-2">
        {event.assessors.map((person) => (
          <li key={person.id} className="flex items-center justify-between gap-3 rounded-2xl bg-surface px-4 py-2 ring-1 ring-line">
            <span className="text-sm">
              <span className="font-semibold text-ink">{person.name}</span>
              {person.department && <span className="ml-2 text-muted">{person.department}</span>}
            </span>
            {open && (
              <Button
                size="sm"
                variant="ghost"
                aria-label={`Remove ${person.name}`}
                onClick={() =>
                  ask({
                    title: `Remove ${person.name}?`,
                    explanation: "Someone who has given marks stays: marks are never removed.",
                    confirm: "Remove",
                    tone: "danger",
                    run: (reason) => api.removeAssessor(event.id, person.id, reason),
                  })
                }
              >
                <X aria-hidden="true" className="size-4" />
              </Button>
            )}
          </li>
        ))}
      </ul>
      {open && (
        <div className="mt-4">
          <form
            className="flex items-end gap-2"
            onSubmit={(form) => {
              form.preventDefault();
              setSearch(typed.trim());
            }}
          >
            <label className="block flex-1 text-sm">
              <span className="mb-1 block font-medium text-ink">Add an assessor</span>
              <Input type="search" value={typed} placeholder="Faculty name or employee number" onChange={(change) => setTyped(change.target.value)} />
            </label>
            <Button type="submit" variant="dark" disabled={typed.trim().length < 2}>
              Find
            </Button>
          </form>
          {found.error && <Notice tone="error">{found.error}</Notice>}
          {found.data && (
            <ul className="mt-2 divide-y divide-line rounded-2xl bg-surface ring-1 ring-line">
              {found.data.length === 0 && <li className="px-4 py-3 text-sm text-muted">No active faculty member matches.</li>}
              {found.data
                .filter((person) => !event.assessors.some((a) => a.id === person.id))
                .map((person) => (
                  <li key={person.id}>
                    <button type="button" onClick={() => add(person.id)} className="flex min-h-11 w-full items-center justify-between gap-3 px-4 py-2 text-left text-sm hover:bg-white">
                      <span>
                        <span className="font-semibold text-ink">{person.name}</span>
                        {person.department && <span className="ml-2 text-muted">{person.department}</span>}
                        {person.employee_no && <span className="ml-2 text-muted">staff no. {person.employee_no}</span>}
                      </span>
                      <span className="inline-flex items-center gap-1 font-semibold text-brand-600">
                        <UserPlus aria-hidden="true" className="size-4" /> Add
                      </span>
                    </button>
                  </li>
                ))}
            </ul>
          )}
          {error && (
            <div className="mt-2">
              <Notice tone="error">{error}</Notice>
            </div>
          )}
        </div>
      )}
    </Panel>
  );
}

type Line = { title: string; max_marks: string };

/** The marks an event gives: a total the admin chooses, optionally split into criteria that add up to it. */
export function MarkingFields({ total, lines, onChange }: { total: string; lines: Line[]; onChange: (total: string, lines: Line[]) => void }) {
  const sum = lines.reduce((value, line) => value + (Number(line.max_marks) || 0), 0);
  return (
    <div className="space-y-3">
      <label className="block max-w-xs text-sm">
        <span className="mb-1 block font-medium text-ink">Total marks</span>
        <Input type="number" inputMode="decimal" min={1} max={1000} step="0.5" required value={total} placeholder="50, 80, 100…" onChange={(change) => onChange(change.target.value, lines)} />
      </label>
      <p className="text-sm text-muted">Split it into criteria if the assessors should mark parts separately; otherwise they give one mark out of the total.</p>
      {lines.map((line, index) => (
        <div key={index} className="flex items-end gap-2">
          <label className="block flex-1 text-sm">
            <span className="mb-1 block font-medium text-ink">Criterion {index + 1}</span>
            <Input required value={line.title} placeholder="Problem understanding" onChange={(change) => onChange(total, lines.map((item, i) => (i === index ? { ...item, title: change.target.value } : item)))} />
          </label>
          <label className="block w-28 text-sm">
            <span className="mb-1 block font-medium text-ink">Marks</span>
            <Input type="number" inputMode="decimal" min={0.5} step="0.5" required value={line.max_marks} onChange={(change) => onChange(total, lines.map((item, i) => (i === index ? { ...item, max_marks: change.target.value } : item)))} />
          </label>
          <Button variant="ghost" aria-label={`Remove criterion ${index + 1}`} onClick={() => onChange(total, lines.filter((_, i) => i !== index))}>
            <Trash2 aria-hidden="true" className="size-4" />
          </Button>
        </div>
      ))}
      {lines.length > 0 && Number(total) > 0 && sum !== Number(total) && (
        <Notice tone="warning">
          The criteria add up to {sum}, not {Number(total)}.
        </Notice>
      )}
      <Button variant="secondary" size="sm" onClick={() => onChange(total, [...lines, { title: "", max_marks: "" }])} disabled={lines.length >= 20}>
        <Plus aria-hidden="true" className="size-4" /> Add a criterion
      </Button>
    </div>
  );
}

export function marking(total: string, lines: Line[]) {
  return {
    max_marks: total ? Number(total) : null,
    criteria: lines.length ? lines.map((line) => ({ title: line.title.trim(), max_marks: Number(line.max_marks) })) : null,
  };
}

/** The marking scheme on the event page: shown to all, changed by managers until the first mark is given. */
export function MarkingPanel({ event, onChange }: { event: EventDetail; onChange: (event: EventDetail) => void }) {
  const [editing, setEditing] = useState(false);
  const [total, setTotal] = useState(event.max_marks ? String(Number(event.max_marks)) : "");
  const [lines, setLines] = useState<Line[]>(event.criteria.length > 1 ? event.criteria.map((c) => ({ title: c.title, max_marks: String(Number(c.max_marks)) })) : []);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(marked: boolean) {
    setPending(true);
    setError(null);
    try {
      onChange(await api.eventRubric(event.id, marked ? marking(total, lines) : { max_marks: null }));
      setEditing(false);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  if (event.phase_id) return null;
  return (
    <Panel title="Marks" description={event.max_marks ? `Out of ${Number(event.max_marks)}.` : "This event gives no marks. Make it marked to let its assessors score each student."}>
      {!editing && event.criteria.length > 0 && (
        <ul className="mb-4 space-y-1 text-sm">
          {event.criteria.map((criterion) => (
            <li key={criterion.id} className="flex justify-between gap-3">
              <span className="text-ink">{criterion.title}</span>
              <span className="font-semibold text-navy-900">{Number(criterion.max_marks)}</span>
            </li>
          ))}
        </ul>
      )}
      {editing ? (
        <form
          onSubmit={(form) => {
            form.preventDefault();
            void save(true);
          }}
          className="space-y-4"
        >
          <MarkingFields
            total={total}
            lines={lines}
            onChange={(nextTotal, nextLines) => {
              setTotal(nextTotal);
              setLines(nextLines);
            }}
          />
          {error && <Notice tone="error">{error}</Notice>}
          <div className="flex flex-wrap gap-3">
            <Button type="submit" pending={pending}>
              Save marks scheme
            </Button>
            {event.max_marks && (
              <Button variant="ghost" onClick={() => save(false)}>
                Give no marks
              </Button>
            )}
            <Button variant="ghost" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        event.status !== "cancelled" &&
        !event.marks_released_at && (
          <Button variant="secondary" size="sm" onClick={() => setEditing(true)}>
            {event.max_marks ? "Change the scheme" : "Give marks at this event"}
          </Button>
        )
      )}
      {!editing && error && <Notice tone="error">{error}</Notice>}
    </Panel>
  );
}

/** Releasing a marked event's marks: students are told and see their marks and remarks. */
export function ReleasePanel({ event, onChange }: { event: EventDetail; onChange: (event: EventDetail) => void }) {
  const [confirming, setConfirming] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!event.max_marks || event.status !== "published" || event.marks_released_at) return null;

  async function release() {
    setPending(true);
    setError(null);
    try {
      onChange(await api.releaseEventMarks(event.id));
      setConfirming(false);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <Panel title="Release marks" description="Students see their marks and the assessors' remarks only after release. Later changes need a reason.">
      {confirming ? (
        <Notice
          tone="warning"
          title="Release the marks now?"
          action={
            <div className="flex flex-wrap gap-3">
              <Button onClick={release} pending={pending}>
                Release
              </Button>
              <Button variant="ghost" onClick={() => setConfirming(false)}>
                Not yet
              </Button>
            </div>
          }
        >
          Every student on the roster is told. Students without all their marks see &quot;not marked yet&quot; until the assessors finish.
        </Notice>
      ) : (
        <Button onClick={() => setConfirming(true)}>
          <Send aria-hidden="true" className="size-4" /> Release marks to students
        </Button>
      )}
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
    </Panel>
  );
}

"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { PhaseItem, SlotItem } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES } from "@/lib/bank";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const PHASES = {
  major: [
    ["major_s5", "Semester 5 review"],
    ["major_s6", "Semester 6 review"],
    ["major_s7", "Semester 7 review"],
    ["major_s8", "Semester 8 final"],
  ],
  mini: [
    ["mini_ca1", "Mini Project CA1"],
    ["mini_ca2", "Mini Project CA2"],
  ],
} as const;
const SLOT_KINDS = {
  synopsis: "Synopsis (PDF or Word)",
  report: "Report",
  presentation: "Presentation",
  code: "Code repository",
  demo_video: "Demo video",
  moodle_link: "Moodle link",
  outcome_evidence: "Outcome evidence",
  other: "Other",
};
const TYPES = ["pdf", "doc", "docx", "pptx", "xlsx", "zip", "png", "jpg"];
/** A synopsis is a document: PDF or Word only, never photos of pages. */
const SYNOPSIS_TYPES = ["pdf", "doc", "docx"];

/** Phases and submission slots (Phase 3 steps 1 and 5): what each batch submits, by when. */
export default function PhasesPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Phases />
      </AppShell>
    </SignedIn>
  );
}

function Phases() {
  const me = useMe();
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
  const runs = useQuery("programme-runs", () => api.programmeRuns());
  const [runId, setRunId] = useState("");
  const run = runs.data?.find((item) => item.id === runId);
  const phases = useQuery(runId ? `phases-${runId}` : null, () => api.phases(runId));
  const [error, setError] = useState<string | null>(null);
  const missing = run ? PHASES[run.programme].filter(([code]) => !phases.data?.some((phase) => phase.code === code)) : [];
  return (
    <>
      <PageHeader eyebrow="Settings" title="Phases and submissions" description="Each programme run has its phases; each phase lists what teams submit and by when." />
      <Field id="phase-run" label="Programme run" className="mb-6 max-w-md">
        <Select id="phase-run" value={runId} onChange={(event) => setRunId(event.target.value)}>
          <option value="">Choose</option>
          {runs.data?.map((item) => (
            <option key={item.id} value={item.id}>
              {item.batch} · {PROGRAMMES[item.programme]}
            </option>
          ))}
        </Select>
      </Field>
      {error && <Notice tone="error">{error}</Notice>}
      {phases.loading && !phases.data && <Loading />}
      {run && phases.data && (
        <div className="space-y-6">
          {phases.data.length === 0 && <EmptyState title="No phases yet">{superAdmin ? "Add the phases this run has below." : "A super admin adds them."}</EmptyState>}
          {phases.data.map((phase) => (
            <PhasePanel key={phase.id} phase={phase} />
          ))}
          {superAdmin && missing.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {missing.map(([code, name]) => (
                <Button
                  key={code}
                  variant="secondary"
                  onClick={async () => {
                    setError(null);
                    try {
                      await api.createPhase(run.id, code);
                      phases.reload();
                    } catch (failure) {
                      setError(errorMessage(failure));
                    }
                  }}
                >
                  <Plus aria-hidden="true" className="size-4" /> {name}
                </Button>
              ))}
            </div>
          )}
        </div>
      )}
    </>
  );
}

function PhasePanel({ phase }: { phase: PhaseItem }) {
  const slots = useQuery(`slots-${phase.id}`, () => api.slots(phase.id));
  const [editing, setEditing] = useState<SlotItem | "new" | null>(null);
  return (
    <Panel
      title={phase.name}
      id={`phase-${phase.id}`}
      actions={
        <span className="flex items-center gap-2">
          <Pill>{phase.state}</Pill>
          {!editing && (
            <Button size="sm" variant="secondary" onClick={() => setEditing("new")}>
              <Plus aria-hidden="true" className="size-4" /> Add slot
            </Button>
          )}
        </span>
      }
    >
      {slots.error && <Notice tone="error">{slots.error}</Notice>}
      {slots.data && slots.data.length === 0 && !editing && <p className="text-sm text-muted">No submissions asked for yet.</p>}
      <ul className="divide-y divide-line">
        {slots.data?.map((slot) => (
          <li key={slot.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <span className="text-sm">
              <span className="font-semibold text-ink">{slot.title}</span>
              <span className="ml-2 text-muted">
                {SLOT_KINDS[slot.kind as keyof typeof SLOT_KINDS]} · {slot.accepts === "url" ? "link" : slot.accepts === "both" ? "file or link" : (slot.allowed_types.length ? slot.allowed_types : TYPES).join(", ")}
                {slot.due_at ? ` · due ${formatDateTime(slot.due_at)}` : ""}
                {!slot.late_allowed && " · no late work"}
              </span>
            </span>
            <Button size="sm" variant="ghost" onClick={() => setEditing(slot)}>
              Edit
            </Button>
          </li>
        ))}
      </ul>
      {editing && (
        <SlotForm
          key={editing === "new" ? "new" : editing.id}
          phase={phase}
          slot={editing === "new" ? null : editing}
          onDone={() => {
            setEditing(null);
            slots.reload();
          }}
          onCancel={() => setEditing(null)}
        />
      )}
    </Panel>
  );
}

function localValue(iso: string | null) {
  if (!iso) return "";
  const date = new Date(iso);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

function SlotForm({ phase, slot, onDone, onCancel }: { phase: PhaseItem; slot: SlotItem | null; onDone: () => void; onCancel: () => void }) {
  const [values, setValues] = useState({
    kind: slot?.kind ?? "report",
    title: slot?.title ?? "",
    instructions: slot?.instructions ?? "",
    required: slot?.required ?? true,
    accepts: slot?.accepts ?? "file",
    allowed_types: slot?.allowed_types ?? ["pdf"],
    due_at: localValue(slot?.due_at ?? null),
    late_allowed: slot?.late_allowed ?? true,
  });
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (next: Partial<typeof values>) => setValues((current) => ({ ...current, ...next }));

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    const body = { ...values, title: values.title.trim(), due_at: values.due_at ? new Date(values.due_at).toISOString() : null };
    try {
      if (slot) await api.changeSlot(phase.id, slot.id, { ...body, reason: reason.trim() });
      else await api.createSlot(phase.id, body);
      onDone();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={save} className="mt-4 space-y-4 rounded-2xl bg-surface p-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field id="slot-kind" label="Kind">
          <Select
            id="slot-kind"
            value={values.kind}
            onChange={(event) =>
              set(
                event.target.value === "synopsis"
                  ? { kind: "synopsis", accepts: "file", allowed_types: SYNOPSIS_TYPES, title: values.title || "Synopsis" }
                  : { kind: event.target.value, accepts: ["code", "moodle_link", "demo_video"].includes(event.target.value) ? "url" : values.accepts },
              )
            }
          >
            {Object.entries(SLOT_KINDS).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="slot-title" label="Title">
          <Input id="slot-title" required minLength={2} value={values.title} onChange={(event) => set({ title: event.target.value })} placeholder="Final report" />
        </Field>
        <Field id="slot-accepts" label="Teams submit">
          <Select id="slot-accepts" value={values.accepts} onChange={(event) => set({ accepts: event.target.value as typeof values.accepts })}>
            <option value="file">A file</option>
            <option value="url">A link</option>
            <option value="both">A file or a link</option>
          </Select>
        </Field>
        <Field id="slot-due" label="Due" optional>
          <Input id="slot-due" type="datetime-local" value={values.due_at} onChange={(event) => set({ due_at: event.target.value })} />
        </Field>
      </div>
      {values.accepts !== "url" && (
        <fieldset>
          <legend className="mb-1 text-sm font-semibold text-navy-900">File types</legend>
          <div className="flex flex-wrap gap-x-5">
            {(values.kind === "synopsis" ? SYNOPSIS_TYPES : TYPES).map((type) => (
              <label key={type} className="flex min-h-11 items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-5 accent-brand-600"
                  checked={values.allowed_types.includes(type)}
                  onChange={(event) => set({ allowed_types: event.target.checked ? [...values.allowed_types, type] : values.allowed_types.filter((item) => item !== type) })}
                />
                {type}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <Field id="slot-instructions" label="Instructions" optional>
        <Textarea id="slot-instructions" className="min-h-20" value={values.instructions} onChange={(event) => set({ instructions: event.target.value })} />
      </Field>
      <div className="flex flex-wrap gap-x-6">
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="size-5 accent-brand-600" checked={values.required} onChange={(event) => set({ required: event.target.checked })} />
          Required
        </label>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="size-5 accent-brand-600" checked={values.late_allowed} onChange={(event) => set({ late_allowed: event.target.checked })} />
          Accept late work (marked late)
        </label>
      </div>
      {slot && (
        <Field id="slot-reason" label="Why it changes" hint="Teams may already be working to it. At least 10 characters.">
          <Input id="slot-reason" required minLength={10} value={reason} onChange={(event) => setReason(event.target.value)} aria-describedby="slot-reason-hint" />
        </Field>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex gap-3">
        <Button type="submit" pending={pending}>
          {slot ? "Save changes" : "Add slot"}
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";
import { BellRing, Clock, Download, Eye, EyeOff, Megaphone, Plus, Search, Shuffle, UserRound, UserX, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { useReason } from "@/components/useReason";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { MarkingProgress, PhasePlan } from "@/lib/api/types";
import { formatDateTime, groupName, groupRange } from "@/lib/format";
import { GroupName } from "@/components/GroupName";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES } from "@/lib/bank";
import { useQuery } from "@/lib/use-query";

const STATE_TONE = { draft: "slate", open: "green", closed: "navy", published: "sky" } as const;

/** Keeps the choice in the address (?run=&phase=&view=), so Back from a team returns to the same review and tab. */
function remember(values: Record<string, string>) {
  const url = new URL(window.location.href);
  for (const [name, value] of Object.entries(values)) {
    if (value) url.searchParams.set(name, value);
    else url.searchParams.delete(name);
  }
  window.history.replaceState(null, "", url);
}

/** Running an assessment (Phase 4 steps 1-3 and 7): rubric, state, panels and slots, marking progress, publishing. */
export default function AssessmentPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Assessment />
      </AppShell>
    </SignedIn>
  );
}

function Assessment() {
  const runs = useQuery("programme-runs", () => api.programmeRuns());
  // "?run=…&phase=…" (from Events and elsewhere) opens that review directly.
  const [runId, setRunId] = useState(() => (typeof window === "undefined" ? "" : (new URLSearchParams(window.location.search).get("run") ?? "")));
  const [phaseId, setPhaseId] = useState(() => (typeof window === "undefined" ? "" : (new URLSearchParams(window.location.search).get("phase") ?? "")));
  const phases = useQuery(runId ? `phases-${runId}` : null, () => api.phases(runId));
  return (
    <>
      <PageHeader eyebrow="Assessment" title="Phases and marking" description="Set the rubric, plan panels and slots, open marking, follow progress and publish." />
      <div className="mb-6 grid max-w-3xl gap-4 sm:grid-cols-2">
        <Field id="as-run" label="Programme run">
          <Select
            id="as-run"
            value={runId}
            onChange={(event) => {
              setRunId(event.target.value);
              setPhaseId("");
              remember({ run: event.target.value, phase: "", view: "" });
            }}
          >
            <option value="">Choose</option>
            {runs.data?.map((run) => (
              <option key={run.id} value={run.id}>
                {run.batch} · {PROGRAMMES[run.programme]}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="as-phase" label="Phase">
          <Select
            id="as-phase"
            value={phaseId}
            disabled={!phases.data}
            onChange={(event) => {
              setPhaseId(event.target.value);
              remember({ phase: event.target.value, view: "" });
            }}
          >
            <option value="">{phases.data?.length === 0 ? "No phases yet (add them under Phases and submissions)" : "Choose"}</option>
            {phases.data?.map((phase) => (
              <option key={phase.id} value={phase.id}>
                {phase.name} ({phase.state})
              </option>
            ))}
          </Select>
        </Field>
      </div>
      {phaseId && runId && <PhaseView key={phaseId} phaseId={phaseId} runId={runId} />}
    </>
  );
}

type PhaseTab = "setup" | "marking";

function PhaseView({ phaseId, runId }: { phaseId: string; runId: string }) {
  const me = useMe();
  // "?view=marking" (from Events) opens marking and results directly.
  const [tab, setTab] = useState<PhaseTab>(() =>
    typeof window !== "undefined" && new URLSearchParams(window.location.search).get("view") === "marking" ? "marking" : "setup",
  );
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
  // attendance.notify: who may email absent students, their guides and the dean (the server checks the department).
  const canEmailAbsent = me.person.roles.some((role) => ["super_admin", "dept_admin", "project_coordinator"].includes(role.role));
  // marking.remind: who may remind the judges and guides who still have marks to give (12 Dec 2026).
  const canRemind = me.person.roles.some((role) => ["super_admin", "dean", "dept_admin", "project_coordinator"].includes(role.role));
  const plan = useQuery(`plan-${phaseId}`, () => api.phasePlan(phaseId));
  const [error, setError] = useState<string | null>(null);
  const { ask, dialog } = useReason(plan.reload);
  if (plan.error) return <Notice tone="error">{plan.error}</Notice>;
  if (!plan.data) return <Loading />;
  const p = plan.data;
  const act = async (run: () => Promise<PhasePlan>) => {
    setError(null);
    try {
      plan.setData(await run());
    } catch (failure) {
      setError(errorMessage(failure));
    }
  };
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <Pill tone={STATE_TONE[p.phase.state]}>{p.phase.state}</Pill>
        {p.phase.state === "published" ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-sm font-semibold text-sky-800">
            <Eye aria-hidden="true" className="size-4" /> Marks visible to students
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-navy-900 px-3 py-1 text-sm font-semibold text-white">
            <EyeOff aria-hidden="true" className="size-4" /> Marks hidden from students
          </span>
        )}
        {p.phase.state === "draft" || p.phase.state === "closed" ? (
          <Button onClick={() => void act(() => api.phaseState(phaseId, "open"))}>Open marking</Button>
        ) : null}
        {p.phase.state === "open" && (
          <Button variant="secondary" onClick={() => void act(() => api.phaseState(phaseId, "close"))}>
            Close marking
          </Button>
        )}
        {superAdmin && (p.phase.state === "closed" || p.phase.state === "published") && (
          <Button
            variant="ghost"
            onClick={() =>
              ask({ title: "Reopen marking?", explanation: "Marks become editable again; a republish will be needed.", confirm: "Reopen", run: (reason) => api.phaseState(phaseId, "reopen", reason) })
            }
          >
            Reopen
          </Button>
        )}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      <nav aria-label="This review" className="overflow-x-auto">
        <ul className="flex min-w-max gap-1 border-b border-line">
          {(
            [
              { key: "setup", label: "Set up", detail: "rubric, panels, judges" },
              { key: "marking", label: "Marking and results", detail: "progress, downloads, publish" },
            ] as { key: PhaseTab; label: string; detail: string }[]
          ).map((item) => (
            <li key={item.key}>
              <button
                type="button"
                aria-current={tab === item.key ? "page" : undefined}
                onClick={() => {
                  setTab(item.key);
                  remember({ view: item.key === "marking" ? "marking" : "" });
                }}
                className={`-mb-px inline-flex min-h-11 items-end gap-2 border-b-2 px-3 pb-3 text-sm font-semibold transition-colors ${tab === item.key ? "border-brand-500 text-ink" : "border-transparent text-muted hover:text-ink"}`}
              >
                {item.label} <span className="hidden font-normal text-muted sm:inline">· {item.detail}</span>
              </button>
            </li>
          ))}
        </ul>
      </nav>
      {tab === "marking" && (
        <>
          <Progress
            phaseId={phaseId}
            state={p.phase.state}
            canCorrect={superAdmin && p.phase.state !== "draft"}
            panels={p.panels.map((panel) => panel.name)}
            reminders={p.phase.state !== "draft" && p.phase.state !== "published" ? { runId, absent: canEmailAbsent, marking: canRemind } : null}
          />
          <Notice tone="info" title="Who sees marks">
            Students see nothing of this phase until a super admin closes marking and publishes it. To hide published marks again, use
            Reopen (with a reason): students stop seeing them until you publish again.
          </Notice>
          {superAdmin && p.phase.state === "closed" && <Publish phaseId={phaseId} name={p.phase.name} onDone={plan.reload} />}
        </>
      )}
      {tab === "setup" && (
        <>
      {p.conflicts.length > 0 && (
        <Notice tone="warning" title="Conflicts">
          <ul className="list-disc pl-5">
            {p.conflicts.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </Notice>
      )}
      {(p.clashes ?? []).length > 0 && (
        <Notice tone="warning" title="Clashes in time">
          <p>Panels or events that overlap in the same room or with the same judge. Slot lengths are estimated, so check these before the day.</p>
          <ul className="mt-1 list-disc pl-5">
            {(p.clashes ?? []).map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </Notice>
      )}
      <Panel
        title="Rubric"
        id="rubric"
        description={p.locked ? "Marks exist, so the rubric is locked." : "From the department's template. It locks as soon as anyone marks."}
        actions={
          superAdmin &&
          !p.locked && (
            <Button size="sm" variant="secondary" onClick={() => void act(() => api.applyRubric(phaseId))}>
              {p.rubric.length ? "Reset from template" : "Set up from template"}
            </Button>
          )
        }
      >
        {p.rubric.length === 0 ? (
          <p className="text-sm text-muted">No rubric yet.</p>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {p.rubric.map((component) => (
              <div key={component.id} className="rounded-2xl bg-surface p-4">
                <p className="font-semibold text-navy-900">
                  {component.name} · {Number(component.max_marks)} <span className="text-xs font-normal text-muted">({component.assessor_kind})</span>
                </p>
                <ul className="mt-2 space-y-1 text-sm">
                  {component.criteria.map((criterion) => (
                    <li key={criterion.id} className="flex justify-between gap-3">
                      <span>{criterion.title}</span>
                      <span className="tabular text-muted">{Number(criterion.max_marks)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </Panel>
      {p.can_guide && p.rubric.length > 0 && <Guidance plan={p} phaseId={phaseId} onChange={plan.setData} />}
      <Panels plan={p} phaseId={phaseId} runId={runId} onChange={plan.setData} />
        </>
      )}
      {dialog}
    </div>
  );
}

function Panels({ plan, phaseId, runId, onChange }: { plan: PhasePlan; phaseId: string; runId: string; onChange: (plan: PhasePlan) => void }) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const teams = useQuery(`run-teams-${runId}`, () => api.teams({ run: runId, limit: 200 }));
  const placed = new Set(plan.panels.flatMap((p) => p.slots.map((s) => s.team_id)));
  const act = async (run: () => Promise<PhasePlan>) => {
    setError(null);
    try {
      onChange(await run());
    } catch (failure) {
      setError(errorMessage(failure));
    }
  };
  return (
    <Panel
      title="Panels and slots"
      id="panels"
      actions={
        plan.panels.length > 0 && (
          <Button
            size="sm"
            variant="secondary"
            onClick={async () => {
              setError(null);
              try {
                const result = await api.autoFill(phaseId);
                onChange(result.plan);
                setMessage(`Placed ${Object.values(result.added).flat().length} teams evenly.`);
              } catch (failure) {
                setError(errorMessage(failure));
              }
            }}
          >
            <Shuffle aria-hidden="true" className="size-4" /> Auto-fill
          </Button>
        )
      }
    >
      <div className="space-y-4">
        {message && <Notice tone="success">{message}</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
        {plan.panels.length === 0 && <EmptyState title="No panels yet">Add a panel, its judges, then its teams.</EmptyState>}
        {plan.panels.map((panel) => (
          <div key={panel.id} className="rounded-2xl bg-surface p-4">
            <p className="font-semibold text-navy-900">
              {panel.name}
              {panel.slots.length > 0 && <span className="ml-2 font-bold text-brand-700">{groupRange(panel.slots.map((s) => s.code))}</span>}
              {panel.room && <span className="ml-2 text-sm font-normal text-muted">{panel.room}</span>}
            </p>
            <Judges panel={panel} onChange={onChange} />
            <MarkingTime panel={panel} onChange={onChange} />
            <p className="mt-4 text-xs font-semibold uppercase tracking-wider text-muted">Groups ({panel.slots.length})</p>
            <ol className="mt-2 divide-y divide-line rounded-xl bg-white text-sm ring-1 ring-line">
              {panel.slots.map((slot) => (
                <li key={slot.team_id} className="flex items-start gap-3 px-3 py-2">
                  <span className="min-w-0 flex-1">
                    <GroupName code={slot.code} /> <span className="block text-muted">{slot.title}</span>
                  </span>
                  <button
                    type="button"
                    className="inline-flex min-h-8 shrink-0 items-center gap-1 rounded-full px-2 text-xs font-semibold text-muted hover:bg-red-50 hover:text-red-700"
                    aria-label={`Take ${groupName(slot.code)} off ${panel.name}`}
                    onClick={() => {
                      if (!window.confirm(`Take ${groupName(slot.code)} (${slot.code}) off ${panel.name}? Its judges stop seeing it. Marks already given are kept.`)) return;
                      void act(() =>
                        api.setSlots(
                          panel.id,
                          panel.slots.filter((s) => s.team_id !== slot.team_id).map((s) => ({ team_id: s.team_id, starts_at: s.starts_at })),
                        ),
                      );
                    }}
                  >
                    <X aria-hidden="true" className="size-3.5" /> Remove
                  </button>
                </li>
              ))}
              {panel.slots.length === 0 && <li className="px-3 py-2 text-muted">No teams yet.</li>}
            </ol>
            <div className="mt-2 flex flex-wrap items-end gap-2">
              <Field id={`add-team-${panel.id}`} label="Add a group">
                <Select
                  id={`add-team-${panel.id}`}
                  value=""
                  onChange={(event) =>
                    event.target.value &&
                    void act(() => api.setSlots(panel.id, [...panel.slots.map((s) => ({ team_id: s.team_id, starts_at: s.starts_at })), { team_id: event.target.value }]))
                  }
                >
                  <option value="">Choose</option>
                  {teams.data?.items
                    .filter((t) => !placed.has(t.id))
                    .map((t) => (
                      <option key={t.id} value={t.id}>
                        {groupName(t.code)} ({t.code}) {t.title ? `· ${t.title}` : ""}
                      </option>
                    ))}
                </Select>
              </Field>
            </div>
          </div>
        ))}
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            void act(() => api.createPanel(phaseId, { name: name.trim() })).then(() => setName(""));
          }}
        >
          <Field id="panel-name" label="New panel">
            <Input id="panel-name" required value={name} onChange={(event) => setName(event.target.value)} placeholder="Panel A · LT-2" />
          </Field>
          <Button type="submit" variant="secondary" disabled={!name.trim()}>
            <Plus aria-hidden="true" className="size-4" /> Add panel
          </Button>
        </form>
      </div>
    </Panel>
  );
}

type PlanPanel = PhasePlan["panels"][number];

/**
 * Instructions to the people marking (marking.guide): to everyone marking the phase (with advised marks per part), or to
 * one panel's judges. They are told at once (notification) and see it on their panel page and on every team they mark.
 */
function Guidance({ plan, phaseId, onChange }: { plan: PhasePlan; phaseId: string; onChange: (plan: PhasePlan) => void }) {
  const [target, setTarget] = useState("everyone");
  const [done, setDone] = useState<string | null>(null);
  const panelNotes = plan.panels.filter((panel) => panel.marking_note);
  const advised = plan.rubric.filter((c) => c.criteria.some((k) => k.advised_min != null || k.advised_max != null));
  return (
    <Panel
      title="Instructions for the people marking"
      id="guidance"
      description="Judges and supervisors get a notification and see these on their panel page and at the top of every team they mark. Advised marks are advice: a mark outside them is still saved, and the judge sees a reminder."
    >
      <div className="space-y-5">
        {(plan.phase.marking_note || panelNotes.length > 0 || advised.length > 0) && (
          <div className="rounded-2xl bg-brand-50 p-4 ring-1 ring-brand-100">
            <p className="text-xs font-semibold uppercase tracking-wider text-brand-700">Sent now</p>
            <ul className="mt-2 space-y-2 text-sm">
              {plan.phase.marking_note && (
                <li>
                  <span className="font-semibold text-navy-900">Everyone: </span>
                  <span className="whitespace-pre-line">{plan.phase.marking_note}</span>
                </li>
              )}
              {advised.map((c) => (
                <li key={c.id}>
                  <span className="font-semibold text-navy-900">{c.name}: </span>
                  {advisedText(c.criteria[0])} for each criterion
                </li>
              ))}
              {panelNotes.map((panel) => (
                <li key={panel.id}>
                  <span className="font-semibold text-navy-900">{panel.name} only: </span>
                  <span className="whitespace-pre-line">{panel.marking_note}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        <Field id="guidance-to" label="Send to">
          <Select
            id="guidance-to"
            value={target}
            onChange={(event) => {
              setTarget(event.target.value);
              setDone(null);
            }}
          >
            <option value="everyone">Everyone marking {plan.phase.name}</option>
            {plan.panels.map((panel) => (
              <option key={panel.id} value={panel.id}>
                {[panel.name, groupRange(panel.slots.map((s) => s.code)), panel.room].filter(Boolean).join(" · ")} only ({panel.judges.length} judges)
              </option>
            ))}
          </Select>
        </Field>
        <GuidanceForm
          key={target}
          plan={plan}
          phaseId={phaseId}
          panel={plan.panels.find((panel) => panel.id === target) ?? null}
          onSaved={(next, message) => {
            onChange(next);
            setDone(message);
          }}
        />
        {done && <Notice tone="success">{done}</Notice>}
      </div>
    </Panel>
  );
}

function advisedText(criterion: { advised_min?: string | null; advised_max?: string | null; max_marks: string }): string {
  const low = criterion.advised_min != null ? Number(criterion.advised_min) : null;
  const high = criterion.advised_max != null ? Number(criterion.advised_max) : null;
  if (low !== null && high !== null) return `advised ${low} to ${high} out of ${Number(criterion.max_marks)}`;
  if (low !== null) return `advised at least ${low} out of ${Number(criterion.max_marks)}`;
  if (high !== null) return `advised at most ${high} out of ${Number(criterion.max_marks)}`;
  return "no advised marks";
}

function GuidanceForm({
  plan,
  phaseId,
  panel,
  onSaved,
}: {
  plan: PhasePlan;
  phaseId: string;
  panel: PlanPanel | null;
  onSaved: (plan: PhasePlan, message: string) => void;
}) {
  const parts = plan.rubric.filter((c) => c.criteria.length > 0);
  const [note, setNote] = useState((panel ? panel.marking_note : plan.phase.marking_note) ?? "");
  const [ranges, setRanges] = useState<Record<string, { min: string; max: string }>>(() =>
    Object.fromEntries(
      parts.map((c) => [c.id, { min: c.criteria[0].advised_min != null ? String(Number(c.criteria[0].advised_min)) : "", max: c.criteria[0].advised_max != null ? String(Number(c.criteria[0].advised_max)) : "" }]),
    ),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const who = panel ? `${panel.name}'s ${panel.judges.length} judges were` : "Everyone marking this phase was";

  async function save(clear = false) {
    setBusy(true);
    setError(null);
    try {
      if (panel) {
        const next = await api.panelMarkingNote(panel.id, clear ? null : note.trim() || null);
        onSaved(next, clear || !note.trim() ? `Removed the instructions for ${panel.name}.` : `Saved. ${who} told.`);
      } else {
        const next = await api.markingGuidance(phaseId, {
          note: note.trim() || null,
          ranges: parts.map((c) => ({ component_id: c.id, min: ranges[c.id]?.min.trim() || null, max: ranges[c.id]?.max.trim() || null })),
        });
        onSaved(next, `Saved. ${who} told.`);
      }
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <Field
        id="guidance-note"
        label={panel ? `Instructions for ${panel.name} only` : "Instructions for everyone"}
        hint="Plain words, for example: Most teams should get 60 to 80 percent. Explain any mark below 2 in the remark."
      >
        <Textarea id="guidance-note" className="min-h-28" maxLength={4000} value={note} onChange={(event) => setNote(event.target.value)} aria-describedby="guidance-note-hint" />
      </Field>
      {!panel && (
        <fieldset className="space-y-3">
          <legend className="text-sm font-semibold text-navy-900">Advised marks for each criterion (optional)</legend>
          {parts.map((c) => {
            const top = Math.min(...c.criteria.map((k) => Number(k.max_marks)));
            return (
              <div key={c.id} className="flex flex-wrap items-end gap-3 rounded-2xl bg-surface p-3">
                <p className="min-w-40 flex-1 text-sm">
                  <span className="font-semibold text-navy-900">{c.name}</span>
                  <span className="block text-xs text-muted">
                    {c.criteria.length} criteria, each out of {top}
                  </span>
                </p>
                {(["min", "max"] as const).map((end) => (
                  <label key={end} className="text-xs font-semibold text-muted">
                    {end === "min" ? "Lowest" : "Highest"}
                    <Input
                      inputMode="decimal"
                      className="mt-1 w-24 text-center"
                      placeholder="–"
                      value={ranges[c.id]?.[end] ?? ""}
                      onChange={(event) => setRanges((r) => ({ ...r, [c.id]: { ...(r[c.id] ?? { min: "", max: "" }), [end]: event.target.value } }))}
                    />
                  </label>
                ))}
              </div>
            );
          })}
        </fieldset>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex flex-wrap gap-3">
        <Button pending={busy} onClick={() => void save()}>
          <Megaphone aria-hidden="true" className="size-4" />
          Save and tell {panel ? "the panel" : "everyone"}
        </Button>
        {panel?.marking_note && (
          <Button variant="ghost" disabled={busy} onClick={() => void save(true)}>
            Remove these instructions
          </Button>
        )}
      </div>
    </div>
  );
}

/** `minutes` after the later of now, the judge's extra time and the panel's closing time (called from click handlers). */
function minutesAfter(minutes: number, extra: string | null | undefined, deadline: string | null): string {
  const base = Math.max(Date.now(), extra ? new Date(extra).getTime() : 0, deadline ? new Date(deadline).getTime() : 0);
  return new Date(base + minutes * 60_000).toISOString();
}

/** When the panel's judges stop marking, and more time for one judge. Every change asks for a reason and is logged. */
function MarkingTime({ panel, onChange }: { panel: PlanPanel; onChange: (plan: PhasePlan) => void }) {
  const [closes, setCloses] = useState("");
  const { ask, dialog } = useReason(() => undefined);
  const deadline = panel.marks_close_at ?? null;
  const later = (minutes: number, from: string | null | undefined) => minutesAfter(minutes, from, deadline);
  return (
    <div className="mt-3 rounded-xl bg-white p-3 ring-1 ring-line">
      <p className="flex items-center gap-2 text-sm font-semibold text-navy-900">
        <Clock aria-hidden="true" className="size-4 text-brand-500" />
        Marking time: {deadline ? <span>judges mark until {formatDateTime(deadline)}</span> : <span className="font-normal text-muted">while the phase is open (no limit set)</span>}
      </p>
      <div className="mt-2 flex flex-wrap items-end gap-2">
        <Field id={`closes-${panel.id}`} label="Judges mark until">
          <Input id={`closes-${panel.id}`} type="datetime-local" value={closes} onChange={(event) => setCloses(event.target.value)} />
        </Field>
        <Button
          size="sm"
          variant="secondary"
          disabled={!closes}
          onClick={() =>
            ask({
              title: `Set ${panel.name}'s marking time?`,
              explanation: `Its judges can mark, take attendance and write remarks until ${formatDateTime(new Date(closes).toISOString())}. Judges you give more time keep it.`,
              confirm: "Set time",
              run: async (reason) => onChange(await api.panelMarkingTime(panel.id, new Date(closes).toISOString(), reason)),
            })
          }
        >
          Set time
        </Button>
        {deadline && (
          <Button
            size="sm"
            variant="ghost"
            onClick={() =>
              ask({
                title: `Remove ${panel.name}'s time limit?`,
                explanation: "Its judges can then mark for as long as the phase is open.",
                confirm: "Remove limit",
                run: async (reason) => onChange(await api.panelMarkingTime(panel.id, null, reason)),
              })
            }
          >
            Remove limit
          </Button>
        )}
      </div>
      {panel.judges.length > 0 && (
        <ul className="mt-3 space-y-2 text-sm">
          {panel.judges.map((judge) => (
            <li key={judge.id} className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">{judge.name}</span>
              <span className="text-muted">
                {judge.marks_until ? `extra time until ${formatDateTime(judge.marks_until)}` : deadline ? "no extra time" : ""}
              </span>
              {[15, 30].map((minutes) => (
                <Button
                  key={minutes}
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    ask({
                      title: `Give ${judge.name} ${minutes} more minutes?`,
                      explanation: `They can mark ${panel.name}'s teams until ${formatDateTime(later(minutes, judge.marks_until))}. They get a notification.`,
                      confirm: "Give more time",
                      run: async (reason) => onChange(await api.judgeMarkingTime(panel.id, judge.id, later(minutes, judge.marks_until), reason)),
                    })
                  }
                >
                  <Plus aria-hidden="true" className="size-3.5" /> {minutes} min
                </Button>
              ))}
              {judge.marks_until && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    ask({
                      title: `Take ${judge.name}'s extra time away?`,
                      explanation: "They are back on the panel's marking time.",
                      confirm: "Take away",
                      run: async (reason) => onChange(await api.judgeMarkingTime(panel.id, judge.id, null, reason)),
                    })
                  }
                >
                  Remove extra time
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {dialog}
    </div>
  );
}

/** The panel's judges as cards (remove with a reason) and a search that adds one and then clears itself. */
function Judges({ panel, onChange }: { panel: PlanPanel; onChange: (plan: PhasePlan) => void }) {
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const search = typed.trim();
  const found = useQuery(search.length >= 2 ? `faculty-${search}` : null, () => api.facultyChoices(search));
  const { ask, dialog } = useReason(() => undefined);
  const onPanel = new Set(panel.judges.map((j) => j.id));
  const choices = (found.data ?? []).filter((person) => !onPanel.has(person.id));
  const add = async (personId: string, name: string) => {
    setBusy(true);
    setError(null);
    setAdded(null);
    try {
      onChange(await api.addJudge(panel.id, personId, panel.judges.length === 0));
      setTyped("");
      setAdded(`${name} added to ${panel.name}.`);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mt-3">
      <p className="text-xs font-semibold uppercase tracking-wider text-muted">Judges ({panel.judges.length})</p>
      <ul className="mt-2 flex flex-wrap gap-2">
        {panel.judges.map((judge) => (
          <li key={judge.id} className="inline-flex items-center gap-2 rounded-full bg-white py-1 pr-1 pl-3 text-sm ring-1 ring-line">
            <UserRound aria-hidden="true" className="size-4 text-brand-500" />
            <span className="font-semibold text-navy-900">{judge.name}</span>
            {judge.is_chair && <Pill tone="navy">Chair</Pill>}
            <button
              type="button"
              aria-label={`Remove ${judge.name} from ${panel.name}`}
              className="inline-flex size-8 items-center justify-center rounded-full text-muted hover:bg-red-50 hover:text-red-700"
              onClick={() =>
                ask({
                  title: `Remove ${judge.name} from ${panel.name}?`,
                  explanation: "They stop seeing this panel's teams. Marks they already gave are kept and still count.",
                  confirm: "Remove judge",
                  tone: "danger",
                  run: async (reason) => onChange(await api.removeJudge(panel.id, judge.id, reason)),
                })
              }
            >
              <X aria-hidden="true" className="size-4" />
            </button>
          </li>
        ))}
        {panel.judges.length === 0 && <li className="text-sm text-muted">No judges yet. The first one you add is the chair.</li>}
      </ul>
      <div className="mt-3 max-w-md">
        <Field id={`judge-search-${panel.id}`} label="Add a judge" hint="Type at least 2 letters of their name, then pick them from the list.">
          <div className="relative">
            <Search aria-hidden="true" className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
            <Input
              id={`judge-search-${panel.id}`}
              type="search"
              autoComplete="off"
              className="pl-9"
              value={typed}
              placeholder="Faculty name"
              onChange={(event) => {
                setTyped(event.target.value);
                setAdded(null);
                setError(null);
              }}
              onKeyDown={(event) => {
                if (event.key === "Escape") setTyped("");
              }}
            />
          </div>
        </Field>
        {search.length >= 2 && (
          <div className="mt-1 overflow-hidden rounded-xl bg-white ring-1 ring-line">
            {found.loading && <p className="px-3 py-2 text-sm text-muted">Searching…</p>}
            {!found.loading && choices.length === 0 && <p className="px-3 py-2 text-sm text-muted">No faculty match “{search}”, or they are already on this panel.</p>}
            <ul>
              {choices.map((person) => (
                <li key={person.id}>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void add(person.id, person.name)}
                    className="flex min-h-11 w-full items-center gap-2 px-3 text-left text-sm hover:bg-surface disabled:opacity-60"
                  >
                    <Plus aria-hidden="true" className="size-4 text-brand-500" />
                    <span className="font-semibold text-navy-900">{person.name}</span>
                    {person.department && <span className="text-muted">({person.department})</span>}
                    {person.employee_no && <span className="text-muted">staff no. {person.employee_no}</span>}
                  </button>
                </li>
              ))}
            </ul>
            <button type="button" onClick={() => setTyped("")} className="w-full border-t border-line px-3 py-2 text-left text-xs font-semibold text-muted hover:bg-surface">
              Close
            </button>
          </div>
        )}
        {added && <p className="mt-2 text-sm font-semibold text-green-700">{added}</p>}
        {error && (
          <div className="mt-2">
            <Notice tone="error">{error}</Notice>
          </div>
        )}
      </div>
      {dialog}
    </div>
  );
}

type Reminders = { runId: string; absent: boolean; marking: boolean };

function Progress({
  phaseId,
  state,
  canCorrect,
  panels,
  reminders,
}: {
  phaseId: string;
  state: string;
  canCorrect: boolean;
  panels: string[];
  reminders: Reminders | null;
}) {
  const progress = useQuery(`progress-${phaseId}-${state}`, () => api.markingProgress(phaseId));
  if (!progress.data) return progress.error ? <Notice tone="error">{progress.error}</Notice> : null;
  const tone = { complete: "green", partial: "orange", missing: "red" } as const;
  const words = { complete: "Complete", partial: "In progress", missing: "Not started" } as const;
  const teams = progress.data.teams;
  const counts = { complete: 0, partial: 0, missing: 0 };
  for (const team of teams) counts[team.state] += 1;
  return (
    <>
    <section aria-label="Marking at a glance" className="grid grid-cols-3 gap-3">
      {(["complete", "partial", "missing"] as const).map((state) => (
        <div key={state} className="rounded-3xl bg-white p-4 ring-1 ring-line sm:p-5">
          <p className="text-sm font-semibold text-muted">{words[state]}</p>
          <p className="mt-1 font-display text-3xl font-bold tabular text-navy-900">{counts[state]}</p>
          <p className="mt-1 text-xs text-muted">{counts[state] === 1 ? "team" : "teams"} of {teams.length}</p>
        </div>
      ))}
    </section>
    {reminders && (reminders.absent || reminders.marking) && <SendReminders phaseId={phaseId} teams={teams} reminders={reminders} />}
    <Panel
      title="Download results"
      id="downloads"
      description="Excel or PDF, for every panel or one: one row per student with their panel, attendance, each part and the total. A part not yet fully marked stays empty and the row says Awaiting marks."
    >
      <Downloads phaseId={phaseId} panels={panels} />
    </Panel>
    <Panel
      title="Marking progress"
      id="progress"
      description="Each team: how many of the students who presented have every mark in, then the judges and the guide apart: who has submitted and who the team still waits for. Students absent or on leave are counted apart: their guide gives their marks."
    >
      {progress.data.teams.length === 0 ? (
        <p className="text-sm text-muted">No teams in this run.</p>
      ) : (
        <TableFrame label="Marking progress">
          <thead>
            <tr>
              <th scope="col" className={thClass}>Group</th>
              <th scope="col" className={thClass}>Students complete</th>
              <th scope="col" className={thClass}>Absent</th>
              <th scope="col" className={thClass}>Judges</th>
              <th scope="col" className={thClass}>Guide</th>
              <th scope="col" className={thClass}>State</th>
              {canCorrect && <th scope="col" className={thClass}><span className="sr-only">Marks</span></th>}
            </tr>
          </thead>
          <tbody>
            {progress.data.teams.map((team) => (
              <tr key={team.team_id}>
                <td className={tdClass}>
                  <Link href={`/staff/team/?id=${team.team_id}`} className="hover:underline">
                    <GroupName code={team.code} />
                  </Link>
                </td>
                <td className={`${tdClass} tabular`}>
                  {team.complete_students} of {team.students}
                </td>
                <td className={`${tdClass} text-sm`}>
                  {team.absent ? (
                    <>
                      <span className="font-semibold text-ink">{team.absent}</span>
                      <span className={`block text-xs ${team.absent_marked === team.absent ? "text-emerald-800" : "text-orange-700"}`}>
                        {team.absent_marked === team.absent ? "Marked by guide" : `Guide marked ${team.absent_marked ?? 0} of ${team.absent}`}
                        {team.guide?.length ? ` (${team.guide.join(", ")})` : ""}
                      </span>
                    </>
                  ) : (
                    <span className="text-muted">None</span>
                  )}
                </td>
                <td className={`${tdClass} text-sm`}>
                  {team.waiting_for?.length ? (
                    <span className="block font-semibold text-orange-700">Waiting for {team.waiting_for.join(", ")}</span>
                  ) : (
                    <span className="block font-semibold text-emerald-800">All submitted</span>
                  )}
                  {team.submitted_by.length > 0 && <span className="block text-xs text-muted">Submitted: {team.submitted_by.join(", ")}</span>}
                </td>
                <td className={`${tdClass} text-sm`}>
                  <GuideCell team={team} />
                </td>
                <td className={tdClass}>
                  <Pill tone={tone[team.state]}>{words[team.state]}</Pill>
                  {team.absent ? (
                    <span className="mt-1 block text-xs text-muted">
                      {team.students === 0 ? `Whole team absent (${team.absent})` : `${team.absent} absent`}
                      {(team.absent_marked ?? 0) < team.absent ? ", waiting for the guide" : ""}
                    </span>
                  ) : null}
                </td>
                {canCorrect && (
                  <td className={tdClass}>
                    <Link href={`/staff/assessment/marks/?phase=${phaseId}&team=${team.team_id}`} className="text-sm font-semibold text-brand-600 hover:underline">
                      See and correct marks
                    </Link>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </TableFrame>
      )}
    </Panel>
    </>
  );
}

/** The guide's own part, kept apart from the judges: who the guide is and whether their marks are in. */
function GuideCell({ team }: { team: MarkingProgress["teams"][number] }) {
  const names = team.guide?.join(", ");
  const [given, needed] = team.guide_marks ?? [0, 0];
  const state = team.guide_state ?? "none";
  const line = {
    none: <span className="text-muted">No guide part</span>,
    no_guide: <span className="font-semibold text-amber-800">No guide assigned</span>,
    waiting: <span className="font-semibold text-orange-700">Waiting for marks</span>,
    marking: <span className="font-semibold text-orange-700">{`Marked ${given} of ${needed}, not submitted`}</span>,
    submitted: <span className="font-semibold text-emerald-800">Submitted</span>,
    given_for_guide: (
      <span className="font-semibold text-emerald-800">{`Every mark given by ${team.guide_given_by?.join(", ") || "a super admin"}`}</span>
    ),
  }[state];
  return (
    <>
      {names && <span className="block text-ink">{names}</span>}
      <span className="block">{line}</span>
    </>
  );
}

/** Results as Excel (every panel) or PDF (every panel, or one with a line for the chair's signature). Same rows as Excel. */
function Downloads({ phaseId, panels }: { phaseId: string; panels: string[] }) {
  const [panel, setPanel] = useState("");
  const [judges, setJudges] = useState(true);
  const [busy, setBusy] = useState<"xlsx" | "pdf" | "attendance" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(kind: "xlsx" | "pdf") {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "xlsx") {
        await api.phaseResultsXlsx(phaseId, judges);
        return;
      }
      const table = await api.phaseResultsTable(phaseId, judges);
      const at = table.head.indexOf("Panel");
      const rows = panel ? table.rows.filter((row) => row[at] === panel || String(row[at]).startsWith(`${panel} (`)) : table.rows;
      const { downloadTablePdf } = await import("@/lib/pdf");
      await downloadTablePdf({
        title: panel ? `${table.title} · ${panel}` : table.title,
        details: [
          table.subtitle,
          `${rows.length} students. A blank part means its marks are not all in yet.${table.judges ? " A judge's blank total means they have not marked every criterion for that student." : ""}`,
          table.made,
        ],
        head: table.head,
        // Blank stays blank: a missing mark is shown as missing, never as zero.
        body: rows.map((row) => row.map((cell) => (cell === null ? "" : cell))),
        fileName: `${table.file}${panel ? `-${panel.replace(/[^\w-]+/g, "-")}` : ""}.pdf`,
        landscape: true,
        signature: panel ? "Panel chair: signature and date" : undefined,
      });
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col items-stretch gap-3">
      <label className="flex min-h-11 items-start gap-3 rounded-2xl bg-surface p-3 text-sm ring-1 ring-line">
        <input type="checkbox" className="mt-0.5 size-4 accent-brand-600" checked={judges} onChange={(event) => setJudges(event.target.checked)} />
        <span>
          <span className="font-semibold text-ink">Each judge&apos;s marks</span>
          <span className="block text-muted">Adds every panel judge&apos;s own total for each student, and who has not marked them yet.</span>
        </span>
      </label>
      <div className="flex flex-wrap items-center gap-2">
        {panels.length > 0 && (
          <label className="sr-only" htmlFor={`pdf-panel-${phaseId}`}>
            Panel for the PDF
          </label>
        )}
        {panels.length > 0 && (
          <select
            id={`pdf-panel-${phaseId}`}
            value={panel}
            onChange={(event) => setPanel(event.target.value)}
            className="min-h-10 rounded-full border border-line bg-white px-3 text-sm font-semibold text-navy-900"
          >
            <option value="">Every panel</option>
            {panels.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        )}
        <Button size="sm" variant="secondary" pending={busy === "pdf"} disabled={busy !== null} onClick={() => void run("pdf")}>
          <Download aria-hidden="true" className="size-4" />
          PDF
        </Button>
        <Button size="sm" variant="secondary" pending={busy === "xlsx"} disabled={busy !== null} onClick={() => void run("xlsx")}>
          <Download aria-hidden="true" className="size-4" />
          Excel
        </Button>
        <Button
          size="sm"
          variant="secondary"
          pending={busy === "attendance"}
          disabled={busy !== null}
          onClick={async () => {
            setBusy("attendance");
            setError(null);
            try {
              await api.phaseAttendanceXlsx(phaseId);
            } catch (failure) {
              setError(errorMessage(failure));
            } finally {
              setBusy(null);
            }
          }}
        >
          <Download aria-hidden="true" className="size-4" />
          Attendance (Excel)
        </Button>
      </div>
      <p className="text-xs text-muted">Attendance: every student present, absent, on leave or not marked, with their team and guide.</p>
      {panel && <p className="text-xs text-muted">The Excel file always has every panel; filter it by the Panel column.</p>}
      {error && <p className="text-sm text-critical">{error}</p>}
    </div>
  );
}

function Publish({ phaseId, name, onDone }: { phaseId: string; name: string; onDone: () => void }) {
  const [confirm, setConfirm] = useState("");
  const [reason, setReason] = useState("");
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <Panel title="Publish results" id="publish" description="Students see their marks and remarks from now on. Students still awaiting marks see that, never a partial total.">
      <form
        className="space-y-3"
        onSubmit={async (event) => {
          event.preventDefault();
          setError(null);
          try {
            const published = await api.publish(phaseId, confirm, reason.trim() || undefined);
            setResult(`Published for ${published.students} students (${published.awaiting_marks} awaiting marks).`);
            onDone();
          } catch (failure) {
            setError(errorMessage(failure));
          }
        }}
      >
        <Field id="publish-confirm" label={`Type "${name}" to confirm`}>
          <Input id="publish-confirm" value={confirm} onChange={(event) => setConfirm(event.target.value)} />
        </Field>
        <Field id="publish-reason" label="Reason (only when publishing again)" optional>
          <Input id="publish-reason" value={reason} onChange={(event) => setReason(event.target.value)} />
        </Field>
        {result && <Notice tone="success">{result}</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
        <Button type="submit" disabled={confirm !== name}>
          Publish
        </Button>
      </form>
    </Panel>
  );
}

/**
 * Where the emails after a review start, in plain sight on the marking view (12 Dec 2026): remind the faculty who still
 * have marks to give, and email the absent students. Both are sent from Messages.
 */
function SendReminders({ phaseId, teams, reminders }: { phaseId: string; teams: MarkingProgress["teams"]; reminders: Reminders }) {
  const owing = new Set<string>();
  let absent = 0;
  for (const team of teams) {
    for (const name of team.waiting_for ?? []) owing.add(name);
    if (team.guide_state === "waiting" || team.guide_state === "marking") for (const name of team.guide ?? []) owing.add(name);
    absent += team.absent ?? 0;
  }
  const link = (tab: string) => `/staff/messages/?tab=${tab}&run=${encodeURIComponent(reminders.runId)}&phase=${encodeURIComponent(phaseId)}`;
  return (
    <section aria-labelledby="send-reminders" className="rounded-3xl bg-brand-50 p-5 ring-1 ring-brand-100">
      <h2 id="send-reminders" className="flex items-center gap-2 font-display text-lg font-bold text-navy-900">
        <BellRing aria-hidden="true" className="size-5 text-brand-600" /> Send reminders
      </h2>
      <p className="mt-1 text-sm text-muted">Emails go out from Messages; each person also gets them in their notifications.</p>
      <div className="mt-4 flex flex-wrap gap-3">
        {reminders.marking && (
          <Link
            href={link("marking")}
            className="inline-flex min-h-11 items-center gap-2 rounded-full bg-brand-600 px-5 text-sm font-semibold text-white transition hover:bg-brand-700"
          >
            <BellRing aria-hidden="true" className="size-4" />
            {owing.size ? `Remind ${owing.size} ${owing.size === 1 ? "faculty member" : "faculty members"} with marks to give` : "Everyone has given marks"}
          </Link>
        )}
        {reminders.absent && (
          <Link
            href={link("absent")}
            className="inline-flex min-h-11 items-center gap-2 rounded-full bg-white px-5 text-sm font-semibold text-navy-900 ring-1 ring-line transition hover:ring-navy-900/30"
          >
            <UserX aria-hidden="true" className="size-4" />
            {absent ? `Email ${absent} absent ${absent === 1 ? "student" : "students"}, their guides and the dean` : "Absent students"}
          </Link>
        )}
      </div>
    </section>
  );
}

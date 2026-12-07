"use client";

import Link from "next/link";
import { useState } from "react";
import { Download, Plus, Shuffle } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { useReason } from "@/components/useReason";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { PhasePlan } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES } from "@/lib/bank";
import { useQuery } from "@/lib/use-query";

const STATE_TONE = { draft: "slate", open: "green", closed: "navy", published: "sky" } as const;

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
  const [runId, setRunId] = useState("");
  const [phaseId, setPhaseId] = useState("");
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
          <Select id="as-phase" value={phaseId} disabled={!phases.data} onChange={(event) => setPhaseId(event.target.value)}>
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

function PhaseView({ phaseId, runId }: { phaseId: string; runId: string }) {
  const me = useMe();
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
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
        description={p.locked ? "Marks exist, so the rubric is locked." : "From the policy's template; criterion splits await confirmation (C10)."}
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
      <Panels plan={p} phaseId={phaseId} runId={runId} onChange={plan.setData} />
      <Progress phaseId={phaseId} state={p.phase.state} />
      {superAdmin && p.phase.state === "closed" && <Publish phaseId={phaseId} name={p.phase.name} onDone={plan.reload} />}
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
              {panel.room && <span className="ml-2 text-sm font-normal text-muted">{panel.room}</span>}
            </p>
            <p className="mt-1 text-sm">
              Judges: {panel.judges.map((j) => j.name + (j.is_chair ? " (chair)" : "")).join(", ") || <span className="text-muted">none yet</span>}
            </p>
            <JudgePicker idBase={`panel-${panel.id}`} onPick={(personId) => void act(() => api.addJudge(panel.id, personId))} />
            <ol className="mt-3 space-y-1 text-sm">
              {panel.slots.map((slot, index) => (
                <li key={slot.team_id}>
                  {index + 1}. <span className="font-semibold">{slot.code}</span> <span className="text-muted">{slot.title}</span>
                </li>
              ))}
            </ol>
            <div className="mt-2 flex flex-wrap items-end gap-2">
              <Field id={`add-team-${panel.id}`} label="Add a team">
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
                        {t.code} {t.title ? `· ${t.title}` : ""}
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

function JudgePicker({ idBase, onPick }: { idBase: string; onPick: (personId: string) => void }) {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const found = useQuery(search.length >= 2 ? `faculty-${search}` : null, () => api.facultyChoices(search));
  return (
    <div className="mt-2 flex flex-wrap items-end gap-2">
      <Field id={`${idBase}-judge`} label="Add a judge">
        <Input
          id={`${idBase}-judge`}
          type="search"
          value={typed}
          placeholder="Name"
          onChange={(event) => setTyped(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              setSearch(typed.trim());
            }
          }}
        />
      </Field>
      <Button size="sm" variant="dark" onClick={() => setSearch(typed.trim())} disabled={typed.trim().length < 2}>
        Find
      </Button>
      {found.data?.map((person) => (
        <Button key={person.id} size="sm" variant="ghost" onClick={() => onPick(person.id)}>
          <Plus aria-hidden="true" className="size-4" /> {person.name} {person.department && `(${person.department})`}
        </Button>
      ))}
    </div>
  );
}

function Progress({ phaseId, state }: { phaseId: string; state: string }) {
  const progress = useQuery(`progress-${phaseId}-${state}`, () => api.markingProgress(phaseId));
  if (!progress.data) return progress.error ? <Notice tone="error">{progress.error}</Notice> : null;
  const tone = { complete: "green", partial: "orange", missing: "red" } as const;
  return (
    <Panel
      title="Marking progress"
      id="progress"
      description="Results as Excel: one row per student, a column per part. A part not yet fully marked stays empty and the row says Awaiting marks."
      actions={<ExcelButton phaseId={phaseId} />}
    >
      {progress.data.teams.length === 0 ? (
        <p className="text-sm text-muted">No teams in this run.</p>
      ) : (
        <TableFrame label="Marking progress">
          <thead>
            <tr>
              <th scope="col" className={thClass}>Team</th>
              <th scope="col" className={thClass}>Students complete</th>
              <th scope="col" className={thClass}>Submitted by</th>
              <th scope="col" className={thClass}>State</th>
            </tr>
          </thead>
          <tbody>
            {progress.data.teams.map((team) => (
              <tr key={team.team_id}>
                <td className={tdClass}>
                  <Link href={`/staff/team/?id=${team.team_id}`} className="font-semibold text-navy-900 hover:underline">
                    {team.code}
                  </Link>
                </td>
                <td className={`${tdClass} tabular`}>
                  {team.complete_students} of {team.students}
                </td>
                <td className={`${tdClass} text-sm`}>{team.submitted_by.join(", ") || "—"}</td>
                <td className={tdClass}>
                  <Pill tone={tone[team.state]}>{team.state}</Pill>
                </td>
              </tr>
            ))}
          </tbody>
        </TableFrame>
      )}
    </Panel>
  );
}

function ExcelButton({ phaseId }: { phaseId: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="flex flex-col items-end gap-2">
      <Button
        size="sm"
        variant="secondary"
        pending={busy}
        onClick={async () => {
          setBusy(true);
          setError(null);
          try {
            await api.phaseResultsXlsx(phaseId);
          } catch (failure) {
            setError(errorMessage(failure));
          } finally {
            setBusy(false);
          }
        }}
      >
        <Download aria-hidden="true" className="size-4" />
        Results as Excel
      </Button>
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

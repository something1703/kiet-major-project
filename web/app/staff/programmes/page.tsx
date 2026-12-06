"use client";

import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { useReason } from "@/components/useReason";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, PageHeader, Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { PenaltyRule, ProgrammeRun, RunInput } from "@/lib/api/types";
import { useMe } from "@/lib/auth/AuthProvider";
import { PROGRAMMES } from "@/lib/bank";
import { useQuery } from "@/lib/use-query";

/** Programme runs and penalty rules (Phase 2 step 1). Every staff member reads them; super admins change them. */
export default function ProgrammesPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Programmes />
      </AppShell>
    </SignedIn>
  );
}

function Programmes() {
  const me = useMe();
  const superAdmin = me.person.roles.some((role) => role.role === "super_admin");
  return (
    <>
      <PageHeader
        eyebrow="Settings"
        title="Programmes"
        description="Each batch runs a Mini and a Major Project: team sizes, penalty switches and where it stands. Penalty percentages apply to changes approved in each semester."
      />
      <div className="space-y-8">
        <RunsPanel superAdmin={superAdmin} />
        <PenaltyPanel superAdmin={superAdmin} />
      </div>
    </>
  );
}

const STATUS_TONE = { planned: "slate", active: "green", closed: "navy" } as const;

function RunsPanel({ superAdmin }: { superAdmin: boolean }) {
  const runs = useQuery("programme-runs", () => api.programmeRuns());
  const [editing, setEditing] = useState<ProgrammeRun | null>(null);
  const [done, setDone] = useState<string | null>(null);
  return (
    <Panel title="Programme runs" id="runs" description="One Mini and one Major run per batch. Team sizes are checked when teams are formed.">
      <div className="space-y-5">
        <div aria-live="polite">{done && <Notice tone="success">{done}</Notice>}</div>
        {runs.error && <Notice tone="error">{runs.error}</Notice>}
        {runs.loading && !runs.data && <Loading />}
        {runs.data &&
          (runs.data.length === 0 ? (
            <EmptyState title="No programme runs yet">{superAdmin ? "Add one below for each batch that starts a Mini or Major Project." : "A super admin sets them up."}</EmptyState>
          ) : (
            <TableFrame label="Programme runs" minWidth="min-w-[820px]">
              <thead>
                <tr>
                  <th scope="col" className={thClass}>Batch</th>
                  <th scope="col" className={thClass}>Run</th>
                  <th scope="col" className={thClass}>Team size</th>
                  <th scope="col" className={thClass}>Penalties</th>
                  <th scope="col" className={thClass}>Status</th>
                  {superAdmin && <th scope="col" className={thClass}><span className="sr-only">Actions</span></th>}
                </tr>
              </thead>
              <tbody>
                {runs.data.map((run) => (
                  <tr key={run.id}>
                    <td className={tdClass}>
                      <span className="font-semibold text-ink">{run.batch}</span>
                      <span className="block text-xs text-muted">Semester {run.semester_now} now</span>
                    </td>
                    <td className={tdClass}>
                      {run.name}
                      <span className="block text-xs text-muted">{PROGRAMMES[run.programme]}</span>
                    </td>
                    <td className={`${tdClass} tabular`}>
                      {run.team_min}–{run.team_max}
                      {run.team_preferred && <span className="text-muted"> (preferred {run.team_preferred})</span>}
                    </td>
                    <td className={`${tdClass} text-sm`}>
                      Project and title: {run.penalty_project_on ? "on" : "off"}
                      <br />
                      Members: {run.penalty_members_on ? "on" : "off"}
                    </td>
                    <td className={tdClass}>
                      <Pill tone={STATUS_TONE[run.status]}>{run.status.charAt(0).toUpperCase() + run.status.slice(1)}</Pill>
                    </td>
                    {superAdmin && (
                      <td className={`${tdClass} text-right`}>
                        <Button size="sm" variant="secondary" onClick={() => setEditing(run)}>
                          Change
                        </Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </TableFrame>
          ))}
        {editing && (
          <RunForm
            key={editing.id}
            run={editing}
            onCancel={() => setEditing(null)}
            onSaved={(run) => {
              setEditing(null);
              setDone(`${run.batch} ${PROGRAMMES[run.programme]} saved.`);
              runs.reload();
            }}
          />
        )}
        {superAdmin && !editing && (
          <RunForm
            run={null}
            onSaved={(run) => {
              setDone(`${run.batch} ${PROGRAMMES[run.programme]} added.`);
              runs.reload();
            }}
          />
        )}
      </div>
    </Panel>
  );
}

/** Add a run, or change one (with a reason, kept in the activity log). */
function RunForm({ run, onSaved, onCancel }: { run: ProgrammeRun | null; onSaved: (run: ProgrammeRun) => void; onCancel?: () => void }) {
  const batches = useQuery(run ? null : "batches", () => api.batches());
  const [values, setValues] = useState({
    programme: run?.programme ?? "major",
    batch_id: run?.batch_id ?? "",
    name: run?.name ?? "",
    team_min: String(run?.team_min ?? ""),
    team_max: String(run?.team_max ?? ""),
    team_preferred: run?.team_preferred ? String(run.team_preferred) : "",
    penalty_project_on: run?.penalty_project_on ?? true,
    penalty_members_on: run?.penalty_members_on ?? false,
    status: run?.status ?? "planned",
  });
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (next: Partial<typeof values>) => setValues((current) => ({ ...current, ...next }));

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    const body: RunInput = {
      name: values.name.trim(),
      team_min: Number(values.team_min),
      team_max: Number(values.team_max),
      team_preferred: values.team_preferred ? Number(values.team_preferred) : null,
      penalty_project_on: values.penalty_project_on,
      penalty_members_on: values.penalty_members_on,
      status: values.status,
    };
    try {
      if (run) {
        const changed = Object.fromEntries(Object.entries(body).filter(([key, value]) => run[key as keyof ProgrammeRun] !== value));
        onSaved(await api.changeRun(run.id, { ...changed, reason: reason.trim() }));
      } else {
        onSaved(await api.createRun({ ...body, programme: values.programme, batch_id: values.batch_id }));
      }
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={save} className="space-y-4 rounded-2xl bg-surface p-4 sm:p-5">
      <h3 className="font-display text-base font-bold text-navy-900">{run ? `Change ${run.batch} ${PROGRAMMES[run.programme]}` : "Add a programme run"}</h3>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {!run && (
          <>
            <Field id="run-batch" label="Batch">
              <Select id="run-batch" required value={values.batch_id} onChange={(event) => set({ batch_id: event.target.value })}>
                <option value="" disabled>
                  Choose a batch
                </option>
                {batches.data?.map((batch) => (
                  <option key={batch.id} value={batch.id}>
                    {batch.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field id="run-programme" label="Programme">
              <Select id="run-programme" value={values.programme} onChange={(event) => set({ programme: event.target.value as "major" | "mini" })}>
                <option value="major">Major Project</option>
                <option value="mini">Mini Project</option>
              </Select>
            </Field>
          </>
        )}
        <Field id="run-name" label="Name" className={run ? "sm:col-span-2" : "sm:col-span-2"}>
          <Input id="run-name" required minLength={3} maxLength={120} value={values.name} onChange={(event) => set({ name: event.target.value })} placeholder="Major Project 2026-27" />
        </Field>
        <Field id="run-min" label="Smallest team">
          <Input id="run-min" type="number" required min={1} max={10} value={values.team_min} onChange={(event) => set({ team_min: event.target.value })} />
        </Field>
        <Field id="run-max" label="Largest team">
          <Input id="run-max" type="number" required min={1} max={10} value={values.team_max} onChange={(event) => set({ team_max: event.target.value })} />
        </Field>
        <Field id="run-preferred" label="Preferred size" optional>
          <Input id="run-preferred" type="number" min={1} max={10} value={values.team_preferred} onChange={(event) => set({ team_preferred: event.target.value })} />
        </Field>
        <Field id="run-status" label="Status">
          <Select id="run-status" value={values.status} onChange={(event) => set({ status: event.target.value as ProgrammeRun["status"] })}>
            <option value="planned">Planned</option>
            <option value="active">Active</option>
            <option value="closed">Closed</option>
          </Select>
        </Field>
      </div>
      <fieldset className="flex flex-wrap gap-x-6">
        <legend className="mb-1 text-sm font-semibold text-navy-900">Penalties for changes students request</legend>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" className="size-5 accent-brand-600" checked={values.penalty_project_on} onChange={(event) => set({ penalty_project_on: event.target.checked })} />
          Change of project or title
        </label>
        <label className="flex min-h-11 items-center gap-3 text-sm">
          <input type="checkbox" className="size-5 accent-brand-600" checked={values.penalty_members_on} onChange={(event) => set({ penalty_members_on: event.target.checked })} />
          Change of members
        </label>
      </fieldset>
      {run && (
        <Field id="run-reason" label="Reason" hint="Kept in the activity log. At least 10 characters.">
          <Input id="run-reason" required minLength={10} value={reason} onChange={(event) => setReason(event.target.value)} aria-describedby="run-reason-hint" />
        </Field>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex gap-3">
        <Button type="submit" pending={pending}>
          {run ? "Save changes" : "Add run"}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}

const KIND_WORDS = { project: "Change of project", title: "Change of title", members: "Change of members" };

function PenaltyPanel({ superAdmin }: { superAdmin: boolean }) {
  const rules = useQuery("penalty-rules", api.penaltyRules);
  const { ask, dialog } = useReason(rules.reload);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const semesters = Array.from(new Set((rules.data ?? []).map((rule) => rule.semester))).sort();
  const byKind = (kind: PenaltyRule["applies_to"]) => (rules.data ?? []).filter((rule) => rule.applies_to === kind && rule.programme === "major");
  return (
    <Panel
      title="Penalty rules (Major Project)"
      id="penalties"
      description="Percent of the Phase I marks, by the semester in which a change is approved (§7.3). No rule means no penalty, as in Semester 8."
    >
      {rules.error && <Notice tone="error">{rules.error}</Notice>}
      {rules.loading && !rules.data && <Loading />}
      {rules.data && (
        <TableFrame label="Penalty rules">
          <thead>
            <tr>
              <th scope="col" className={thClass}>Change</th>
              {semesters.map((semester) => (
                <th key={semester} scope="col" className={thClass}>
                  Semester {semester}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(Object.keys(KIND_WORDS) as PenaltyRule["applies_to"][]).map((kind) => (
              <tr key={kind}>
                <th scope="row" className={`${tdClass} text-left font-semibold text-ink`}>
                  {KIND_WORDS[kind]}
                </th>
                {semesters.map((semester) => {
                  const rule = byKind(kind).find((item) => item.semester === semester);
                  if (!rule) return <td key={semester} className={tdClass}>—</td>;
                  const draft = drafts[rule.id] ?? String(Number(rule.percent));
                  return (
                    <td key={semester} className={tdClass}>
                      {superAdmin ? (
                        <form
                          className="flex items-center gap-2"
                          onSubmit={(event) => {
                            event.preventDefault();
                            ask({
                              title: `${KIND_WORDS[kind]}, Semester ${semester}: ${draft}%?`,
                              explanation: `From ${Number(rule.percent)}% to ${draft}%. It applies to changes approved from now on.`,
                              confirm: "Change penalty",
                              run: (reason) => api.changePenaltyRule(rule.id, draft, reason),
                            });
                          }}
                        >
                          <label className="sr-only" htmlFor={`rule-${rule.id}`}>
                            {KIND_WORDS[kind]}, Semester {semester}, percent
                          </label>
                          <Input
                            id={`rule-${rule.id}`}
                            type="number"
                            min={0}
                            max={100}
                            step="0.01"
                            className="w-24"
                            value={draft}
                            onChange={(event) => setDrafts((current) => ({ ...current, [rule.id]: event.target.value }))}
                          />
                          <span className="text-muted">%</span>
                          {draft !== String(Number(rule.percent)) && (
                            <Button type="submit" size="sm" variant="secondary">
                              Save
                            </Button>
                          )}
                        </form>
                      ) : (
                        <span className="tabular font-semibold">{Number(rule.percent)}%</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </TableFrame>
      )}
      {dialog}
    </Panel>
  );
}

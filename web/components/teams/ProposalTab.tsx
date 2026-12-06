"use client";

import { useEffect, useRef, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { ProposalVersion, ProposalView, TeamDetail, TemplateSection } from "@/lib/api/types";
import { SDGS } from "@/lib/bank";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const AUTOSAVE_MS = 4000;
const STATUS = {
  draft: { label: "Draft", tone: "slate" },
  submitted: { label: "With the reviewers", tone: "sky" },
  supervisor_approved: { label: "Supervisor approved · with the department", tone: "sky" },
  returned: { label: "Returned to the team", tone: "orange" },
  approved: { label: "Approved", tone: "green" },
  rejected: { label: "Rejected", tone: "red" },
} as const;
const STEP_WORDS: Record<string, string> = { supervisor: "the supervisor", committee: "the steering committee", department: "the department" };

type Values = Record<string, unknown>;

/** The proposal (Phase 3 step 2): the template's sections, autosaved, submitted, reviewed in steps, kept in versions. */
export function ProposalTab({ team }: { team: TeamDetail }) {
  const view = useQuery(`proposal-${team.id}`, () => api.proposal(team.id));
  if (view.error) return <Notice tone="error">{view.error}</Notice>;
  if (!view.data) return <Loading />;
  return <Proposal key={view.data.proposal?.id ?? "none"} team={team} view={view.data} onChange={view.setData} />;
}

function Proposal({ team, view, onChange }: { team: TeamDetail; view: ProposalView; onChange: (view: ProposalView) => void }) {
  // The version the last save returned: the first autosave creates the draft without reloading the form.
  const [live, setLive] = useState<ProposalVersion | null>(view.proposal);
  const proposal = live;
  const [values, setValues] = useState<Values>(() => ({ ...(proposal?.sections ?? {}) }));
  const [dirty, setDirty] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<string | null>(proposal?.updated_at ?? null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const valuesRef = useRef(values);
  useEffect(() => {
    valuesRef.current = values;
  }, [values]);
  const editing = view.can_edit;

  async function save(keys: Set<string>) {
    if (keys.size === 0) return view;
    setSaving(true);
    setError(null);
    try {
      const sections = Object.fromEntries([...keys].map((key) => [key, valuesRef.current[key] ?? ""]));
      const next = await api.saveProposal(team.id, sections);
      setDirty((current) => new Set([...current].filter((key) => !keys.has(key))));
      setSavedAt(next.proposal?.updated_at ?? null);
      setLive(next.proposal);
      return next;
    } catch (failure) {
      setError(errorMessage(failure));
      return null;
    } finally {
      setSaving(false);
    }
  }

  // Autosave a few seconds after the last change (and when the page is left, by the browser's blur on fields).
  useEffect(() => {
    if (dirty.size === 0) return;
    const timer = setTimeout(() => void save(dirty), AUTOSAVE_MS);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dirty]);

  const set = (key: string, value: unknown) => {
    setValues((current) => ({ ...current, [key]: value }));
    setDirty((current) => new Set(current).add(key));
  };

  async function submit() {
    if (!window.confirm("Send the proposal for review? The team can't change it while the reviewers have it.")) return;
    const saved = await save(dirty);
    if (saved === null) return;
    try {
      onChange(await api.submitProposal(team.id));
      setDone("Sent. Your reviewers are notified; you'll see their decision here.");
    } catch (failure) {
      setError(errorMessage(failure));
    }
  }

  const status = proposal ? STATUS[proposal.status] : null;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {status ? <Pill tone={status.tone}>{status.label}</Pill> : <Pill>Not started</Pill>}
          {proposal && <span className="text-muted">Version {proposal.version}</span>}
          {view.waiting_for && <span className="text-muted">· waiting for {STEP_WORDS[view.waiting_for]}</span>}
        </div>
        {editing && (
          <span className="text-xs text-muted" aria-live="polite">
            {saving ? "Saving…" : dirty.size ? "Unsaved changes" : savedAt ? `Saved ${formatDateTime(savedAt)}${proposal?.last_edited_by ? ` by ${proposal.last_edited_by}` : ""}` : ""}
          </span>
        )}
      </div>
      {done && <Notice tone="success">{done}</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
      {proposal?.status === "returned" && <LastRemark view={view} tone="warning" title="Returned: change what the remark asks, then send it again" />}
      {proposal?.status === "rejected" && <LastRemark view={view} tone="error" title="Rejected. Write a new proposal with your mentor" />}
      {view.can_review && proposal && <ReviewPanel proposal={proposal} step={view.waiting_for ?? ""} onDone={onChange} />}
      <ol className="space-y-4">
        {view.template.sections.map((section, index) => (
          <li key={section.key}>
            <SectionField team={team} section={section} index={index + 1} value={values[section.key]} editing={editing} onChange={(value) => set(section.key, value)} />
          </li>
        ))}
      </ol>
      {editing && (
        <div className="sticky bottom-0 flex flex-wrap items-center gap-3 rounded-3xl border border-line bg-surface/95 p-4 backdrop-blur">
          <Button variant="secondary" pending={saving} onClick={() => void save(dirty)} disabled={dirty.size === 0}>
            Save now
          </Button>
          <Button onClick={() => void submit()} disabled={!proposal && dirty.size === 0}>
            Send for review
          </Button>
          {view.missing.length > 0 && <p className="text-sm text-muted">Still to complete: {view.missing.join(", ")}.</p>}
        </div>
      )}
      <History view={view} />
    </div>
  );
}

function LastRemark({ view, tone, title }: { view: ProposalView; tone: "warning" | "error"; title: string }) {
  const last = view.reviews[view.reviews.length - 1];
  if (!last) return null;
  return (
    <Notice tone={tone} title={title}>
      {last.decided_by}: {last.remark}
    </Notice>
  );
}

function words(text: string) {
  return (text.match(/\w+/g) ?? []).length;
}

function SectionField({
  team,
  section,
  index,
  value,
  editing,
  onChange,
}: {
  team: TeamDetail;
  section: TemplateSection;
  index: number;
  value: unknown;
  editing: boolean;
  onChange: (value: unknown) => void;
}) {
  const id = `section-${section.key}`;
  return (
    <section aria-labelledby={`${id}-title`} className="rounded-3xl bg-white p-5 ring-1 ring-line">
      <h3 id={`${id}-title`} className="font-display text-base font-bold text-navy-900">
        {index}. {section.title}
      </h3>
      <p className="mt-1 text-sm text-muted">{section.guidance}</p>
      <div className="mt-3">
        {section.kind === "text" && <TextPart id={id} section={section} value={(value as string) ?? ""} editing={editing} onChange={onChange} />}
        {section.kind === "milestones" && <Milestones value={(value as { milestone: string; target: string }[]) ?? []} editing={editing} onChange={onChange} />}
        {section.kind === "sdg" && <SdgPart value={(value as SdgValue) ?? { goals: [], not_applicable: false, chain: {} }} editing={editing} onChange={onChange} />}
        {section.kind === "co" && <CoPart value={(value as { co: string; strength: number }[]) ?? []} editing={editing} onChange={onChange} />}
        {section.kind === "outcome" && <OutcomePart value={(value as { kind: string; description: string }) ?? { kind: "", description: "" }} editing={editing} onChange={onChange} />}
        {section.kind === "roles" && <RolesPart team={team} value={(value as { person_id: string; role: string }[]) ?? []} editing={editing} onChange={onChange} />}
      </div>
    </section>
  );
}

function TextPart({ id, section, value, editing, onChange }: { id: string; section: TemplateSection; value: string; editing: boolean; onChange: (value: string) => void }) {
  const count = words(value);
  if (!editing) return <p className="whitespace-pre-line text-ink">{value || <span className="text-muted">Not written.</span>}</p>;
  return (
    <>
      <label htmlFor={id} className="sr-only">
        {section.title}
      </label>
      <Textarea id={id} value={value} onChange={(event) => onChange(event.target.value)} className={section.min_words > 60 ? "min-h-48" : "min-h-28"} aria-describedby={`${id}-count`} />
      <p id={`${id}-count`} className={`mt-1 text-xs ${section.min_words && count < section.min_words ? "text-amber-800" : "text-muted"}`}>
        {count} words{section.min_words ? ` · at least ${section.min_words}` : ""}
      </p>
    </>
  );
}

function Milestones({ value, editing, onChange }: { value: { milestone: string; target: string }[]; editing: boolean; onChange: (value: unknown) => void }) {
  if (!editing)
    return value.length ? (
      <ul className="space-y-1 text-sm">
        {value.map((row, index) => (
          <li key={index}>
            <span className="font-semibold">{row.target}</span> · {row.milestone}
          </li>
        ))}
      </ul>
    ) : (
      <p className="text-muted">No milestones.</p>
    );
  const update = (index: number, change: Partial<{ milestone: string; target: string }>) => onChange(value.map((row, i) => (i === index ? { ...row, ...change } : row)));
  return (
    <div className="space-y-2">
      {value.map((row, index) => (
        <div key={index} className="grid items-end gap-2 sm:grid-cols-[1fr_12rem_auto]">
          <Field id={`ms-${index}`} label={`Milestone ${index + 1}`}>
            <Input id={`ms-${index}`} value={row.milestone} onChange={(event) => update(index, { milestone: event.target.value })} />
          </Field>
          <Field id={`ms-date-${index}`} label="Target date">
            <Input id={`ms-date-${index}`} type="date" value={row.target} onChange={(event) => update(index, { target: event.target.value })} />
          </Field>
          <Button variant="ghost" aria-label={`Remove milestone ${index + 1}`} onClick={() => onChange(value.filter((_, i) => i !== index))}>
            <Trash2 aria-hidden="true" className="size-4" />
          </Button>
        </div>
      ))}
      <Button size="sm" variant="secondary" onClick={() => onChange([...value, { milestone: "", target: "" }])}>
        <Plus aria-hidden="true" className="size-4" /> Add milestone
      </Button>
    </div>
  );
}

type SdgValue = { goals: number[]; not_applicable: boolean; chain: { sdg?: string; problem?: string; solution?: string; impact?: string } };

function SdgPart({ value, editing, onChange }: { value: SdgValue; editing: boolean; onChange: (value: unknown) => void }) {
  const chain = value.chain ?? {};
  if (!editing)
    return (
      <div className="space-y-2 text-sm">
        <p>{value.not_applicable ? "Not applicable" : value.goals?.map((goal) => `${goal}. ${SDGS[goal - 1]}`).join("; ") || "None chosen"}</p>
        {(["sdg", "problem", "solution", "impact"] as const).map((step) => chain[step] && <p key={step}><span className="font-semibold capitalize">{step === "sdg" ? "SDG" : step}:</span> {chain[step]}</p>)}
      </div>
    );
  return (
    <div className="space-y-3">
      <label className="flex min-h-11 items-center gap-3 text-sm">
        <input type="checkbox" className="size-5 accent-brand-600" checked={value.not_applicable} onChange={(event) => onChange({ ...value, not_applicable: event.target.checked, goals: [] })} />
        Not applicable
      </label>
      <fieldset disabled={value.not_applicable} className="grid gap-x-4 sm:grid-cols-2 lg:grid-cols-3 disabled:opacity-50">
        <legend className="sr-only">Goals</legend>
        {SDGS.map((name, index) => (
          <label key={name} className="flex min-h-11 items-center gap-3 text-sm">
            <input
              type="checkbox"
              className="size-5 accent-brand-600"
              checked={value.goals?.includes(index + 1) ?? false}
              onChange={(event) => onChange({ ...value, goals: event.target.checked ? [...(value.goals ?? []), index + 1] : value.goals.filter((goal) => goal !== index + 1) })}
            />
            {index + 1}. {name}
          </label>
        ))}
      </fieldset>
      {!value.not_applicable && (
        <div className="grid gap-3 sm:grid-cols-2">
          {(["sdg", "problem", "solution", "impact"] as const).map((step) => (
            <Field key={step} id={`chain-${step}`} label={{ sdg: "SDG", problem: "Problem", solution: "Solution", impact: "Impact" }[step]}>
              <Textarea id={`chain-${step}`} className="min-h-20" value={chain[step] ?? ""} onChange={(event) => onChange({ ...value, chain: { ...chain, [step]: event.target.value } })} />
            </Field>
          ))}
        </div>
      )}
    </div>
  );
}

function CoPart({ value, editing, onChange }: { value: { co: string; strength: number }[]; editing: boolean; onChange: (value: unknown) => void }) {
  if (!editing)
    return value.length ? (
      <ul className="text-sm">
        {value.map((row, index) => (
          <li key={index}>
            {row.co}: {row.strength}
          </li>
        ))}
      </ul>
    ) : (
      <p className="text-muted">Not mapped.</p>
    );
  const update = (index: number, change: Partial<{ co: string; strength: number }>) => onChange(value.map((row, i) => (i === index ? { ...row, ...change } : row)));
  return (
    <div className="space-y-2">
      {value.map((row, index) => (
        <div key={index} className="grid items-end gap-2 sm:grid-cols-[1fr_10rem_auto]">
          <Field id={`co-${index}`} label="Course Outcome">
            <Input id={`co-${index}`} value={row.co} placeholder="CO1: …" onChange={(event) => update(index, { co: event.target.value })} />
          </Field>
          <Field id={`co-strength-${index}`} label="Strength">
            <Select id={`co-strength-${index}`} value={String(row.strength)} onChange={(event) => update(index, { strength: Number(event.target.value) })}>
              <option value="1">1 · low</option>
              <option value="2">2 · medium</option>
              <option value="3">3 · high</option>
            </Select>
          </Field>
          <Button variant="ghost" aria-label={`Remove outcome ${index + 1}`} onClick={() => onChange(value.filter((_, i) => i !== index))}>
            <Trash2 aria-hidden="true" className="size-4" />
          </Button>
        </div>
      ))}
      <Button size="sm" variant="secondary" onClick={() => onChange([...value, { co: "", strength: 2 }])}>
        <Plus aria-hidden="true" className="size-4" /> Add Course Outcome
      </Button>
    </div>
  );
}

const OUTCOME_KINDS = { research: "Research", ip: "Intellectual property", product: "Product or technology", entrepreneurship: "Entrepreneurship" };

function OutcomePart({ value, editing, onChange }: { value: { kind: string; description: string }; editing: boolean; onChange: (value: unknown) => void }) {
  if (!editing)
    return (
      <p className="text-sm">
        <span className="font-semibold">{OUTCOME_KINDS[value.kind as keyof typeof OUTCOME_KINDS] ?? "Not chosen"}</span>
        {value.description && `: ${value.description}`}
      </p>
    );
  return (
    <div className="grid gap-3 sm:grid-cols-[14rem_1fr]">
      <Field id="outcome-kind" label="Kind">
        <Select id="outcome-kind" value={value.kind} onChange={(event) => onChange({ ...value, kind: event.target.value })}>
          <option value="">Choose</option>
          {Object.entries(OUTCOME_KINDS).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </Select>
      </Field>
      <Field id="outcome-description" label="Description">
        <Textarea id="outcome-description" className="min-h-20" value={value.description} onChange={(event) => onChange({ ...value, description: event.target.value })} />
      </Field>
    </div>
  );
}

function RolesPart({ team, value, editing, onChange }: { team: TeamDetail; value: { person_id: string; role: string }[]; editing: boolean; onChange: (value: unknown) => void }) {
  const role = (personId: string) => value.find((row) => row.person_id === personId)?.role ?? "";
  if (!editing)
    return (
      <ul className="text-sm">
        {team.member_details.map((member) => (
          <li key={member.person_id}>
            <span className="font-semibold">{member.name}</span>: {role(member.person_id) || <span className="text-muted">not given</span>}
          </li>
        ))}
      </ul>
    );
  return (
    <div className="space-y-2">
      {team.member_details.map((member) => (
        <Field key={member.person_id} id={`role-${member.person_id}`} label={member.name}>
          <Input
            id={`role-${member.person_id}`}
            value={role(member.person_id)}
            onChange={(event) => onChange([...value.filter((row) => row.person_id !== member.person_id), { person_id: member.person_id, role: event.target.value }])}
          />
        </Field>
      ))}
    </div>
  );
}

function ReviewPanel({ proposal, step, onDone }: { proposal: ProposalVersion; step: string; onDone: (view: ProposalView) => void }) {
  const [remark, setRemark] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function decide(decision: string) {
    setPending(decision);
    setError(null);
    try {
      onDone(await api.reviewProposal(proposal.id, decision, remark.trim() || null));
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(null);
    }
  }
  return (
    <Panel title={`Your review as ${STEP_WORDS[step] ?? "reviewer"}`} id="proposal-review" description="Return it if the team can fix it; reject it only if the project should not go ahead.">
      <div className="space-y-3">
        <Field id="proposal-remark" label="Remark" hint="Needed to return or reject (at least 10 characters). Every member reads it.">
          <Textarea id="proposal-remark" className="min-h-20" value={remark} onChange={(event) => setRemark(event.target.value)} aria-describedby="proposal-remark-hint" />
        </Field>
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex flex-wrap gap-3">
          <Button pending={pending === "approve"} disabled={Boolean(pending)} onClick={() => void decide("approve")}>
            Approve
          </Button>
          <Button variant="secondary" pending={pending === "return"} disabled={Boolean(pending)} onClick={() => void decide("return")}>
            Return to team
          </Button>
          <Button variant="ghost" className="text-critical" pending={pending === "reject"} disabled={Boolean(pending)} onClick={() => void decide("reject")}>
            Reject
          </Button>
        </div>
      </div>
    </Panel>
  );
}

/** Earlier versions and every decision; two versions compared section by section. */
function History({ view }: { view: ProposalView }) {
  const [a, setA] = useState(view.versions[1]?.version ?? null);
  const [b, setB] = useState(view.versions[0]?.version ?? null);
  if (view.versions.length === 0) return null;
  const left = view.versions.find((v) => v.version === a);
  const right = view.versions.find((v) => v.version === b);
  const changed = left && right ? view.template.sections.filter((section) => JSON.stringify(left.sections[section.key] ?? null) !== JSON.stringify(right.sections[section.key] ?? null)) : [];
  return (
    <Panel title="Versions and decisions" id="proposal-history">
      {view.reviews.length > 0 && (
        <ul className="mb-4 space-y-1 text-sm">
          {view.reviews.map((review, index) => (
            <li key={index}>
              Version {review.version} · <span className="font-semibold">{review.decision}</span> by {review.decided_by} ({review.step}), {formatDateTime(review.decided_at)}
              {review.remark && `: ${review.remark}`}
            </li>
          ))}
        </ul>
      )}
      {view.versions.length > 1 && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-end gap-3">
            {[
              ["compare-a", "Compare version", a, setA],
              ["compare-b", "with version", b, setB],
            ].map(([id, label, value, setter]) => (
              <Field key={id as string} id={id as string} label={label as string}>
                <Select id={id as string} value={String(value)} onChange={(event) => (setter as (v: number) => void)(Number(event.target.value))}>
                  {view.versions.map((v) => (
                    <option key={v.version} value={v.version}>
                      {v.version}
                    </option>
                  ))}
                </Select>
              </Field>
            ))}
          </div>
          {changed.length === 0 ? (
            <p className="text-sm text-muted">No differences.</p>
          ) : (
            <ul className="space-y-3">
              {changed.map((section) => (
                <li key={section.key} className="rounded-2xl bg-surface p-3 text-sm">
                  <p className="font-semibold text-navy-900">{section.title}</p>
                  <div className="mt-2 grid gap-3 md:grid-cols-2">
                    <p className="whitespace-pre-line text-muted line-through decoration-red-300">{show(left?.sections[section.key])}</p>
                    <p className="whitespace-pre-line text-ink">{show(right?.sections[section.key])}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Panel>
  );
}

function show(value: unknown): string {
  if (value === undefined || value === null || value === "") return "(empty)";
  return typeof value === "string" ? value : JSON.stringify(value, null, 1);
}

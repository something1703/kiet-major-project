"use client";

import { useState } from "react";
import { Check, CircleDot, Circle, X } from "lucide-react";
import { useReason } from "@/components/useReason";
import { Button } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { ChangeKind, ChangeRequest, TeamChanges, TeamDetail } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { CHANGE_KIND, CHANGE_STATUS, DECISION_WORDS } from "@/lib/teams";
import { useQuery } from "@/lib/use-query";

const REASON_MIN = 30;

/**
 * Change requests on a team page (ui-ux §5.7): what was asked, each approval step, the penalty, and the action the
 * reader may take now. Students ask here; the penalty they would get is shown before they send.
 */
export function ChangeRequests({ team, onApplied }: { team: TeamDetail; onApplied: () => void }) {
  const changes = useQuery(`changes-${team.id}`, () => api.teamChanges(team.id));
  const [asking, setAsking] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const reload = (message?: string) => {
    if (message) setDone(message);
    changes.reload();
  };
  return (
    <section id="changes" aria-labelledby="changes-heading" className="scroll-mt-24">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 id="changes-heading" className="font-display text-lg font-bold text-navy-900">
          Change requests
        </h2>
        {changes.data?.can_raise && !asking && (
          <Button size="sm" variant="secondary" onClick={() => setAsking(true)}>
            Ask for a change
          </Button>
        )}
      </div>
      <div aria-live="polite" className="mb-3">
        {done && <Notice tone="success">{done}</Notice>}
      </div>
      {changes.error && <Notice tone="error">{changes.error}</Notice>}
      {changes.loading && !changes.data && <Loading />}
      {changes.data && (
        <div className="space-y-4">
          {asking && (
            <AskForm
              team={team}
              changes={changes.data}
              onCancel={() => setAsking(false)}
              onSent={() => {
                setAsking(false);
                reload("Sent. Your supervisor or committee decides first; you'll be notified at every step.");
              }}
            />
          )}
          {changes.data.requests.length === 0 && !asking && (
            <p className="rounded-2xl bg-white p-4 text-sm text-muted ring-1 ring-line">
              No change requests. Students ask here for a new project, title, members or supervisor; it goes through the approvals in §7.3.
            </p>
          )}
          {changes.data.requests.map((request) => (
            <RequestCard
              key={request.id}
              request={request}
              onChange={(message) => {
                reload(message);
                if (message.startsWith("Applied")) onApplied();
              }}
            />
          ))}
          <Penalties changes={changes.data} onChange={reload} />
        </div>
      )}
    </section>
  );
}

function describeChange(request: ChangeRequest): string {
  const p = request.payload as Record<string, string | string[]>;
  switch (request.kind) {
    case "project":
      return `New project: ${p.title} (${p.code})`;
    case "title":
      return `New title: “${p.title}”`;
    case "members": {
      const parts = [];
      if ((p.add_names as string[])?.length) parts.push(`joining: ${(p.add_names as string[]).join(", ")}`);
      if ((p.remove_names as string[])?.length) parts.push(`leaving: ${(p.remove_names as string[]).join(", ")}`);
      return parts.join("; ");
    }
    case "mentor":
      return `New supervisor: ${p.name}`;
  }
}

function RequestCard({ request, onChange }: { request: ChangeRequest; onChange: (message: string) => void }) {
  const status = CHANGE_STATUS[request.status];
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const penalty = request.penalty_percent ?? request.penalty_if_approved_today;
  async function act(run: () => Promise<unknown>, message: string) {
    setPending(true);
    setError(null);
    try {
      await run();
      onChange(message);
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }
  return (
    <article className="rounded-3xl bg-white p-5 ring-1 ring-line">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-bold uppercase tracking-wider text-brand-600">{CHANGE_KIND[request.kind]}</p>
          <p className="mt-1 font-semibold text-ink">{describeChange(request)}</p>
          <p className="mt-1 text-sm text-muted">
            Asked by {request.requested_by}, {formatDateTime(request.created_at)}
          </p>
        </div>
        <Pill tone={status.tone}>{status.label}</Pill>
      </div>
      <blockquote className="mt-3 border-l-4 border-line pl-3 text-sm text-ink">{request.reason}</blockquote>
      <ol className="mt-4 space-y-2" aria-label="Approval steps">
        {request.steps.map((step) => (
          <li key={step.step_no} className="flex items-start gap-3 text-sm">
            {step.decision === "reject" ? (
              <X aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-critical" />
            ) : step.decision ? (
              <Check aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-emerald-700" />
            ) : step.current ? (
              <CircleDot aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-brand-600" />
            ) : (
              <Circle aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted" />
            )}
            <span>
              <span className="font-semibold text-ink">{step.role}</span>
              {step.decision ? (
                <span className="text-muted">
                  {" "}
                  · {DECISION_WORDS[step.decision]} by {step.decided_by}
                  {step.decided_at && `, ${formatDateTime(step.decided_at)}`}
                  {step.remark && `: ${step.remark}`}
                </span>
              ) : (
                <span className="text-muted">{step.current ? " · deciding now" : " · waiting"}</span>
              )}
            </span>
          </li>
        ))}
      </ol>
      <p className="mt-3 text-sm">
        {request.exempted ? (
          <span className="text-emerald-800">Penalty exempted: {request.exemption_reason}</span>
        ) : penalty ? (
          <span className="font-semibold text-amber-900">
            Penalty: {Number(penalty)}% of the Phase I marks{request.status === "pending" ? " if approved now" : ""}
            {request.semester_at_decision && ` (approved in Semester ${request.semester_at_decision})`}.
          </span>
        ) : (
          <span className="text-muted">No penalty{request.status === "pending" ? " if approved now" : ""}.</span>
        )}
      </p>
      {request.applied_at && (
        <p className="mt-1 text-sm text-muted">
          Applied by {request.applied_by}, {formatDateTime(request.applied_at)}.
        </p>
      )}
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {request.can_decide && <DecidePanel request={request} onDone={onChange} />}
      <div className="mt-3 flex flex-wrap gap-3">
        {request.can_apply && (
          <Button pending={pending} onClick={() => void act(() => api.applyChange(request.id), "Applied. The team page now shows the change.")}>
            Apply the change
          </Button>
        )}
        {request.can_withdraw && (
          <Button variant="ghost" pending={pending} onClick={() => void act(() => api.withdrawChange(request.id), "Withdrawn.")}>
            Withdraw request
          </Button>
        )}
      </div>
    </article>
  );
}

function DecidePanel({ request, onDone }: { request: ChangeRequest; onDone: (message: string) => void }) {
  const [remark, setRemark] = useState("");
  const [exempt, setExempt] = useState(false);
  const [exemption, setExemption] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function decide(decision: string) {
    setPending(decision);
    setError(null);
    try {
      await api.decideChange(request.id, { decision, remark: remark.trim() || null, exempt, exemption_reason: exempt ? exemption.trim() : null });
      onDone(decision === "reject" ? "Rejected. Every member is told, with your remark." : decision === "approve" ? "Approved. The department applies it next." : "Recommended. The next step is notified.");
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(null);
    }
  }
  return (
    <div className="mt-4 space-y-3 rounded-2xl bg-surface p-4">
      <p className="text-sm font-semibold text-navy-900">Your decision</p>
      <Field id={`remark-${request.id}`} label="Remark" hint="Needed to reject (at least 10 characters). Every member reads it.">
        <Textarea id={`remark-${request.id}`} className="min-h-20" value={remark} onChange={(event) => setRemark(event.target.value)} aria-describedby={`remark-${request.id}-hint`} />
      </Field>
      {request.can_exempt && (
        <>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" className="size-5 accent-brand-600" checked={exempt} onChange={(event) => setExempt(event.target.checked)} />
            Exempt the penalty (circumstances beyond the students&apos; control)
          </label>
          {exempt && (
            <Field id={`exempt-${request.id}`} label="Why they are exempted">
              <Input id={`exempt-${request.id}`} required minLength={10} value={exemption} onChange={(event) => setExemption(event.target.value)} />
            </Field>
          )}
        </>
      )}
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex flex-wrap gap-3">
        {request.decisions.map((decision) => (
          <Button
            key={decision}
            variant={decision === "reject" ? "ghost" : "primary"}
            className={decision === "reject" ? "text-critical" : ""}
            pending={pending === decision}
            disabled={Boolean(pending)}
            onClick={() => void decide(decision)}
          >
            {decision === "recommend" ? "Recommend" : decision === "approve" ? "Approve" : "Reject"}
          </Button>
        ))}
      </div>
    </div>
  );
}

function AskForm({ team, changes, onCancel, onSent }: { team: TeamDetail; changes: TeamChanges; onCancel: () => void; onSent: () => void }) {
  // 11 Dec 2026: the title is the guide's to change on the team page; students do not ask for it.
  const [kind, setKind] = useState<ChangeKind>("members");
  const [title, setTitle] = useState("");
  const [code, setCode] = useState("");
  const [remove, setRemove] = useState<string[]>([]);
  const [rolls, setRolls] = useState("");
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [mentor, setMentor] = useState("");
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const faculty = useQuery(kind === "mentor" && search.length >= 2 ? `faculty-${search}` : null, () => api.facultyChoices(search));
  const preview = changes.penalty_preview[kind];

  function payload(): Record<string, unknown> {
    switch (kind) {
      case "title":
        return { title: title.trim() };
      case "project":
        return { bank_code: code.trim() };
      case "members":
        return { remove, add_rolls: rolls.split(/[,\s]+/).filter(Boolean) };
      case "mentor":
        return { person_id: mentor };
    }
  }

  async function send(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await api.raiseChange(team.id, kind, payload(), reason.trim());
      onSent();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <Panel title="Ask for a change" id="ask-change" description="Your supervisor, the coordinator and the competent authority decide in turn (§7.3). Your team is told at every step.">
      <form onSubmit={send} className="space-y-4">
        <Field id="change-kind" label="What should change">
          <Select id="change-kind" value={kind} onChange={(event) => setKind(event.target.value as ChangeKind)}>
            {(Object.keys(CHANGE_KIND) as ChangeKind[])
              .filter((key) => key !== "title" && (key !== "project" || team.bank_entry))
              .map((key) => (
                <option key={key} value={key}>
                  {CHANGE_KIND[key]}
                </option>
              ))}
          </Select>
        </Field>
        {kind === "title" && (
          <Field id="change-title" label="New title">
            <Input id="change-title" required minLength={5} maxLength={300} value={title} onChange={(event) => setTitle(event.target.value)} />
          </Field>
        )}
        {kind === "project" && (
          <Field id="change-code" label="Project Bank code of the new idea" hint="Your coordinator gives you the code, e.g. BANK-IT-0012.">
            <Input id="change-code" required value={code} onChange={(event) => setCode(event.target.value)} aria-describedby="change-code-hint" />
          </Field>
        )}
        {kind === "members" && (
          <>
            <fieldset>
              <legend className="mb-1 text-sm font-semibold text-navy-900">Who leaves</legend>
              {team.member_details.map((member) => (
                <label key={member.person_id} className="flex min-h-11 items-center gap-3 text-sm">
                  <input
                    type="checkbox"
                    className="size-5 accent-brand-600"
                    checked={remove.includes(member.person_id)}
                    onChange={(event) => setRemove((current) => (event.target.checked ? [...current, member.person_id] : current.filter((id) => id !== member.person_id)))}
                  />
                  {member.name} <span className="text-muted">{member.roll_no}</span>
                </label>
              ))}
            </fieldset>
            <Field id="change-rolls" label="Who joins" optional hint="Roll numbers of students of your batch without a team, separated by commas.">
              <Input id="change-rolls" value={rolls} onChange={(event) => setRolls(event.target.value)} aria-describedby="change-rolls-hint" />
            </Field>
          </>
        )}
        {kind === "mentor" && (
          <div className="space-y-3">
            <div className="flex items-end gap-2">
              <Field id="change-mentor-search" label="New supervisor" className="flex-1">
                <Input
                  id="change-mentor-search"
                  type="search"
                  value={typed}
                  placeholder="Find by name"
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
            </div>
            {faculty.data && (
              <Select id="change-mentor" aria-label="Choose the new supervisor" value={mentor} onChange={(event) => setMentor(event.target.value)}>
                <option value="">Choose</option>
                {faculty.data.map((person) => (
                  <option key={person.id} value={person.id}>
                    {person.name} {person.department ? `(${person.department})` : ""}
                    {person.employee_no ? ` · staff no. ${person.employee_no}` : ""}
                  </option>
                ))}
              </Select>
            )}
          </div>
        )}
        <Field id="change-reason" label="Why" hint={`Your written justification (step 1 of §7.3), at least ${REASON_MIN} characters. Approvers and your team read it.`}>
          <Textarea id="change-reason" required minLength={REASON_MIN} value={reason} onChange={(event) => setReason(event.target.value)} aria-describedby="change-reason-hint" />
        </Field>
        <Notice tone={preview.percent ? "warning" : "info"} title={preview.percent ? `Penalty if approved now: ${Number(preview.percent)}%` : "No penalty if approved now"}>
          {preview.percent
            ? `Changes approved in Semester ${preview.semester} cost ${Number(preview.percent)}% of your Phase I project marks (§7.3), unless the competent authority exempts you.`
            : `Your batch is in Semester ${preview.semester}${preview.switch_on ? "; no penalty applies to this change then." : "; penalties for this kind of change are switched off."}`}
        </Notice>
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex gap-3">
          <Button type="submit" pending={pending} disabled={reason.trim().length < REASON_MIN}>
            Send request
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </Panel>
  );
}

function Penalties({ changes, onChange }: { changes: TeamChanges; onChange: (message?: string) => void }) {
  const { ask, dialog } = useReason(() => onChange("Penalty waived."));
  if (changes.penalties.length === 0) return null;
  return (
    <Panel title="Penalties" id="penalties" description="Each is deducted from the Phase I total as its own line in the results.">
      <ul className="space-y-2 text-sm">
        {changes.penalties.map((penalty) => (
          <li key={penalty.id} className="flex flex-wrap items-center justify-between gap-3">
            <span className={penalty.active ? "font-semibold text-ink" : "text-muted line-through"}>
              {Number(penalty.percent)}% · {formatDateTime(penalty.created_at)}
              {!penalty.active && penalty.waived_reason && <span className="ml-2 no-underline">waived: {penalty.waived_reason}</span>}
            </span>
            {penalty.active && changes.can_waive && (
              <Button
                size="sm"
                variant="ghost"
                onClick={() =>
                  ask({
                    title: `Waive the ${Number(penalty.percent)}% penalty?`,
                    explanation: "Only for circumstances beyond the students' control. It stays in the history as waived.",
                    confirm: "Waive",
                    run: (reason) => api.waivePenalty(penalty.id, reason),
                  })
                }
              >
                Waive
              </Button>
            )}
          </li>
        ))}
      </ul>
      {dialog}
    </Panel>
  );
}

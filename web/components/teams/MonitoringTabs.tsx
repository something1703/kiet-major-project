"use client";

import { useState } from "react";
import { Download, FileUp, Pin, Printer } from "lucide-react";
import { LogEntries } from "@/components/LogEntries";
import { useReason } from "@/components/useReason";
import { Button, ButtonLink } from "@/components/ui/Button";
import { Field, Input, Select, Textarea } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { EmptyState, Panel, Pill } from "@/components/ui/Page";
import { ApiError, api, errorMessage } from "@/lib/api/client";
import type { LogEntry, ProgressEntry, ProgressInput, TeamDetail, TeamSlot, SubmissionVersion } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { actionLabel } from "@/lib/log-words";
import { useQuery } from "@/lib/use-query";

const today = () => new Date().toISOString().slice(0, 10);

// ---------- Progress sheet ----------

/** The progress sheet (Phase 3 step 3): the mentor adds an entry after each review; the team reads it. */
export function ProgressTab({ team, area }: { team: TeamDetail; area: "staff" | "student" }) {
  const sheet = useQuery(`progress-${team.id}`, () => api.progress(team.id));
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<ProgressEntry | null>(null);
  if (sheet.error) return <Notice tone="error">{sheet.error}</Notice>;
  if (!sheet.data) return <Loading />;
  const data = sheet.data;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm">
          {data.last_review ? `Last review ${data.last_review}` : "No review recorded yet"}
          {data.overdue && <Pill tone="orange">{`Over ${data.overdue_weeks} weeks`}</Pill>}
        </p>
        <div className="flex flex-wrap gap-2">
          {area === "staff" && (
            <>
              <Button size="sm" variant="secondary" onClick={() => void api.exportProgress(team.id)}>
                <Download aria-hidden="true" className="size-4" /> Excel
              </Button>
              <ButtonLink size="sm" variant="secondary" href={`/staff/progress-print/?id=${team.id}`}>
                <Printer aria-hidden="true" className="size-4" /> Print for the file
              </ButtonLink>
            </>
          )}
          {data.can_write && !adding && (
            <Button size="sm" onClick={() => setAdding(true)}>
              Add review
            </Button>
          )}
        </div>
      </div>
      {(adding || editing) && (
        <EntryForm
          key={editing?.id ?? "new"}
          team={team}
          entry={editing}
          previousTargets={data.previous_targets}
          onDone={(next) => {
            sheet.setData(next);
            setAdding(false);
            setEditing(null);
          }}
          onCancel={() => {
            setAdding(false);
            setEditing(null);
          }}
        />
      )}
      {data.entries.length === 0 ? (
        <EmptyState title="No reviews yet">{data.can_write ? "Add an entry after each review meeting." : "Your mentor records each review meeting here."}</EmptyState>
      ) : (
        <ol className="space-y-3">
          {data.entries.map((entry) => (
            <li key={entry.id} className="rounded-3xl bg-white p-5 ring-1 ring-line">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="font-display font-bold text-navy-900">Review of {entry.review_date}</p>
                <p className="text-xs text-muted">
                  {entry.author} · present: {entry.present.map((p) => p.name).join(", ") || "not recorded"}
                </p>
              </div>
              <dl className="mt-3 grid gap-3 text-sm md:grid-cols-2">
                {(
                  [
                    ["Work reviewed", entry.work_reviewed],
                    ["Progress", entry.progress],
                    ["Guidance given", entry.guidance],
                    ["Targets set", entry.targets],
                    ["Action on previous targets", entry.action_on_previous],
                    ["Remarks", entry.remarks],
                  ] as const
                )
                  .filter(([, text]) => text)
                  .map(([label, text]) => (
                    <div key={label}>
                      <dt className="text-xs font-semibold uppercase tracking-wider text-muted">{label}</dt>
                      <dd className="mt-0.5 whitespace-pre-line text-ink">{text}</dd>
                    </div>
                  ))}
              </dl>
              {entry.next_review_date && <p className="mt-3 text-sm text-muted">Next review {entry.next_review_date}</p>}
              {data.can_write && (
                <Button size="sm" variant="ghost" className="mt-2" onClick={() => setEditing(entry)}>
                  Edit
                </Button>
              )}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function EntryForm({
  team,
  entry,
  previousTargets,
  onDone,
  onCancel,
}: {
  team: TeamDetail;
  entry: ProgressEntry | null;
  previousTargets: string;
  onDone: (sheet: Awaited<ReturnType<typeof api.progress>>) => void;
  onCancel: () => void;
}) {
  const [values, setValues] = useState<ProgressInput>(() => ({
    review_date: entry?.review_date ?? today(),
    present: entry ? entry.present.map((p) => p.id) : team.member_details.map((m) => m.person_id),
    work_reviewed: entry?.work_reviewed ?? "",
    progress: entry?.progress ?? "",
    guidance: entry?.guidance ?? "",
    targets: entry?.targets ?? "",
    // "Add review" starts from the last entry's targets.
    action_on_previous: entry?.action_on_previous ?? (previousTargets ? `Targets set last time: ${previousTargets}\n` : ""),
    remarks: entry?.remarks ?? "",
    next_review_date: entry?.next_review_date ?? null,
  }));
  const [reason, setReason] = useState("");
  const [needsReason, setNeedsReason] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (next: Partial<ProgressInput>) => setValues((current) => ({ ...current, ...next }));

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      onDone(entry ? await api.changeProgress(entry.id, { ...values, ...(reason.trim() ? { reason: reason.trim() } : {}) }) : await api.addProgress(team.id, values));
    } catch (failure) {
      if (failure instanceof ApiError && failure.code === "reason_required") setNeedsReason(true);
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  const area = (key: keyof ProgressInput, label: string) => (
    <Field id={`pe-${key}`} label={label}>
      <Textarea id={`pe-${key}`} className="min-h-24" value={(values[key] as string) ?? ""} onChange={(event) => set({ [key]: event.target.value } as Partial<ProgressInput>)} />
    </Field>
  );

  return (
    <Panel title={entry ? `Edit the review of ${entry.review_date}` : "Add a review"} id="progress-form">
      <form onSubmit={save} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="pe-date" label="Review date">
            <Input id="pe-date" type="date" required max={today()} value={values.review_date} onChange={(event) => set({ review_date: event.target.value })} />
          </Field>
          <Field id="pe-next" label="Next review" optional>
            <Input id="pe-next" type="date" value={values.next_review_date ?? ""} onChange={(event) => set({ next_review_date: event.target.value || null })} />
          </Field>
        </div>
        <fieldset>
          <legend className="mb-1 text-sm font-semibold text-navy-900">Members present</legend>
          <div className="flex flex-wrap gap-x-5">
            {team.member_details.map((member) => (
              <label key={member.person_id} className="flex min-h-11 items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="size-5 accent-brand-600"
                  checked={values.present.includes(member.person_id)}
                  onChange={(event) =>
                    set({ present: event.target.checked ? [...values.present, member.person_id] : values.present.filter((id) => id !== member.person_id) })
                  }
                />
                {member.name}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid gap-4 md:grid-cols-2">
          {area("work_reviewed", "Work reviewed")}
          {area("progress", "Progress")}
          {area("guidance", "Guidance given")}
          {area("targets", "Targets set")}
          {area("action_on_previous", "Action on previous targets")}
          {area("remarks", "Remarks")}
        </div>
        {needsReason && (
          <Field id="pe-reason" label="Why you are changing it" hint="The entry is more than a day old; the old text stays in the activity log.">
            <Input id="pe-reason" required minLength={10} value={reason} onChange={(event) => setReason(event.target.value)} aria-describedby="pe-reason-hint" />
          </Field>
        )}
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex gap-3">
          <Button type="submit" pending={pending}>
            {entry ? "Save changes" : "Add to the sheet"}
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </Panel>
  );
}

// ---------- Notes ----------

/** Notes (Phase 3 step 4): staff-only, or shared with the team (read-only for students). */
export function NotesTab({ team }: { team: TeamDetail }) {
  const notes = useQuery(`notes-${team.id}`, () => api.notes(team.id));
  const [body, setBody] = useState("");
  const [visibility, setVisibility] = useState<"staff" | "team">("staff");
  const [error, setError] = useState<string | null>(null);
  const { ask, dialog } = useReason(notes.reload);
  if (notes.error) return <Notice tone="error">{notes.error}</Notice>;
  if (!notes.data) return <Loading />;
  const data = notes.data;
  const canWrite = data.can_write_staff || data.can_write_team;
  return (
    <div className="space-y-4">
      {canWrite && (
        <form
          className="space-y-3 rounded-3xl bg-white p-5 ring-1 ring-line"
          onSubmit={async (event) => {
            event.preventDefault();
            setError(null);
            try {
              notes.setData(await api.addNote(team.id, { body: body.trim(), visibility, pinned: false }));
              setBody("");
            } catch (failure) {
              setError(errorMessage(failure));
            }
          }}
        >
          <Field id="note-body" label="New note">
            <Textarea id="note-body" required className="min-h-24" value={body} onChange={(event) => setBody(event.target.value)} />
          </Field>
          <div className="flex flex-wrap items-end gap-3">
            <Field id="note-visibility" label="Who sees it">
              <Select id="note-visibility" value={visibility} onChange={(event) => setVisibility(event.target.value as "staff" | "team")}>
                {data.can_write_staff && <option value="staff">Mentors and the department</option>}
                {data.can_write_team && <option value="team">The team too (read only)</option>}
              </Select>
            </Field>
            <Button type="submit" disabled={!body.trim()}>
              Add note
            </Button>
          </div>
          {error && <Notice tone="error">{error}</Notice>}
        </form>
      )}
      {data.notes.length === 0 ? (
        <EmptyState title="No notes">{canWrite ? "Notes help the next reviewer pick up where you left off." : "Your mentor's notes for the team appear here."}</EmptyState>
      ) : (
        <ul className="space-y-3">
          {data.notes.map((note) => (
            <li key={note.id} className="rounded-3xl bg-white p-5 ring-1 ring-line">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                <span>
                  {note.author} · {formatDateTime(note.created_at)}
                </span>
                <span className="flex gap-1">
                  {note.pinned && <Pill tone="orange">Pinned</Pill>}
                  <Pill tone={note.visibility === "team" ? "sky" : "slate"}>{note.visibility === "team" ? "Shared with the team" : "Staff only"}</Pill>
                </span>
              </div>
              <p className="mt-2 whitespace-pre-line text-ink">{note.body}</p>
              {canWrite && (
                <div className="mt-2 flex gap-2">
                  <Button size="sm" variant="ghost" onClick={async () => notes.setData(await api.changeNote(note.id, { pinned: !note.pinned }))}>
                    <Pin aria-hidden="true" className="size-4" /> {note.pinned ? "Unpin" : "Pin"}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      ask({
                        title: "Delete this note?",
                        explanation: "It is hidden from everyone; the activity log keeps it.",
                        confirm: "Delete",
                        tone: "danger",
                        run: (reason) => api.changeNote(note.id, { delete_reason: reason }),
                      })
                    }
                  >
                    Delete
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      {dialog}
    </div>
  );
}

// ---------- Submissions ----------

const SUBMISSION_STATUS = {
  submitted: { label: "Waiting for review", tone: "sky" },
  accepted: { label: "Accepted", tone: "green" },
  returned: { label: "Returned", tone: "orange" },
  rejected: { label: "Rejected", tone: "red" },
} as const;

/** Submissions (Phase 3 step 5): each phase's slots, uploads as versions, and the mentor's review. */
export function SubmissionsTab({ team }: { team: TeamDetail }) {
  const data = useQuery(`submissions-${team.id}`, () => api.teamSubmissions(team.id));
  if (data.error) return <Notice tone="error">{data.error}</Notice>;
  if (!data.data) return <Loading />;
  const { phases, can_upload, can_review } = data.data;
  const slots = phases.flatMap((phase) => phase.slots);
  if (slots.length === 0) return <EmptyState title="Nothing to submit yet">Your department adds submission slots, with due dates, for each phase.</EmptyState>;
  return (
    <div className="space-y-6">
      {phases
        .filter((phase) => phase.slots.length)
        .map((phase) => (
          <section key={phase.id} aria-labelledby={`phase-${phase.id}`}>
            <h3 id={`phase-${phase.id}`} className="mb-3 font-display text-base font-bold text-navy-900">
              {phase.name}
            </h3>
            <ul className="space-y-3">
              {phase.slots.map((slot) => (
                <li key={slot.id}>
                  <SlotCard team={team} slot={slot} canUpload={can_upload} canReview={can_review} onChange={data.setData} />
                </li>
              ))}
            </ul>
          </section>
        ))}
    </div>
  );
}

/**
 * Students: the team's synopsis upload, highlighted on My team and the proposal so nobody misses it. Bright while it is
 * still to upload (or was returned or rejected), calm once it is in. Nothing when the department has no synopsis slot.
 */
export function SynopsisCallout({ team }: { team: TeamDetail }) {
  const data = useQuery(`submissions-${team.id}`, () => api.teamSubmissions(team.id));
  if (!data.data) return null;
  const { phases, can_upload } = data.data;
  const slots = phases.flatMap((phase) => phase.slots.filter((slot) => slot.kind === "synopsis").map((slot) => ({ slot, phase: phase.name })));
  if (slots.length === 0) return null;
  return (
    <div className="space-y-4">
      {slots.map(({ slot, phase }) => {
        const latest = slot.versions[0];
        const todo = !latest || latest.status === "returned" || latest.status === "rejected";
        return (
          <section
            key={slot.id}
            aria-labelledby={`synopsis-${slot.id}`}
            className={`rounded-3xl p-1 ${todo ? "bg-gradient-to-r from-brand-500 to-amber-400 shadow-lg shadow-brand-500/20" : "bg-emerald-100"}`}
          >
            <div className="rounded-[1.25rem] bg-white p-4 sm:p-5">
              <div className="flex flex-wrap items-center gap-3">
                <span aria-hidden="true" className={`flex size-10 items-center justify-center rounded-2xl ${todo ? "bg-brand-500 text-white" : "bg-emerald-600 text-white"}`}>
                  <FileUp className="size-5" />
                </span>
                <div className="min-w-0 flex-1">
                  <h2 id={`synopsis-${slot.id}`} className="font-display text-lg font-bold text-navy-900">
                    {!latest ? "Upload your synopsis" : todo ? "Upload your synopsis again" : "Your synopsis is uploaded"}
                  </h2>
                  <p className="text-sm text-muted">
                    {phase} · PDF or Word (.pdf, .doc, .docx), not photos.{" "}
                    {todo ? "One member uploads it for the team; your guide and coordinator are emailed." : "Upload a new version here if you change it, until your guide accepts it."}
                  </p>
                </div>
              </div>
              <div className="mt-3">
                <SlotCard team={team} slot={slot} canUpload={can_upload} canReview={false} onChange={data.setData} />
              </div>
            </div>
          </section>
        );
      })}
    </div>
  );
}

function SlotCard({
  team,
  slot,
  canUpload,
  canReview,
  onChange,
}: {
  team: TeamDetail;
  slot: TeamSlot;
  canUpload: boolean;
  canReview: boolean;
  onChange: (data: Awaited<ReturnType<typeof api.teamSubmissions>>) => void;
}) {
  const latest = slot.versions[0];
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const closed = latest?.status === "accepted";
  const takesFile = slot.accepts !== "url";
  const takesUrl = slot.accepts !== "file";

  function choose(chosen: File | null) {
    setError(null);
    if (!chosen) return setFile(null);
    const extension = chosen.name.split(".").pop()?.toLowerCase() ?? "";
    if (!slot.allowed_types.includes(extension)) return setError(`This slot takes ${slot.allowed_types.join(", ")} files.`);
    if (chosen.size > 25 * 1024 * 1024) return setError("The file is larger than 25 MB.");
    setFile(chosen);
  }

  async function send(event: React.FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      onChange(await api.uploadSubmission(slot.id, team.id, { file, url: url.trim() || undefined }));
      setFile(null);
      setUrl("");
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return (
    <article className="rounded-3xl bg-white p-5 ring-1 ring-line">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-semibold text-ink">
            {slot.title}
            {!slot.required && <span className="ml-2 text-xs font-normal text-muted">(optional)</span>}
          </p>
          <p className="text-sm text-muted">
            {slot.due_at ? `Due ${formatDateTime(slot.due_at)}` : "No due date"}
            {!slot.late_allowed && " · no late work"}
          </p>
          {slot.instructions && <p className="mt-1 text-sm text-ink">{slot.instructions}</p>}
        </div>
        {latest ? (
          <Pill tone={SUBMISSION_STATUS[latest.status].tone}>{SUBMISSION_STATUS[latest.status].label}</Pill>
        ) : slot.overdue ? (
          <Pill tone="red">Overdue</Pill>
        ) : (
          <Pill>Not submitted</Pill>
        )}
      </div>
      {latest?.review_remark && (
        <div className="mt-3">
          <Notice tone={latest.status === "accepted" ? "success" : "warning"}>
            {latest.reviewed_by}: {latest.review_remark}
            {latest.resubmit_until && ` · upload again by ${formatDateTime(latest.resubmit_until)}`}
          </Notice>
        </div>
      )}
      {canUpload && !closed && (
        <form onSubmit={send} className="mt-4 space-y-3 rounded-2xl bg-surface p-4">
          {takesFile && (
            <label className="flex min-h-11 cursor-pointer flex-wrap items-center gap-3 rounded-2xl border-2 border-dashed border-line bg-white px-4 py-3 text-sm hover:border-navy-900/30">
              <FileUp aria-hidden="true" className="size-5 text-brand-600" />
              <span className="font-semibold text-navy-900">{file ? file.name : "Choose a file"}</span>
              <span className="text-muted">{slot.allowed_types.join(", ")} · up to 25 MB</span>
              <input type="file" className="sr-only" accept={slot.allowed_types.map((t) => `.${t}`).join(",")} onChange={(event) => choose(event.target.files?.[0] ?? null)} />
            </label>
          )}
          {takesUrl && (
            <Field id={`url-${slot.id}`} label={slot.kind === "code" ? "Repository link (GitHub, GitLab or Bitbucket)" : "Link"} optional={slot.accepts === "both"}>
              <Input id={`url-${slot.id}`} type="url" value={url} onChange={(event) => setUrl(event.target.value)} placeholder="https://" />
            </Field>
          )}
          {error && <Notice tone="error">{error}</Notice>}
          <Button type="submit" size="sm" pending={pending} disabled={!file && !url.trim()}>
            {latest ? "Upload a new version" : "Submit"}
          </Button>
        </form>
      )}
      {slot.versions.length > 0 && (
        <ul className="mt-4 space-y-2 text-sm">
          {slot.versions.map((version) => (
            <VersionRow key={version.id} version={version} canReview={canReview && version.id === latest?.id && version.status === "submitted"} onChange={onChange} />
          ))}
        </ul>
      )}
    </article>
  );
}

function VersionRow({ version, canReview, onChange }: { version: SubmissionVersion; canReview: boolean; onChange: (data: Awaited<ReturnType<typeof api.teamSubmissions>>) => void }) {
  const [remark, setRemark] = useState("");
  const [until, setUntil] = useState("");
  const [error, setError] = useState<string | null>(null);
  async function decide(decision: string) {
    setError(null);
    try {
      onChange(await api.reviewSubmission(version.id, { decision, remark: remark.trim() || null, resubmit_until: decision === "return" && until ? new Date(until).toISOString() : null }));
    } catch (failure) {
      setError(errorMessage(failure));
    }
  }
  return (
    <li className="rounded-2xl bg-surface p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>
          Version {version.version} · {version.submitted_by}, {formatDateTime(version.submitted_at)}
          {version.late && <span className="ml-2 font-semibold text-amber-800">late</span>}
        </span>
        <span className="flex flex-wrap gap-2">
          {version.file_id && (
            <Button size="sm" variant="secondary" onClick={() => void api.downloadFile(version.file_id as string, version.file_name ?? "file")}>
              <Download aria-hidden="true" className="size-4" /> {version.file_name}
            </Button>
          )}
          {version.url && (
            <a href={version.url} target="_blank" rel="noreferrer" className="inline-flex min-h-9 items-center rounded-full px-3 text-sm font-semibold text-brand-600 hover:underline">
              Open link
            </a>
          )}
        </span>
      </div>
      {canReview && (
        <div className="mt-3 space-y-2">
          <Field id={`rv-${version.id}`} label="Remark" hint="Needed to return or reject. Every member reads it.">
            <Input id={`rv-${version.id}`} value={remark} onChange={(event) => setRemark(event.target.value)} aria-describedby={`rv-${version.id}-hint`} />
          </Field>
          <Field id={`rv-until-${version.id}`} label="If returned, they may upload again until" optional>
            <Input id={`rv-until-${version.id}`} type="datetime-local" value={until} onChange={(event) => setUntil(event.target.value)} />
          </Field>
          {error && <Notice tone="error">{error}</Notice>}
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => void decide("accept")}>
              Accept
            </Button>
            <Button size="sm" variant="secondary" onClick={() => void decide("return")}>
              Return
            </Button>
            <Button size="sm" variant="ghost" className="text-critical" onClick={() => void decide("reject")}>
              Reject
            </Button>
          </div>
        </div>
      )}
    </li>
  );
}

// ---------- Timeline ----------

/** The team timeline (Phase 3 step 6): rejections first, then everything that happened, newest first. */
export function TimelineTab({ team }: { team: TeamDetail }) {
  const timeline = useQuery(`timeline-${team.id}`, () => api.timeline(team.id));
  if (timeline.error) return <Notice tone="error">{timeline.error}</Notice>;
  if (!timeline.data) return <Loading />;
  const entries: LogEntry[] = timeline.data.events.map((event, index) => ({
    id: index,
    at: event.at,
    actor_id: null,
    actor_label: event.actor,
    actor_role: event.role,
    action: event.action,
    entity_type: "team",
    entity_id: team.id,
    team_id: team.id,
    department_id: team.department_id,
    before: null,
    after: event.after,
    reason: event.reason,
    ip: null,
  }));
  return (
    <div className="space-y-5">
      {timeline.data.rejections.length > 0 && (
        <ul className="space-y-2">
          {timeline.data.rejections.map((rejection) => (
            <li key={rejection.id}>
              <Notice tone="error" title={`${rejection.label} was rejected · ${formatDateTime(rejection.rejected_at)}`}>
                {rejection.remark}
              </Notice>
            </li>
          ))}
        </ul>
      )}
      {entries.length ? <LogEntries entries={entries} /> : <EmptyState title="Nothing yet">{actionLabel("team.create")} and everything after it appears here.</EmptyState>}
    </div>
  );
}

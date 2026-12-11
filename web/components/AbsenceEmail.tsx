"use client";

import { useState } from "react";
import { CheckCircle2, Mail } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Field, Textarea } from "@/components/ui/form";
import { Notice } from "@/components/ui/Notice";
import { Panel, Pill } from "@/components/ui/Page";
import { GroupName } from "@/components/GroupName";
import { api, errorMessage } from "@/lib/api/client";
import type { AbsenceEmailResult } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const NOTE_MAX = 1000;

function plural(count: number, one: string, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`;
}

/**
 * Students marked absent (or on leave) at a review, and one button that emails each of them, their guides and the dean
 * (11 Dec 2026). A student is emailed once per review: pressing it again tells only students marked absent since.
 */
export function AbsenceEmail({ phaseId, state, onSent }: { phaseId: string; state: string; onSent?: () => void }) {
  const absences = useQuery(`absences-${phaseId}-${state}`, () => api.phaseAbsences(phaseId));
  const [includeLeave, setIncludeLeave] = useState(false);
  const [note, setNote] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<AbsenceEmailResult | null>(null);

  if (absences.error) return <Notice tone="error">{absences.error}</Notice>;
  if (!absences.data) return null;
  const data = absences.data;
  const students = data.teams.flatMap((team) => team.students.map((student) => ({ ...student, team })));
  const due = students.filter((s) => s.active && !s.emailed_at && (s.status === "absent" || includeLeave));
  const guides = new Set(due.flatMap((s) => s.team.guides.map((g) => g.name)));
  const absent = students.filter((s) => s.status === "absent").length;
  const leave = students.length - absent;
  const emailed = students.filter((s) => s.emailed_at).length;
  const who = [plural(due.length, "student"), guides.size ? plural(guides.size, "guide") : null, data.deans.length ? (data.deans.length === 1 ? "the dean" : plural(data.deans.length, "dean")) : null]
    .filter(Boolean)
    .join(", ")
    .replace(/, ([^,]*)$/, " and $1");

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const result = await api.emailAbsences(phaseId, includeLeave, note.trim() || null);
      setDone(result);
      setConfirming(false);
      setNote("");
      absences.reload();
      onSent?.();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel
      title="Absent students"
      id="absent"
      description="Students marked absent or on leave at this review. Email each of them, their guides and the dean in one go. A student is emailed once; pressing the button again tells only students marked absent since."
    >
      <div className="space-y-4">
        {!data.email_on && (
          <Notice tone="warning" title="Email is not switched on for this server">
            Everyone still gets the message in their notifications in the portal, but no email leaves the server until email (SMTP) is set up.
          </Notice>
        )}
        {students.length === 0 ? (
          <p className="text-sm text-muted">
            {state === "draft" ? "This review has not opened yet." : "Nobody has been marked absent or on leave at this review."}
          </p>
        ) : (
          <>
            <p className="text-sm text-muted">
              <span className="font-semibold text-ink">{absent}</span> absent · <span className="font-semibold text-ink">{leave}</span> on leave ·{" "}
              <span className="font-semibold text-ink">{emailed}</span> already emailed
            </p>
            <ul className="divide-y divide-line rounded-2xl ring-1 ring-line">
              {data.teams.map((team) => (
                <li key={team.team_id} className="p-4">
                  <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                    <span className="font-semibold text-ink">
                      <GroupName code={team.code} />
                    </span>
                    <span className="min-w-0 truncate text-sm text-muted">{team.title}</span>
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    {team.guides.length ? `Guide: ${team.guides.map((g) => g.name).join(", ")}` : <span className="font-semibold text-amber-800">No guide assigned, so no guide is emailed</span>}
                  </p>
                  <ul className="mt-3 space-y-2">
                    {team.students.map((student) => (
                      <li key={student.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                        <span className="font-medium text-ink">{student.name}</span>
                        {student.roll_no && <span className="tabular text-muted">{student.roll_no}</span>}
                        <Pill tone={student.status === "absent" ? "red" : "amber"}>{student.status === "absent" ? "Absent" : "On leave"}</Pill>
                        {student.emailed_at ? (
                          <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-800">
                            <CheckCircle2 aria-hidden="true" className="size-3.5" /> Emailed {formatDateTime(student.emailed_at)}
                          </span>
                        ) : !student.active ? (
                          <span className="text-xs text-muted">Account closed, not emailed</span>
                        ) : (
                          <span className="text-xs text-muted">Not emailed yet</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>

            <p className="text-sm text-muted">
              {data.deans.length ? (
                <>
                  Dean: <span className="font-semibold text-ink">{data.deans.join(", ")}</span>
                </>
              ) : (
                <span className="font-semibold text-amber-800">No dean is set for this department, so only students and guides are emailed.</span>
              )}
            </p>

            {leave > 0 && (
              <label className="flex min-h-11 items-start gap-3 rounded-2xl bg-surface p-3 text-sm ring-1 ring-line">
                <input type="checkbox" className="mt-0.5 size-4 accent-brand-600" checked={includeLeave} onChange={(event) => setIncludeLeave(event.target.checked)} />
                <span>
                  <span className="font-semibold text-ink">Also email students on leave</span>
                  <span className="block text-muted">Off by default: a student on leave usually told the department beforehand.</span>
                </span>
              </label>
            )}

            <Field id={`absence-note-${phaseId}`} label="Add a note to the emails" optional hint="For example, when and where to meet the project coordinator.">
              <Textarea id={`absence-note-${phaseId}`} rows={3} maxLength={NOTE_MAX} value={note} onChange={(event) => setNote(event.target.value)} />
            </Field>

            {error && <Notice tone="error">{error}</Notice>}
            {done && (
              <Notice tone="success" title="Sent">
                Emailed {plural(done.students, "student")}, {plural(done.guides, "guide")} and {plural(done.deans, "dean")}.
                {!done.email_on && " Email is off on this server, so they got it in their portal notifications only."}
                {done.teams_without_guide.length > 0 && ` No guide for ${done.teams_without_guide.join(", ")}.`}
              </Notice>
            )}

            {due.length === 0 ? (
              <p className="inline-flex items-center gap-2 text-sm font-semibold text-emerald-800">
                <CheckCircle2 aria-hidden="true" className="size-4" />
                {includeLeave || leave === 0 ? "Everyone has been emailed." : "Every absent student has been emailed."}
              </p>
            ) : confirming ? (
              <div className="space-y-3 rounded-2xl bg-surface p-4 ring-1 ring-line">
                <p className="text-sm text-ink">
                  Send now to {who}? Each student gets their own email; each guide and the dean get one list.
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button pending={busy} disabled={busy} onClick={() => void send()}>
                    <Mail aria-hidden="true" className="size-4" /> Send emails
                  </Button>
                  <Button variant="ghost" disabled={busy} onClick={() => setConfirming(false)}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : (
              <Button onClick={() => setConfirming(true)}>
                <Mail aria-hidden="true" className="size-4" /> Email {who}
              </Button>
            )}
          </>
        )}

        {data.sent.length > 0 && (
          <div>
            <h3 className="text-sm font-semibold text-ink">Sent before</h3>
            <ul className="mt-2 space-y-1 text-sm text-muted">
              {data.sent.map((item) => (
                <li key={item.at}>
                  {formatDateTime(item.at)} by {item.by}: {plural(item.students, "student")}, {plural(item.recipients, "email")} in all
                  {item.include_leave ? " (with students on leave)" : ""}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Panel>
  );
}

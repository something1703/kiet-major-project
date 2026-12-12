"use client";

import { useState } from "react";
import { BellRing, CheckCircle2, Mail } from "lucide-react";
import { GroupName } from "@/components/GroupName";
import { Button } from "@/components/ui/Button";
import { Field, Textarea } from "@/components/ui/form";
import { Notice } from "@/components/ui/Notice";
import { Panel, Pill } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { MarkingReminderResult } from "@/lib/api/types";
import { count, formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

const NOTE_MAX = 1000;

/**
 * Judges and guides who still have marks to give at a review (12 Dec 2026), and one button that emails each chosen person
 * what they owe, and the dean and the sender the whole list. It can be sent again whenever marking drags on.
 */
export function PendingMarking({ phaseId, state, onSent }: { phaseId: string; state: string; onSent?: () => void }) {
  const pending = useQuery(`pending-marks-${phaseId}-${state}`, () => api.pendingMarks(phaseId));
  // Who is left out; everyone else is chosen, so people who become pending later are chosen too.
  const [skipped, setSkipped] = useState<Set<string>>(new Set());
  const [note, setNote] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<MarkingReminderResult | null>(null);

  if (pending.error) return <Notice tone="error">{pending.error}</Notice>;
  if (!pending.data) return null;
  const data = pending.data;
  const people = data.people.filter((person) => person.active);
  const chosen = people.filter((person) => !skipped.has(person.person_id));
  // Each student once, though both a judge and their guide may still owe their marks.
  const students = new Set(data.people.flatMap((person) => person.teams.flatMap((team) => team.students.map((student) => student.id)))).size;
  const guides = data.people.filter((person) => person.teams.some((team) => team.as === "guide")).length;
  const judges = data.people.filter((person) => person.teams.some((team) => team.as === "judge")).length;
  const dean = data.deans.length ? (data.deans.length === 1 ? `the dean (${data.deans[0]})` : `the deans (${data.deans.join(", ")})`) : null;
  const closedOver = state === "published";

  function toggle(id: string, on: boolean) {
    setSkipped((current) => {
      const next = new Set(current);
      if (on) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const everyone = chosen.length === people.length;
      const result = await api.emailPendingMarks(phaseId, everyone ? null : chosen.map((person) => person.person_id), note.trim() || null);
      setDone(result);
      setConfirming(false);
      setNote("");
      pending.reload();
      onSent?.();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel
      title="Faculty with marks still to give"
      id="pending-marks"
      description="Every judge and guide whose marks for this review are not all in, and the students they still have to mark. Email each of them a reminder; the dean and you get the whole list. You can send it again later."
    >
      <div className="space-y-4">
        {!data.email_on && (
          <Notice tone="warning" title="Email is not switched on for this server">
            Everyone still gets the reminder in their notifications in the portal, but no email leaves the server until email (SMTP) is set up.
          </Notice>
        )}
        {data.people.length === 0 ? (
          <p className="inline-flex items-center gap-2 text-sm font-semibold text-emerald-800">
            <CheckCircle2 aria-hidden="true" className="size-4" />
            {state === "draft" ? "This review has not opened yet." : "Every judge and guide has given their marks for this review."}
          </p>
        ) : (
          <>
            <section aria-label="Marks still to give at a glance" className="grid grid-cols-3 gap-3">
              {[
                { label: "Guides", value: guides },
                { label: "Judges", value: judges },
                { label: "Students to mark", value: students },
              ].map((item) => (
                <div key={item.label} className="rounded-2xl bg-surface p-3 ring-1 ring-line">
                  <p className="text-xs font-semibold text-muted">{item.label}</p>
                  <p className="font-display text-2xl font-bold tabular text-navy-900">{item.value}</p>
                </div>
              ))}
            </section>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
              <span className="text-muted">
                {chosen.length} of {count(people.length, "person", "people")} chosen
              </span>
              <button type="button" className="min-h-9 font-semibold text-brand-700 underline-offset-2 hover:underline" onClick={() => setSkipped(new Set())}>
                Choose all
              </button>
              <button
                type="button"
                className="min-h-9 font-semibold text-brand-700 underline-offset-2 hover:underline"
                onClick={() => setSkipped(new Set(people.map((person) => person.person_id)))}
              >
                Clear
              </button>
            </div>

            <ul className="divide-y divide-line rounded-2xl ring-1 ring-line">
              {data.people.map((person) => (
                <li key={person.person_id} className="p-4">
                  <label className="flex items-start gap-3">
                    <input
                      type="checkbox"
                      className="mt-1 size-4 accent-brand-600"
                      disabled={!person.active}
                      checked={person.active && !skipped.has(person.person_id)}
                      onChange={(event) => toggle(person.person_id, event.target.checked)}
                    />
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                        <span className="font-semibold text-ink">{person.name}</span>
                        <span className="truncate text-xs text-muted">{person.email}</span>
                      </span>
                      <span className="mt-0.5 block text-xs">
                        {!person.active ? (
                          <span className="text-muted">Account closed, not emailed</span>
                        ) : person.reminded_at ? (
                          <span className="font-semibold text-emerald-800">Last reminded {formatDateTime(person.reminded_at)}</span>
                        ) : (
                          <span className="text-muted">Not reminded yet</span>
                        )}
                      </span>
                    </span>
                  </label>
                  <ul className="mt-3 space-y-2 pl-7">
                    {person.teams.map((team) => (
                      <li key={`${team.as}-${team.team_id}`} className="text-sm">
                        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                          <Pill tone={team.as === "guide" ? "sky" : "navy"}>{team.as === "guide" ? "Guide" : "Judge"}</Pill>
                          <span className="font-semibold text-ink">
                            <GroupName code={team.code} />
                          </span>
                          {team.title && <span className="min-w-0 truncate text-xs text-muted">{team.title}</span>}
                        </span>
                        <span className="mt-1 block text-xs text-muted">
                          {team.students.length === 0 ? (
                            <span className="font-semibold text-orange-700">Every mark is in; the sheet is not submitted yet</span>
                          ) : (
                            <>
                              {count(team.students.length, "student")} to mark:{" "}
                              {team.students.map((student, index) => (
                                <span key={student.id}>
                                  {index > 0 && "; "}
                                  <span className="text-ink">{student.name}</span>
                                  {student.roll_no && ` (${student.roll_no})`}
                                  {student.absent && <span className="font-semibold text-red-700"> absent</span>}
                                </span>
                              ))}
                            </>
                          )}
                        </span>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>

            {data.teams_without_guide.length > 0 && (
              <p className="text-sm font-semibold text-amber-800">
                No guide assigned, so nobody gives the guide&apos;s marks: {data.teams_without_guide.join(", ")}. Assign a guide on the team&apos;s page.
              </p>
            )}
            <p className="text-sm text-muted">
              {dean ? (
                <>
                  The whole list goes to <span className="font-semibold text-ink">{dean}</span> and to you.
                </>
              ) : (
                <span className="font-semibold text-amber-800">No dean is set for this department, so the whole list goes to you only.</span>
              )}
            </p>

            <Field id={`marking-note-${phaseId}`} label="Add a note to the emails" optional hint="For example, the last day to give marks.">
              <Textarea id={`marking-note-${phaseId}`} rows={3} maxLength={NOTE_MAX} value={note} onChange={(event) => setNote(event.target.value)} />
            </Field>

            {error && <Notice tone="error">{error}</Notice>}
            {done && (
              <Notice tone="success" title="Reminders sent">
                Emailed {count(done.people, "faculty member")}, and the list to {done.deans ? `${count(done.deans, "dean")} and ` : ""}you.
                {!done.email_on && " Email is off on this server, so they got it in their portal notifications only."}
              </Notice>
            )}

            {closedOver ? (
              <p className="text-sm text-muted">The results of this review are published, so no reminders are sent.</p>
            ) : chosen.length === 0 ? (
              <p className="text-sm text-muted">Choose at least one person to remind.</p>
            ) : confirming ? (
              <div className="space-y-3 rounded-2xl bg-surface p-4 ring-1 ring-line">
                <p className="text-sm text-ink">
                  Send a reminder to {count(chosen.length, "faculty member")} now? Each gets one email listing their teams and students; {dean ?? "you"}
                  {dean ? " and you get" : " get"} the whole list.
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button pending={busy} disabled={busy} onClick={() => void send()}>
                    <Mail aria-hidden="true" className="size-4" /> Send reminders
                  </Button>
                  <Button variant="ghost" disabled={busy} onClick={() => setConfirming(false)}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : (
              <Button onClick={() => setConfirming(true)}>
                <BellRing aria-hidden="true" className="size-4" /> Remind {count(chosen.length, "faculty member")}
                {dean ? " and send the list to the dean" : ""}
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
                  {formatDateTime(item.at)} by {item.by}: {count(item.people, "faculty member")}, {count(item.recipients, "email")} in all
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Panel>
  );
}

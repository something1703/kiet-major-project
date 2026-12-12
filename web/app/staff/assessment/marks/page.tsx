"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ChevronLeft, History, Pencil } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { SignedIn } from "@/components/SignedIn";
import { Button } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/form";
import { Loading, Notice } from "@/components/ui/Notice";
import { PageHeader, Panel, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api, errorMessage } from "@/lib/api/client";
import type { AllMarks, StudentResult } from "@/lib/api/types";
import { formatDateTime, groupName } from "@/lib/format";
import { RemarksTable } from "@/components/teams/MarksTab";
import { useQuery } from "@/lib/use-query";

const ROLE = { judge: "Judge", guide: "Guide", judge_and_guide: "Judge and guide", admin: "Super admin", other: "Assessor" } as const;

/** Every judge's marks and remarks for one team, and a super admin's correction of one of them (with a reason, kept as
 *  history). The team's guide and the coordinators read it without correcting (12 Dec 2026). */
export default function TeamMarksPage() {
  return (
    <SignedIn area="staff">
      <AppShell>
        <Suspense fallback={<Loading />}>
          <FromQuery />
        </Suspense>
      </AppShell>
    </SignedIn>
  );
}

function FromQuery() {
  const params = useSearchParams();
  const phase = params.get("phase");
  const team = params.get("team");
  if (!phase || !team) return <Notice tone="error">Open this page from Assessment, Marking progress.</Notice>;
  return <TeamMarks phaseId={phase} teamId={team} />;
}

/** Students absent or on leave at the review: the judges do not mark them, their guide gives every mark (11 Dec 2026). */
function Absentees({ d }: { d: AllMarks }) {
  const canCorrect = Boolean(d.can_correct);
  const away = d.students.filter((s) => s.attendance === "absent" || s.attendance === "leave");
  if (away.length === 0) return null;
  const guide = d.guides?.length ? d.guides.join(", ") : null;
  const criteria = d.components.flatMap((c) => c.criteria);
  const done = (student: string) => criteria.every((k) => d.marks.some((m) => m.criterion_id === k.id && m.student_id === student));
  const missing = away.filter((s) => !done(s.id));
  const whole = away.length === d.students.length;
  return (
    <div className="mb-6">
    <Notice
      tone={missing.length ? "warning" : "success"}
      title={whole ? `The whole team was absent (${away.length} students)` : `${away.length} of ${d.students.length} students absent or on leave`}
    >
      <p>
        {guide ? (
          <>
            Their guide, <span className="font-semibold">{guide}</span>, gives every mark for them, from Marking under &quot;As guide&quot;.
            {canCorrect && " You can give or correct them too."}
          </>
        ) : (
          "This team has no guide assigned. You can give their marks yourself, or assign a supervisor on the team's page."
        )}{" "}
        {missing.length ? `Still to mark: ${missing.map((s) => s.name).join(", ")}.` : "All of them are marked."}
      </p>
      {missing.length > 0 && d.phase.state !== "open" && (
        <p className="mt-2 font-semibold">
          Marking for this review is {d.phase.state}, so the guide cannot give these marks now. Open marking again on the Assessment page
          (Reopen) to let them.
        </p>
      )}
      {canCorrect && missing.length > 0 && d.phase.state === "open" && (
        <p className="mt-2">
          <Link className="font-semibold underline" href={`/staff/score/?phase=${d.phase.id}&team=${d.team.id}`}>
            Give the marks of {missing.length === 1 ? missing[0].name : "the students still to mark"}
          </Link>{" "}
          (your marks count only where the guide has given none).
        </p>
      )}
      <ul className="mt-2 list-disc pl-5">
        {away.map((s) => (
          <li key={s.id}>
            {s.name}
            {s.roll_no ? ` (${s.roll_no})` : ""}: {s.attendance === "leave" ? "on leave" : "absent"}, {done(s.id) ? "marked" : "not marked yet"}
          </li>
        ))}
      </ul>
    </Notice>
    </div>
  );
}

type Cell = { markId: string; assessorId: string; assessor: string; criterionId: string; criterion: string; max: string; studentId: string; student: string; value: string };

function TeamMarks({ phaseId, teamId }: { phaseId: string; teamId: string }) {
  const data = useQuery(`all-marks-${phaseId}-${teamId}`, () => api.allMarks(phaseId, teamId));
  // The computed scores (average of the judges, by the same code as the Excel file and published results).
  const results = useQuery(`live-results-${phaseId}-${teamId}-${data.data?.marks.map((m) => m.version).join(".") ?? ""}`, () =>
    api.liveResults(phaseId, teamId),
  );
  const [editing, setEditing] = useState<Cell | null>(null);
  if (data.error) return <Notice tone="error">{data.error}</Notice>;
  if (!data.data) return <Loading />;
  const d = data.data;
  const criteria = d.components.flatMap((c) => c.criteria.map((k) => ({ ...k, component: c.name })));
  const mark = (assessor: string, criterion: string, student: string) =>
    d.marks.find((m) => m.assessor_id === assessor && m.criterion_id === criterion && m.student_id === student);
  const changed = d.marks.filter((m) => m.history.length > 0);
  const canCorrect = Boolean(d.can_correct);
  const remarks = (d.remarks ?? []).map((r, i) => {
    return {
      key: `${r.assessor_id}-${r.component_id}-${r.student_id ?? "team"}-${i}`,
      by: r.by,
      role: r.role ? ROLE[r.role] : undefined,
      remark: r.remark,
      part: d.components.find((c) => c.id === r.component_id)?.name ?? "",
      student: r.student_id ? (d.students.find((s) => s.id === r.student_id)?.name ?? null) : null,
    };
  });
  return (
    <>
      <Link
        href="/staff/assessment/"
        onClick={(event) => {
          // Back to the same run, review and tab (kept in the Assessment page's address), not a fresh choice.
          if (window.history.length > 1) {
            event.preventDefault();
            window.history.back();
          }
        }}
        className="mb-4 inline-flex items-center gap-1 text-sm font-semibold text-navy-900 hover:underline"
      >
        <ChevronLeft aria-hidden="true" className="size-4" /> Back
      </Link>
      <PageHeader
        eyebrow={`${d.phase.name} · ${d.team.code}`}
        title={`${groupName(d.team.code)} marks`}
        description={
          canCorrect
            ? `${d.team.title || "No title yet"}. Every judge's and the guide's marks and remarks, as they gave them. A correction needs a reason; the old value, the reason and your name are kept and shown below.`
            : `${d.team.title || "No title yet"}. Every judge's and the guide's marks and remarks, as they gave them, and any change made after marking. You can read them here; only a super admin corrects another person's mark.`
        }
      />
      {canCorrect && d.phase.state === "open" && (
        <p className="mb-4 text-sm text-ink">
          A judge or the guide has not marked?{" "}
          <Link className="font-semibold text-navy-900 underline" href={`/staff/score/?phase=${d.phase.id}&team=${d.team.id}`}>
            Give the marks yourself
          </Link>{" "}
          on the team&apos;s marking sheet.
        </p>
      )}
      {canCorrect && d.phase.state === "published" && (
        <Notice tone="warning" title="Results are published">
          You can still correct a mark. Students keep seeing the published results until you publish this phase again on the Assessment
          page.
        </Notice>
      )}
      <Absentees d={d} />
      {d.assessors.length === 0 ? (
        <div className="space-y-6">
          <Notice tone="info">
            {d.students.length > 0 && d.students.every((s) => s.attendance === "absent" || s.attendance === "leave")
              ? canCorrect
                ? "Nobody has marked this team yet. The whole team was absent, so the judges had nothing to mark: every mark comes from the guide or from you. You can give their marks yourself, or correct the guide's once given, with a reason."
                : "Nobody has marked this team yet. The whole team was absent, so the judges had nothing to mark: every mark comes from the guide."
              : "Nobody has marked this team yet."}
          </Notice>
          {remarks.length > 0 && (
            <Panel title={`Remarks (${remarks.length})`} id="remarks">
              <RemarksTable remarks={remarks} />
            </Panel>
          )}
        </div>
      ) : (
        <div className="space-y-6">
          {results.data && <SideBySide d={d} results={results.data} />}
          {results.error && <Notice tone="error">{results.error}</Notice>}
          <Panel title={`Remarks (${remarks.length})`} id="remarks" description="What each judge and the guide wrote, on the whole team or on one student.">
            {remarks.length === 0 ? <p className="text-sm text-muted">No remarks yet.</p> : <RemarksTable remarks={remarks} />}
          </Panel>
          <h2 className="pt-2 font-display text-lg font-bold text-navy-900">
            Each judge&apos;s and guide&apos;s marks{canCorrect ? " (tap a mark to correct it)" : ""}
          </h2>
          {d.assessors.map((assessor) => {
            // Only the parts this person marked: a guide's table has the guide's part, a judge's the judges' parts.
            const own = criteria.filter((k) => {
              const part = d.components.find((c) => c.criteria.some((x) => x.id === k.id));
              return part?.criteria.some((x) => d.marks.some((m) => m.assessor_id === assessor.id && m.criterion_id === x.id));
            });
            return (
            <Panel
              key={assessor.id}
              title={`${assessor.name} · ${ROLE[assessor.role ?? "other"]}`}
              id={`assessor-${assessor.id}`}
              description={assessor.submitted_at ? `Submitted ${formatDateTime(assessor.submitted_at)}` : "Not submitted yet"}
            >
              <TableFrame label={`${assessor.name}'s marks`}>
                <thead>
                  <tr>
                    <th scope="col" className={thClass}>Student</th>
                    {own.map((k) => (
                      <th key={k.id} scope="col" className={thClass}>
                        {k.title} <span className="font-normal text-muted">/ {Number(k.max_marks)}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {d.students.map((student) => (
                    <tr key={student.id}>
                      <th scope="row" className={`${tdClass} text-left font-semibold`}>
                        {student.name}
                        <span className="block text-xs font-normal text-muted">{student.roll_no}</span>
                      </th>
                      {own.map((k) => {
                        const m = mark(assessor.id, k.id, student.id);
                        if (!m) return <td key={k.id} className={`${tdClass} text-muted`}>—</td>;
                        if (!canCorrect)
                          return (
                            <td key={k.id} className={`${tdClass} tabular font-semibold text-navy-900`}>
                              {Number(m.value)}
                              {m.history.length > 0 && <History aria-label="Changed after marking" className="ml-1.5 inline size-3.5 text-brand-500" />}
                            </td>
                          );
                        return (
                          <td key={k.id} className={`${tdClass} tabular`}>
                            <button
                              type="button"
                              onClick={() =>
                                setEditing({
                                  markId: m.id,
                                  assessorId: assessor.id,
                                  assessor: assessor.name,
                                  criterionId: k.id,
                                  criterion: k.title,
                                  max: k.max_marks,
                                  studentId: student.id,
                                  student: student.name,
                                  value: m.value,
                                })
                              }
                              className="inline-flex min-h-9 items-center gap-1.5 rounded-lg px-2 font-semibold text-navy-900 hover:bg-surface disabled:cursor-default disabled:hover:bg-transparent"
                              aria-label={`Correct ${assessor.name}'s mark for ${student.name}, ${k.title}: ${Number(m.value)}`}
                            >
                              {Number(m.value)}
                              {m.history.length > 0 && <History aria-hidden="true" className="size-3.5 text-brand-500" />}
                              <Pencil aria-hidden="true" className="size-3 text-muted" />
                            </button>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </TableFrame>
            </Panel>
            );
          })}
          {changed.length > 0 && (
            <Panel title="Changes after marking" id="history">
              <ul className="space-y-2 text-sm">
                {changed.flatMap((m) =>
                  m.history.map((h, i) => {
                    const student = d.students.find((s) => s.id === m.student_id)?.name ?? "";
                    const criterion = criteria.find((k) => k.id === m.criterion_id)?.title ?? "";
                    const assessor = d.assessors.find((a) => a.id === m.assessor_id)?.name ?? "";
                    return (
                      <li key={`${m.id}-${i}`}>
                        <span className="font-semibold">{student}</span>, {criterion} ({assessor}&apos;s mark): {h.old === null ? "—" : Number(h.old)} →{" "}
                        {h.new === null ? "removed" : Number(h.new)} by {h.by}, {formatDateTime(h.at)}. <span className="text-muted">Reason: {h.reason}</span>
                      </li>
                    );
                  }),
                )}
              </ul>
            </Panel>
          )}
        </div>
      )}
      {editing && canCorrect && (
        <Correction
          cell={editing}
          phaseId={phaseId}
          teamId={teamId}
          onClose={() => setEditing(null)}
          onDone={() => {
            setEditing(null);
            data.reload();
          }}
        />
      )}
    </>
  );
}

/**
 * Per student: each judge's mark per criterion next to the score that counts (their average, worked out on the server),
 * the part totals and the total. A criterion not yet marked by everyone who must mark it says so; nothing is filled in.
 */
function SideBySide({ d, results }: { d: AllMarks; results: StudentResult[] }) {
  const value = (assessor: string, criterion: string, student: string) =>
    d.marks.find((m) => m.assessor_id === assessor && m.criterion_id === criterion && m.student_id === student)?.value;
  const show = (v: string | null | undefined) => (v === null || v === undefined ? null : String(Number(v)));
  // Each part's own markers, from who marked it in this team: the judges for the judges' parts, the guide for the
  // guide's part (and the guide in every part for a student who was absent). The two are never mixed in one column.
  const markers = (part: StudentResult["components"][number]) =>
    d.assessors.filter((a) => d.marks.some((m) => m.assessor_id === a.id && part.criteria.some((k) => k.id === m.criterion_id)));
  return (
    <Panel
      title="Side by side"
      id="side-by-side"
      description="Each part with the marks of the people who give it: the judges' parts with each judge's mark, the guide's part with the guide's. The score is the average of the judges (one mark from the guide). A student absent at the review is marked by their guide."
    >
      <div className="grid gap-4 xl:grid-cols-2">
        {results.map((student) => (
          <section key={student.student_id} aria-label={student.name} className="rounded-2xl bg-surface p-4 ring-1 ring-line">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="font-semibold text-navy-900">
                {student.name} <span className="text-xs font-normal text-muted">{student.roll_no}</span>
                {student.absent && <span className="ml-2 text-xs font-semibold text-amber-800">{student.on_leave ? "On leave" : "Absent"} · marked by guide</span>}
              </p>
              <p className="text-sm font-bold tabular text-navy-900">
                {student.rejected
                  ? "Rejected"
                  : student.complete && student.total !== null
                    ? `${show(student.total)} / ${show(student.max_marks)}`
                    : student.absent
                      ? "Awaiting guide's marks"
                      : "Awaiting marks"}
              </p>
            </div>
            <div className="mt-3 space-y-3">
              {student.components.map((part) => (
                <PartTable key={part.id} part={part} studentId={student.student_id} markers={markers(part)} value={value} show={show} />
              ))}
            </div>
          </section>
        ))}
      </div>
    </Panel>
  );
}

function PartTable({
  part,
  studentId,
  markers,
  value,
  show,
}: {
  part: StudentResult["components"][number];
  studentId: string;
  markers: AllMarks["assessors"];
  value: (assessor: string, criterion: string, student: string) => string | undefined;
  show: (v: string | null | undefined) => string | null;
}) {
  const guidePart = markers.length > 0 && markers.every((a) => a.role === "guide" || a.role === "admin");
  return (
    <div className="overflow-x-auto rounded-xl bg-white p-3 ring-1 ring-line">
      <table className="w-full min-w-[380px] text-sm">
        <caption className="pb-1 text-left text-xs font-semibold uppercase tracking-wider text-muted">
          {part.name} · {guidePart ? "guide" : "judges"}
        </caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="py-1 pr-2 font-semibold">Criterion</th>
            {markers.map((a) => (
              <th key={a.id} scope="col" className="px-2 py-1 text-right font-semibold">
                {a.name}
                {a.role && a.role !== "judge" && <span className="block font-normal">{ROLE[a.role]}</span>}
              </th>
            ))}
            <th scope="col" className="py-1 pl-2 text-right font-semibold text-navy-900">Score</th>
          </tr>
        </thead>
        <tbody>
          {part.criteria.map((k) => (
            <tr key={k.id} className="border-t border-line/70">
              <th scope="row" className="py-1.5 pr-2 text-left font-normal text-ink">
                {k.title} <span className="text-xs text-muted">/ {show(k.max_marks)}</span>
              </th>
              {markers.map((a) => (
                <td key={a.id} className="px-2 py-1.5 text-right tabular text-ink">
                  {show(value(a.id, k.id, studentId)) ?? <span className="text-muted">–</span>}
                </td>
              ))}
              <td className="py-1.5 pl-2 text-right font-semibold tabular text-navy-900">
                {k.score !== null ? show(k.score) : <span className="text-xs font-normal text-orange-700">{`${k.given} of ${k.required} marked`}</span>}
              </td>
            </tr>
          ))}
          <tr className="border-t border-line">
            <th scope="row" colSpan={markers.length + 1} className="py-1.5 pr-2 text-left font-semibold text-navy-900">
              {part.name}
            </th>
            <td className="py-1.5 pl-2 text-right font-bold tabular text-navy-900">
              {part.score !== null ? `${show(part.score)} / ${show(part.max_marks)}` : <span className="text-xs font-normal text-orange-700">Awaiting</span>}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function Correction({ cell, phaseId, teamId, onClose, onDone }: { cell: Cell; phaseId: string; teamId: string; onClose: () => void; onDone: () => void }) {
  const [value, setValue] = useState(String(Number(cell.value)));
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const number = Number(value);
  const valid = value.trim() !== "" && !Number.isNaN(number) && number >= 0 && number <= Number(cell.max) && number !== Number(cell.value);
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="correct-title" className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/40 p-4">
      <form
        className="w-full max-w-lg space-y-4 rounded-3xl bg-white p-6 shadow-xl"
        onSubmit={async (event) => {
          event.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await api.correctMark({
              phase_id: phaseId,
              team_id: teamId,
              criterion_id: cell.criterionId,
              student_id: cell.studentId,
              assessor_id: cell.assessorId,
              value: String(number),
              reason: reason.trim(),
            });
            onDone();
          } catch (failure) {
            setError(errorMessage(failure));
          } finally {
            setBusy(false);
          }
        }}
      >
        <h2 id="correct-title" className="text-lg font-bold text-navy-900">
          Correct {cell.assessor}&apos;s mark
        </h2>
        <p className="text-sm text-muted">
          {cell.student}, {cell.criterion}: now {Number(cell.value)} of {Number(cell.max)}. The original value, your reason and your name are kept in the
          team&apos;s history and the activity log.
        </p>
        <Field id="correct-value" label={`New mark (0 to ${Number(cell.max)})`}>
          <Input id="correct-value" type="number" inputMode="decimal" step="0.5" min={0} max={Number(cell.max)} value={value} onChange={(event) => setValue(event.target.value)} required />
        </Field>
        <Field id="correct-reason" label="Reason" hint="At least 10 characters, for example what the judge asked to change.">
          <Input id="correct-reason" value={reason} onChange={(event) => setReason(event.target.value)} required minLength={10} maxLength={2000} />
        </Field>
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={!valid || reason.trim().length < 10 || busy}>
            {busy ? "Saving…" : "Save correction"}
          </Button>
        </div>
      </form>
    </div>
  );
}

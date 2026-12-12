"use client";

import Link from "next/link";
import { Loading, Notice } from "@/components/ui/Notice";
import { Panel, Pill, TableFrame, tdClass, thClass } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { StudentResult, TeamDetail, TeamMarks } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

type Review = TeamMarks["phases"][number];

const REVIEW_STATE: Record<string, { label: string; tone: "orange" | "sky" | "green" }> = {
  open: { label: "Marking now", tone: "orange" },
  closed: { label: "Closed, not published", tone: "sky" },
  published: { label: "Published", tone: "green" },
};

const MARKER_STATE: Record<Review["markers"][number]["state"], { label: string; tone: "green" | "orange" | "slate" }> = {
  submitted: { label: "Submitted", tone: "green" },
  marking: { label: "Marking", tone: "orange" },
  not_started: { label: "Not started", tone: "slate" },
};

/** "8.50" → "8.5"; marks arrive as decimal strings. */
const show = (value: string) => String(Number(value));

/** Staff: the team's marks in every review that has opened (today's presentation and any later one). Read only. */
export function MarksTab({ team }: { team: TeamDetail }) {
  const marks = useQuery(`team-marks-${team.id}`, () => api.teamMarks(team.id));
  if (marks.error) return <Notice tone="error">{marks.error}</Notice>;
  if (!marks.data) return <Loading />;
  if (marks.data.phases.length === 0)
    return (
      <Notice title="No marks yet">
        Marks appear here once the department opens a review for this team, such as a presentation. Nothing is shown until then.
      </Notice>
    );
  return (
    <div className="space-y-6">
      {marks.data.phases.map((review) => (
        <ReviewMarks key={review.id} review={review} teamId={team.id} canSeeEachJudge={Boolean(marks.data?.can_see_each)} />
      ))}
    </div>
  );
}

function ReviewMarks({ review, teamId, canSeeEachJudge }: { review: Review; teamId: string; canSeeEachJudge: boolean }) {
  const state = REVIEW_STATE[review.state] ?? REVIEW_STATE.open;
  // Every student has the same parts; take the names and maximums from the first.
  const parts = review.students[0]?.components ?? [];
  const max = review.students[0]?.max_marks;
  const remarks = uniqueRemarks(review.students);
  const rejected = review.students[0]?.rejected;
  return (
    <Panel
      title={review.name}
      id={`review-${review.id}`}
      description={
        <span className="flex flex-wrap items-center gap-2">
          <Pill tone={state.tone}>{state.label}</Pill>
          {review.published_at && review.state === "published" && <span>on {formatDateTime(review.published_at)}</span>}
          {review.state !== "published" && <span>Students see these marks only after the results are published.</span>}
        </span>
      }
      actions={
        canSeeEachJudge && (
          <Link href={`/staff/assessment/marks/?phase=${review.id}&team=${teamId}`} className="text-sm font-semibold text-brand-600 hover:underline">
            Each judge&apos;s marks and remarks
          </Link>
        )
      }
    >
      {rejected && (
        <Notice tone="warning" title="This attempt was rejected">
          {rejected}
        </Notice>
      )}

      <div className="mb-4">
        <h3 className="mb-2 text-sm font-semibold text-navy-900">Who marks</h3>
        {review.markers.length === 0 ? (
          <p className="text-sm text-muted">No judge is assigned to this team yet.</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {review.markers.map((marker) => (
              <li key={marker.name} className="inline-flex items-center gap-2 rounded-full bg-surface py-1 pl-3 pr-1 text-sm ring-1 ring-line">
                <span className="text-ink">{marker.name}</span>
                <Pill tone={MARKER_STATE[marker.state].tone}>{MARKER_STATE[marker.state].label}</Pill>
              </li>
            ))}
          </ul>
        )}
      </div>

      {review.students.length === 0 ? (
        <p className="text-sm text-muted">The team has no members.</p>
      ) : (
        <TableFrame label={`${review.name} marks`} minWidth="min-w-[560px]">
          <thead>
            <tr>
              <th scope="col" className={thClass}>
                Student
              </th>
              {parts.map((part) => (
                <th key={part.id} scope="col" className={`${thClass} text-right`}>
                  {part.name} <span className="font-normal normal-case text-muted">/ {show(part.max_marks)}</span>
                </th>
              ))}
              <th scope="col" className={`${thClass} text-right`}>
                Total {max && <span className="font-normal normal-case text-muted">/ {show(max)}</span>}
              </th>
            </tr>
          </thead>
          <tbody>
            {review.students.map((student) => (
              <tr key={student.student_id}>
                <td className={tdClass}>
                  <span className="block font-semibold text-ink">{student.name}</span>
                  <span className="text-xs text-muted">{student.roll_no}</span>
                </td>
                {student.on_leave || student.absent ? (
                  <td colSpan={parts.length + 1} className={`${tdClass} text-right`}>
                    <Pill tone={student.on_leave ? "sky" : "red"}>{student.on_leave ? "On leave" : "Absent"}</Pill>
                    <span className="ml-2 text-xs text-muted">no marks</span>
                  </td>
                ) : (
                  <>
                    {student.components.map((part) => (
                      <td key={part.id} className={`${tdClass} text-right tabular`}>
                        {part.score !== null ? <span className="font-semibold text-ink">{show(part.score)}</span> : <Waiting part={part} />}
                      </td>
                    ))}
                    <td className={`${tdClass} text-right tabular`}>
                      {student.total !== null && student.complete ? (
                        <span className="font-display text-base font-bold text-navy-900">{show(student.total)}</span>
                      ) : (
                        <span className="text-xs font-semibold text-orange-700">Waiting for marks</span>
                      )}
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </TableFrame>
      )}

      <div className="mt-6">
        <h3 className="mb-2 text-sm font-semibold text-navy-900">Remarks from the panel and the guide ({remarks.length})</h3>
        {remarks.length === 0 ? (
          <p className="text-sm text-muted">No remarks yet.</p>
        ) : (
          <RemarksTable remarks={remarks} />
        )}
      </div>
    </Panel>
  );
}

/** Who wrote each remark, on which part, about whom: a table, so the panel's remarks are read at a glance (12 Dec 2026). */
export function RemarksTable({ remarks }: { remarks: { key: string; by: string; role?: string; remark: string; part: string; student: string | null }[] }) {
  return (
    <TableFrame label="Remarks" minWidth="min-w-[560px]">
      <thead>
        <tr>
          <th scope="col" className={thClass}>
            By
          </th>
          <th scope="col" className={thClass}>
            Part
          </th>
          <th scope="col" className={thClass}>
            About
          </th>
          <th scope="col" className={thClass}>
            Remark
          </th>
        </tr>
      </thead>
      <tbody>
        {remarks.map((remark) => (
          <tr key={remark.key}>
            <td className={`${tdClass} whitespace-nowrap`}>
              <span className="font-semibold text-ink">{remark.by}</span>
              {remark.role && <span className="block text-xs text-muted">{remark.role}</span>}
            </td>
            <td className={`${tdClass} whitespace-nowrap`}>{remark.part}</td>
            <td className={`${tdClass} whitespace-nowrap`}>{remark.student ?? "Whole team"}</td>
            <td className={`${tdClass} text-ink`}>{remark.remark}</td>
          </tr>
        ))}
      </tbody>
    </TableFrame>
  );
}

/** A part still waiting: how many of the markers it needs have marked it so far. */
function Waiting({ part }: { part: StudentResult["components"][number] }) {
  const required = Math.max(0, ...part.criteria.map((criterion) => criterion.required));
  const given = part.criteria.length ? Math.min(...part.criteria.map((criterion) => criterion.given)) : 0;
  return (
    <span className="text-xs text-muted">
      {given} of {required} marked
    </span>
  );
}

/** Remarks for the whole team repeat under every student; list each once. */
function uniqueRemarks(students: StudentResult[]) {
  const seen = new Map<string, { key: string; by: string; remark: string; part: string; student: string | null }>();
  for (const student of students)
    for (const part of student.components)
      for (const remark of part.remarks) {
        const key = `${part.id}|${remark.by}|${remark.remark}|${remark.for_student ? student.student_id : ""}`;
        if (!seen.has(key)) seen.set(key, { key, by: remark.by, remark: remark.remark, part: part.name, student: remark.for_student ? student.name : null });
      }
  return [...seen.values()];
}

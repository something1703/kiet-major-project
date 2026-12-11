"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { UserX } from "lucide-react";
import { Dialog } from "@/components/ui/Dialog";
import { Notice } from "@/components/ui/Notice";
import { Pill } from "@/components/ui/Page";
import { api } from "@/lib/api/client";
import type { TeamAbsence } from "@/lib/api/types";
import { count, formatDateTime, formatDay, groupName } from "@/lib/format";
import { useQuery } from "@/lib/use-query";

/*
 * Absences at a review (9 Dec 2026). Worked out by the server from attendance on every load, so a judge's correction
 * (absent back to present) takes the alert away at once. Nothing here changes data.
 */

const WORD = { absent: "Absent", leave: "On leave" } as const;

function names(group: TeamAbsence) {
  return group.students.map((s) => (s.status === "leave" ? `${s.name} (on leave)` : s.name)).join(", ");
}

/**
 * On every staff page, for a guide: a red bar naming their students marked absent or on leave at a review that is being
 * marked or waiting to be published. Checked again every minute. "See who" lists each student with who marked them and
 * when. Staff who guide no team with an absence see nothing.
 */
export function GuideAbsenceAlert() {
  const absences = useQuery("team-absences", api.teamAbsences);
  const { reload } = absences;
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const timer = setInterval(reload, 60_000);
    return () => clearInterval(timer);
  }, [reload]);

  const groups = absences.data ?? [];
  if (groups.length === 0) return null;
  const students = groups.reduce((sum, group) => sum + group.students.length, 0);
  const absent = groups.reduce((sum, group) => sum + group.students.filter((s) => s.status === "absent").length, 0);
  const phases = [...new Set(groups.map((group) => group.phase))].join(", ");

  return (
    <div role="alert" className="border-b border-red-800 bg-red-700 text-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 sm:px-6 lg:px-10">
        <UserX aria-hidden="true" className="size-5 shrink-0" />
        <p className="min-w-0 flex-1 text-sm">
          <span className="font-bold">
            {absent > 0 ? `${count(absent, "student")} of your teams ${absent === 1 ? "was" : "were"} absent` : `${count(students, "student")} of your teams on leave`}
            {absent > 0 && students > absent && `, ${students - absent} on leave`}
          </span>
          <span className="text-white/90"> at {phases}: </span>
          <span className="text-white/90">{groups.map((group) => `${groupName(group.code)}: ${names(group)}`).join(" · ")}</span>
        </p>
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="inline-flex min-h-10 shrink-0 items-center rounded-full bg-white px-4 text-sm font-bold text-red-700 transition hover:bg-red-50"
        >
          See who
        </button>
      </div>
      <Dialog
        open={open}
        tone="error"
        title={absent > 0 ? `${count(absent, "student")} absent` + (students > absent ? `, ${students - absent} on leave` : "") : `${count(students, "student")} on leave`}
        onClose={() => setOpen(false)}
        actions={
          <button type="button" onClick={() => setOpen(false)} className="inline-flex min-h-11 items-center justify-center rounded-full bg-navy-900 px-5 text-sm font-semibold text-white">
            Close
          </button>
        }
      >
        <p>
          These students of the teams you guide were marked absent or on leave by the panel. The judges do not mark them: you give every mark for them from the team&apos;s marking sheet. If a student
          was there, tell the project coordinator so the panel can correct the attendance.
        </p>
        <ul className="mt-4 space-y-4">
          {groups.map((group) => (
            <li key={`${group.phase_id}-${group.team_id}`}>
              <p className="font-semibold text-navy-900">
                {groupName(group.code)} · {group.phase}
              </p>
              {group.title && <p className="text-xs text-muted">{group.title}</p>}
              <ul className="mt-2 divide-y divide-line rounded-xl ring-1 ring-line">
                {group.students.map((student) => (
                  <li key={student.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                    <span className="min-w-0">
                      <span className="font-medium text-navy-900">{student.name}</span>
                      {student.roll_no && <span className="text-muted"> · {student.roll_no}</span>}
                      {(student.marked_by || student.marked_at) && (
                        <span className="block text-xs text-muted">
                          Marked{student.marked_by ? ` by ${student.marked_by}` : ""}
                          {student.marked_at ? `, ${formatDateTime(student.marked_at)}` : ""}
                        </span>
                      )}
                    </span>
                    <Pill tone={student.status === "absent" ? "red" : "amber"}>{WORD[student.status]}</Pill>
                  </li>
                ))}
              </ul>
              <Link href={`/staff/team/?id=${group.team_id}`} onClick={() => setOpen(false)} className="mt-2 inline-block text-sm font-semibold text-brand-600 hover:underline">
                Open {groupName(group.code)}
              </Link>
            </li>
          ))}
        </ul>
      </Dialog>
    </div>
  );
}

/** On a staff team page: who in this team was marked absent or on leave at a current review (shown to the team's guides). */
export function TeamAbsenceNotice({ teamId }: { teamId: string }) {
  const absences = useQuery("team-absences", api.teamAbsences);
  const groups = (absences.data ?? []).filter((group) => group.team_id === teamId);
  if (groups.length === 0) return null;
  return (
    <div className="mb-6 space-y-2">
      {groups.map((group) => (
        <Notice key={group.phase_id} tone="error" title={`Absent or on leave at ${group.phase}`}>
          {group.students.map((student) => (
            <span key={student.id} className="block">
              {student.name}: {WORD[student.status].toLowerCase()}
              {student.marked_by ? `, marked by ${student.marked_by}` : ""}
              {student.marked_at ? ` (${formatDateTime(student.marked_at)})` : ""}
            </span>
          ))}
        </Notice>
      ))}
    </div>
  );
}

/**
 * For a student, on their home and team pages: a red notice for each review (being marked or waiting to be published) at
 * which they were marked absent, amber for on leave. It stays until the review is published; their full attendance
 * record is on the Results page.
 */
export function MyAbsenceBanner({ teamId }: { teamId?: string }) {
  const attendance = useQuery("my-attendance", api.myAttendance);
  const items = (attendance.data ?? []).filter((row) => row.current && row.status !== "present" && (!teamId || row.team_id === teamId));
  if (items.length === 0) return null;
  return (
    <ul className="mb-6 space-y-2">
      {items.map((row) => {
        const absent = row.status === "absent";
        const when = row.marked_at ? ` on ${formatDay(row.marked_at)}` : "";
        return (
          <li
            key={row.phase_id}
            role="alert"
            className={`flex flex-wrap items-start gap-3 rounded-2xl p-4 text-sm text-white shadow-lg ${absent ? "bg-red-600 shadow-red-600/20" : "bg-amber-600 shadow-amber-600/20"}`}
          >
            <UserX aria-hidden="true" className="mt-px size-5 shrink-0" />
            <div className="min-w-0 flex-1">
              <p className="font-semibold">
                {absent ? "You were marked absent" : "You were marked on leave"} at {row.phase}
                {when} ({groupName(row.team_code)})
              </p>
              <p className="mt-1 text-white/90">
                {absent
                  ? "The judges did not assess you; your guide gives your marks for this review. If you were there, tell your guide or the project coordinator today so the panel can correct it."
                  : "The judges did not assess you; your guide gives your marks for this review. If this is wrong, tell your guide or the project coordinator."}
              </p>
            </div>
            <Link href="/results/#attendance" className="inline-flex min-h-11 items-center rounded-full bg-white px-4 font-semibold text-navy-900">
              Your attendance
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
